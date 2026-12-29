"""
Real time test of the whole chain: network client -> i-Telex server of piTelex
-> MCP -> TWI-Device -> firmware logic -> simulated teleprinter. No access to
the internet; only a local port is used.
"""
import socket, threading, time, unittest
import bench
import txCode, txDevITelexClient, txDevITelexSrv, txDevMCP, txDevTWI
from test_twi import code, plain


def net_code(text):     # bits are sent in reverse order on the network
    return bytes(txCode.BaudotMurrayCode(flip_bits=True).encodeA2BM(text))


class Local(socket.socket):
    def bind(self, addr): super().bind(('127.0.0.1', addr[1]))


class Network(unittest.TestCase):
    def setUp(self):
        self.bus = bench.Bus()
        self.e11 = bench.Extension(self.bus, 11, start=0.3)
        self.e25 = bench.Extension(self.bus, 25, start=0.3)
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0)); self.port = s.getsockname()[1]
        real, txDevITelexSrv.socket.socket = socket.socket, Local
        try:
            self.srv = txDevITelexSrv.TelexITelexSrv(port=self.port, tns_dynip_number=0, tns_pin=1)
        finally:
            txDevITelexSrv.socket.socket = real
        self.mcp = txDevMCP.TelexMCP(wru_id='')
        self.dev = txDevTWI.TelexTWI(main_extensions=['11'], direct_dial_allowed=['20-29'])
        self.dev._open_port = lambda: bench.Port(self.bus)
        self.cli = txDevITelexClient.TelexITelexClient()
        self.running = True
        self.thread = threading.Thread(target=self.loop); self.thread.start()
        time.sleep(1)

    def tearDown(self):
        self.running = False; self.thread.join()
        self.dev.exit(); self.cli.exit(); self.srv.exit()

    def loop(self):
        devices = [self.mcp, self.dev, self.cli, self.srv]
        t0 = time.monotonic(); n = 0
        while self.running:
            while self.bus.now < time.monotonic() - t0: self.bus.step()
            for d in devices:
                a = d.read()
                if a:
                    for o in devices:
                        if o is not d and o.write(a, d.id): break
            for d in devices:
                d.idle()
                if n % 10 == 0: d.idle20Hz()
                if n % 100 == 0: d.idle2Hz()
            n += 1
            time.sleep(0.005)

    def call(self, ext, text='', wait=6):
        """Return everything the called side has sent"""
        s = socket.create_connection(('127.0.0.1', self.port)); s.settimeout(0.2)
        s.sendall(bytes([7, 1, 1, 1, 1, ext]))
        if text:
            c = net_code(text); s.sendall(bytes([2, len(c)]) + c)
        data = b''; end = time.monotonic() + wait
        while time.monotonic() < end:
            try: d = s.recv(500)
            except socket.timeout: continue
            except OSError: break
            if not d: break
            data += d
        try: s.sendall(b'\x03\x00')
        except OSError: pass
        s.close(); return data

    def test_direct_dial(self):
        self.call(25, 'GRUSS', wait=8); time.sleep(3)
        printed = plain(self.e25.printed)
        self.assertRegex(printed, r'\d\d\.\d\d\.\d{4}  \d\d:\d\d'); self.assertIn('GRUSS', printed)
        self.assertEqual(self.e11.printed, []); self.assertEqual(self.e25.state, 'off')

    def test_main_extension(self):
        self.call(0, 'GRUSS', wait=8); time.sleep(3)
        self.assertIn('GRUSS', plain(self.e11.printed)); self.assertEqual(self.e25.printed, [])

    def test_rejects(self):
        self.assertIn(b'\x04\x02na', self.call(30))     # not allowed
        self.assertIn(b'\x04\x02na', self.call(26))     # not present
        self.e25.state = 'on'; self.e25.partner = 50
        self.assertIn(b'\x04\x03occ', self.call(25))
        self.assertEqual(self.e25.log, [])

    def test_outgoing(self):
        with socket.socket() as srv:
            srv.bind(('127.0.0.1', 0)); srv.listen(1); srv.settimeout(10)
            user = {'Name': 'TEST', 'Type': 'I', 'Host': '127.0.0.1',
                'Port': srv.getsockname()[1], 'ENum': '7'}
            asked = []
            self.cli.get_user = lambda nr, tns_force=False: asked.append(nr) or user
            self.e25.dial(110); time.sleep(0.5)
            for d in (4, 7, 1, 1): self.e25.digit(d); time.sleep(0.1)
            s, _ = srv.accept(); s.settimeout(0.2)
            with s:
                c = net_code('ANTWORT'); s.sendall(b'\x07\x01\x01\x06\x01\x00\x02' + bytes([len(c)]) + c)
                time.sleep(4)
                self.e25.type(code('HALLO')); time.sleep(1.5)
                data = s.recv(500)
                s.sendall(b'\x03\x00')
            time.sleep(1.5)
        self.assertEqual(asked, ['4711'])
        self.assertIn(b'\x01\x01' + bytes([107]), data)      # direct dial 7
        typed, i = b'', 0
        while i + 1 < len(data):
            if data[i] == 2: typed += data[i+2:i+2+data[i+1]]
            i += 2 + data[i+1]
        text = txCode.BaudotMurrayCode(flip_bits=True, show_BuZi=0); text._mode = 0
        self.assertEqual(text.decodeBM2A(typed), 'HALLO')
        self.assertEqual(plain(self.e25.printed), 'ANTWORT')
        self.assertEqual(self.e25.state, 'off')

if __name__ == '__main__': unittest.main()
