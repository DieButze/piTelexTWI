"""
Test bench for TWI-Karte and TWI-Device.

The real firmware logic (firmware/core.c) runs as shared library and is
connected to the real piTelex module txDevTWI. The i-Telex cards are simulated
according to the original firmware (TxP2-Endgeraet.c, BusKomm.c).
"""
import ctypes, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..'))

TICK = 0.00025
OP_READ, OP_SEND, OP_CONNECT, OP_BROADCAST = range(4)
BUS_BUSY, BUS_OK, BUS_NO_ANSWER, BUS_OCCUPIED = range(4)


def load_core():
    """Compile and load a private copy of the firmware core"""
    d = tempfile.mkdtemp(prefix='twi_test_')
    lib = os.path.join(d, 'core.dll' if os.name == 'nt' else 'core.so')
    prebuilt = os.environ.get('TWI_CORE_LIB')
    if prebuilt:
        shutil.copy(prebuilt, lib)
    else:
        cc = os.environ.get('CC', 'cc').split()
        subprocess.check_call(cc + ['-shared', '-fPIC', '-Wall', '-o', lib,
            os.path.join(HERE, 'hal_sim.c'),
            os.path.join(HERE, '..', 'firmware', 'core.c')])
    return ctypes.CDLL(lib)


class Extension:
    """i-Telex interface card with teleprinter"""
    def __init__(self, bus, addr, baud=50, start=1.0, exchange=False):
        self.bus, self.addr, self.baud, self.start = bus, addr, baud, start
        self.exchange = exchange
        self.dead = False
        self.log = []
        self.printed = []           # 5 bit codes
        self.levels = []
        self.reset()
        bus.members[addr] = self

    def reset(self):
        self.state = 'off'
        self.partner = 0
        self.t0 = 0
        self.last_tx = self.last_rx = 0
        self.rx = self.tx = 1
        self.sent = 1
        self.repeat = False
        self.txcodes = []
        self.txbits = []
        self.txnext = 0
        self.rxn = 0

    def status(self):
        if self.state == 'off':
            return 0xA0 if self.exchange else 0x80
        return 0x00

    def receive(self, b):
        self.last_rx = self.bus.now
        if b in (0x9C, 0x9A): self.rx = 1; return
        if b in (0x93, 0x96): self.rx = 0; return
        if b == 0xA9: return
        self.log.append(b)
        if 1 <= b <= 0x6E and self.state == 'off':
            self.partner, self.state = b, 'reserved'
        elif b == 0xA3 and self.state in ('reserved', 'dial'):
            self.state, self.t0 = 'starting', self.bus.now
        elif b == 0xA5 and self.state == 'dial':
            self.on()
        elif b == 0xAA and self.state != 'off':
            self.bus.queue(self.addr, self.partner, 0xAC)
            self.reset()
        elif b == 0xAC and self.state == 'closing':
            self.reset()

    def on(self):
        self.state = 'on'
        self.rx = self.tx = self.sent = 1

    # user actions
    def dial(self, addr):
        def result(r):
            if r == BUS_OK:
                self.bus.queue(self.addr, addr, 0xA3)
            else:
                self.log.append('busy' if r == BUS_OCCUPIED else 'none')
                self.reset()
        self.state, self.partner = 'dial', addr
        self.bus.queue(self.addr, addr, self.addr, connect=True, done=result)

    def digit(self, n): self.bus.queue(self.addr, self.partner, 0xB0 + n)
    def type(self, codes): self.txcodes.extend(codes)
    def hangup(self):
        self.bus.queue(self.addr, self.partner, 0xAA)
        self.state, self.t0 = 'closing', self.bus.now

    def tick(self):
        now = self.bus.now
        if self.dead or self.state == 'off': return
        if self.state == 'closing' and now - self.t0 > 4: self.reset(); return
        if self.state == 'starting' and self.start is not None and now - self.t0 >= self.start:
            self.bus.queue(self.addr, self.partner, 0xA5)
            self.on()
        if self.state == 'on':
            self.serial(now)
            if self.tx != self.sent:
                self.sent = self.tx
                self.bus.queue(self.addr, self.partner, 0x9C if self.tx else 0x93)
                self.last_tx = now; self.repeat = True
            elif self.repeat and now - self.last_tx > 0.002:
                self.bus.queue(self.addr, self.partner, 0x9A if self.tx else 0x96)
                self.last_tx = now; self.repeat = False
        if self.state not in ('closing', 'reserved') and now - self.last_tx > 0.785:
            self.bus.queue(self.addr, self.partner, 0xA9)
            self.last_tx = now

    def serial(self, now):
        bit = 1 / self.baud
        if self.txbits:
            if now >= self.txnext:
                self.txbits.pop(0)
                if self.txbits:
                    self.tx = self.txbits[0][0]; self.txnext += self.txbits[0][1] * bit
        elif self.txcodes:
            c = self.txcodes.pop(0)
            self.txbits = [(0, 1)] + [((c >> i) & 1, 1) for i in range(5)] + [(1, 1.5), (1, 0)]
            self.tx = 0; self.txnext = now + bit
        if self.rxn == 0:
            if not self.rx:
                self.rxn, self.rxcode, self.rxnext = 1, 0, now + 1.5 * bit
        elif now >= self.rxnext:
            if self.rxn <= 5:
                self.rxcode |= self.rx << (self.rxn - 1)
                self.rxn += 1; self.rxnext += bit
            else:
                assert self.rx, 'stop bit missing'
                self.printed.append(self.rxcode); self.rxn = 0


class Bus:
    """i-Telex bus with our card; one telegram at a time"""
    def __init__(self):
        self.now = 0.0
        self.members = {}
        self.jobs = []
        self.busy_until = 0
        self.current = None
        self.to_host = bytearray()
        self.broadcasts = []
        self.alive = True
        self.core = load_core()
        self._u = ctypes.CFUNCTYPE(None, ctypes.c_int)(lambda c: self.to_host.append(c))
        self._s = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_int,
            ctypes.POINTER(ctypes.c_uint8), ctypes.c_int)(self.card_op)
        self.core.sim_setup(self._u, self._s)
        self.core.sim_init()

    def queue(self, src, dst, byte, connect=False, done=None):
        self.jobs.append((OP_CONNECT if connect else OP_SEND, dst, bytes([byte]), done))

    def card_op(self, op, addr, data, n):
        self.jobs.append((op, addr, bytes(data[:n]) if n else b'', self.card_done))

    def card_done(self, r, status=0): self.core.sim_result(r, status or 0)

    def execute(self, op, addr, data, done):
        if op == OP_BROADCAST:
            self.broadcasts.append(data); done(BUS_OK); return
        own = addr == self.core.sim_listen() and addr
        m = self.members.get(addr)
        if not own and (m is None or m.dead):
            if done: done(BUS_NO_ANSWER)
            return
        status = self.core.sim_status() if own else m.status()
        if op == OP_READ: done(BUS_OK, status); return
        if op == OP_CONNECT and not status & 0x80:
            done(BUS_OCCUPIED); return
        if own: self.core.sim_bus_rx(data[0])
        else: m.receive(data[0])
        if done: done(BUS_OK)

    def step(self):
        self.now += TICK
        if self.current and self.now >= self.busy_until:
            job, self.current = self.current, None
            self.execute(*job)
        if not self.current and self.jobs:
            self.current = self.jobs.pop(0)
            bits = 40 if self.current[0] == OP_CONNECT else 10 + 9 * max(1, len(self.current[2]))
            self.busy_until = self.now + bits / 30000
        for m in list(self.members.values()): m.tick()
        self.core.sim_tick()
        self.core.sim_poll(); self.core.sim_poll()


class Port:
    """Stands in for serial.Serial"""
    def __init__(self, bus): self.bus = bus
    def read(self, n):
        d = bytes(self.bus.to_host[:n]); del self.bus.to_host[:n]; return d
    def write(self, data):
        for c in data: self.bus.core.sim_host(c)
    def flush(self): pass
    def close(self): pass
