"""
Tests for TWI-Karte and TWI-Device in simulated time.  Run:
    python -m unittest -v          (needs a C compiler, see doc/txDevTWI.md)
"""
import sys, time, types, unittest
from unittest import mock
import bench
import txCode, txDevTWI
from bench import Bus, Extension, Port, TICK


class Rig:
    def __init__(self, **cfg):
        self.bus = Bus()
        self.out = []
        cfg.setdefault('main_extensions', ['11', '12'])
        self.dev = txDevTWI.TelexTWI(**cfg)
        self.dev._open_port = lambda: Port(self.bus)
        self.link = True
        self.n = 0

    def run(self, seconds):
        with mock.patch.object(txDevTWI.time, 'monotonic', lambda: self.bus.now + 100):
            for _ in range(int(seconds / TICK)):
                self.bus.step()
                self.n += 1
                if self.link:
                    if self.n % 20 == 0: self.dev.idle()
                    if self.n % 2000 == 0: self.dev.idle2Hz()
                    while True:
                        a = self.dev.read()
                        if a is None: break
                        self.out.append(a)

    def cmds(self):
        return [a[1:] for a in self.out if a[0] == '\x1b' and a[1] != '~']

    def text(self):
        return ''.join(a for a in self.out if a[0] != '\x1b')

    def send(self, *items):
        for a in items: self.dev.write(a, 'MCP')


def code(text, coding=0): return list(txCode.BaudotMurrayCode(coding=coding).encodeA2BM(text))
def plain(codes, coding=0):
    c = txCode.BaudotMurrayCode(coding=coding, show_BuZi=0); c._mode = 0
    return c.decodeBM2A(bytes(codes)).replace('<', '').replace('>', '')


class Outgoing(unittest.TestCase):
    def setup_call(self, **cfg):
        r = Rig(**cfg); e = Extension(r.bus, 25, start=0.5); r.run(1)
        e.dial(110); r.run(0.5)
        return r, e

    def test_original_sequence(self):
        r, e = self.setup_call()
        self.assertEqual(e.log, [0xA6])
        self.assertEqual(r.cmds(), ['AT'])
        for d in (3, 4, 5, 6): e.digit(d); r.run(0.3)
        self.assertEqual(r.text(), '3456')
        r.send('\x1bWB'); r.send('\x1bA'); r.run(0.2)
        self.assertEqual(e.log, [0xA6, 0xA5])
        self.assertEqual(r.cmds(), ['AT', 'AA'])
        r.out.clear()
        e.type(code('HALLO 123')); r.run(3)
        self.assertEqual(r.text().replace('<', '').replace('>', ''), 'HALLO 123')
        e.hangup(); r.run(0.5)
        self.assertEqual(r.cmds(), ['ST'])
        self.assertEqual(e.state, 'off')
        self.assertEqual(r.bus.core.sim_status(), 0xA0)

    def test_print_delay(self):
        r, e = self.setup_call()
        r.send('\x1bA', *'AB'); r.run(1.3); self.assertEqual(e.printed, [])
        r.run(1); self.assertEqual(plain(e.printed), 'AB')

    def test_dial_failure_is_printed_then_off(self):
        r, e = self.setup_call()
        r.send('\x1bA', 'b', 'k', '\x1bZ'); r.run(3)
        self.assertEqual(plain(e.printed), 'BK')
        self.assertEqual(e.state, 'off')
        self.assertNotIn('ST', r.cmds())

    def test_new_handshake(self):
        r, e = self.setup_call(new_handshake=True)
        r.send('\x1bA'); r.run(0.2)
        self.assertEqual(e.log, [0xA6, 0xA3]); self.assertNotIn('AA', r.cmds())
        r.run(1); self.assertIn('AA', r.cmds())

    def test_hangup_while_dialling(self):
        r, e = self.setup_call()
        e.digit(1); r.run(.2); e.hangup(); r.run(0.5)
        self.assertEqual(r.cmds(), ['AT', 'ST'])

    def test_second_caller_gets_busy(self):
        r, e = self.setup_call(); f = Extension(r.bus, 26)
        f.dial(110); r.run(0.5)
        self.assertEqual(f.log, ['busy']); self.assertEqual(e.state, 'dial')

    def test_extension_dies(self):
        r, e = self.setup_call(); r.send('\x1bA'); r.run(2)
        e.dead = True; r.run(5)
        self.assertEqual(r.cmds()[-1], 'ST'); self.assertEqual(r.bus.core.sim_status(), 0xA0)


class Incoming(unittest.TestCase):
    def test_long_text_and_feedback(self):
        r = Rig(); e = Extension(r.bus, 11); r.run(1)
        r.send('\x1bA'); r.run(0.5); self.assertEqual(r.cmds(), [])
        text = 'THE QUICK BROWN FOX 0123456789 ' * 8
        r.send(*text); r.run(1); self.assertEqual(r.cmds(), ['AA'])
        r.send('\x1bZ'); r.run(50)
        self.assertEqual(plain(e.printed), text)
        self.assertEqual(e.log, [110, 0xA3, 0xAA])
        self.assertEqual(r.out[-1], '\x1b~0')

    def call(self, r, seconds=2.5):
        r.send('\x1bA'); r.run(seconds); p = r.dev._partner
        r.send('\x1bZ'); r.run(1); return p

    def test_rotation(self):
        r = Rig(main_extensions=['11', '12', '7'])
        for a in (11, 12, 107): Extension(r.bus, a, start=0.2)
        r.run(1)
        self.assertEqual([self.call(r, 1) for _ in range(5)], [11, 12, 107, 11, 12])

    def test_rotation_skips_busy_and_absent(self):
        r = Rig(main_extensions=['11', '12', '13'])
        b = Extension(r.bus, 12, start=0.2); Extension(r.bus, 13, start=0.2)
        r.run(1); b.state = 'on'; b.partner = 50
        self.assertEqual([self.call(r, 1) for _ in range(2)], [13, 13])
        self.assertEqual(b.log, []); self.assertEqual(b.state, 'on')

    def test_first(self):
        r = Rig(main_selection='first')
        for a in (11, 12): Extension(r.bus, a, start=0.2)
        r.run(1); self.assertEqual([self.call(r, 1) for _ in range(2)], [11, 11])

    def test_all_busy(self):
        r = Rig(); r.run(1); r.send('\x1bA'); r.run(0.5)
        self.assertEqual(r.cmds(), ['ST'])

    def test_abort_while_starting(self):
        r = Rig(); e = Extension(r.bus, 11, start=None); r.run(1)
        r.send('\x1bA'); r.run(3); r.send('\x1bZ'); r.run(0.5)
        self.assertEqual(e.state, 'off'); self.assertEqual(r.bus.core.sim_status(), 0xA0)

    def test_cancel_never_cuts_foreign_call(self):
        for delay in range(0, 14):          # hang up at any moment of the setup
            r = Rig(main_extensions=['11']); e = Extension(r.bus, 11); r.run(1)
            e.state, e.partner = 'on', 50
            r.send('\x1bA'); r.run(delay * TICK)
            r.dev._command('Z'); r.run(0.5)
            self.assertNotIn(0xAA, e.log); self.assertEqual(r.dev._state, 0)


class Variants(unittest.TestCase):
    def speed(self, baud, coding):
        r = Rig(main_extensions=['70'], extensions={'70-78': {'baudrate': baud, 'coding': coding}})
        e = Extension(r.bus, 70, baud=baud, start=0.2); r.run(1)
        r.send('\x1bA', *'TEST 5$' if coding == 1 else 'TEST 5'); r.run(4)
        self.assertEqual(plain(e.printed, coding), 'TEST 5$' if coding == 1 else 'TEST 5')
        r.out.clear(); e.type(code('RYRYRYRYRYRYRYRYRYRY', coding)); r.run(6)
        self.assertEqual(r.text().replace('<', ''), 'RY' * 10)

    def test_45_us(self): self.speed(45.45, 1)
    def test_50(self): self.speed(50, 0)
    def test_75(self): self.speed(75, 0)
    def test_75_firmware_13ms(self):        # original uses 13 ms instead of 13.33
        r = Rig(main_extensions=['70'], extensions={'70': {'baudrate': 75}})
        e = Extension(r.bus, 70, baud=1000/13, start=0.2); r.run(1)
        r.send('\x1bA', *'RYRYRYRYRY'); r.run(4); self.assertEqual(plain(e.printed), 'RY' * 5)
        r.out.clear(); e.type(code('RYRYRYRYRY')); r.run(3)
        self.assertEqual(r.text().replace('<', ''), 'RY' * 5)
    def test_100(self): self.speed(100, 0)
    def test_cyrillic(self): self.speed(50, 2)


class Robustness(unittest.TestCase):
    def test_address_in_use(self):
        r = Rig(number='5'); Extension(r.bus, 105, exchange=True); r.run(2)
        self.assertFalse(r.dev._card_ready); self.assertEqual(r.bus.core.sim_listen(), 0)

    def test_number(self):
        r = Rig(number='5'); r.run(1); self.assertEqual(r.bus.core.sim_listen(), 105)
        for bad in ('12', '', 'x'):
            with self.assertRaises(ValueError): txDevTWI.TelexTWI(number=bad)

    def test_pitelex_stops(self):
        r = Rig(); e = Extension(r.bus, 25); r.run(1); self.assertEqual(r.bus.core.sim_status(), 0xA0)
        e.dial(110); r.run(1); r.link = False; r.run(7)
        self.assertEqual(e.state, 'off'); self.assertEqual(r.bus.core.sim_status(), 0)
        r.link = True; r.run(3); self.assertEqual(r.bus.core.sim_status(), 0xA0)

    def test_foreign_device_blocks_line(self):
        r = Rig(); r.run(1); r.send('\x1bWB'); r.run(.2); self.assertEqual(r.bus.core.sim_status(), 0)
        r.send('\x1bZ'); r.run(.2); self.assertEqual(r.bus.core.sim_status(), 0xA0)

    def test_noise_on_link(self):
        r = Rig(); r.run(1)
        for c in b'\xff\x00X*00\nK11*FF\n': r.bus.core.sim_host(c)
        r.bus.to_host += b'garbage\xff\n'; r.run(1)
        self.assertEqual(r.bus.core.sim_status(), 0xA0); self.assertEqual(r.dev._state, 0)

    def test_time_broadcast(self):
        r = Rig(send_time=True); r.run(2); b = r.bus.broadcasts
        self.assertEqual(len(b), 1); self.assertEqual(b[0][:3], b'clk'); self.assertEqual(len(b[0]), 9)

if __name__ == '__main__': unittest.main()
