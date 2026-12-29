"""
Real time test of the stand-alone scripts in ../windows-test against the
firmware logic and simulated i-Telex cards.
"""
import builtins, contextlib, io, os, sys, threading, time, unittest
from unittest import mock
import bench
sys.path.insert(0, os.path.join(bench.HERE, '..', 'windows-test'))
import twi_gemeinsam as g
import test1_fernschreiber_ruft_karte as t1
import test2_karte_ruft_fernschreiber as t2
import test3_ruhezustand as t3


class Scripts(unittest.TestCase):
    def setUp(self):
        self.lock = threading.Lock(); self.bus = bench.Bus(); self.stop = False
        self.ext = bench.Extension(self.bus, 25, start=0.5)
        bench.Extension(self.bus, 109, exchange=True)
        self.thread = threading.Thread(target=self.pump); self.thread.start()

    def tearDown(self): self.stop = True; self.thread.join()

    def pump(self):
        t0 = time.monotonic()
        while not self.stop:
            with self.lock:
                while self.bus.now < time.monotonic() - t0: self.bus.step()
            time.sleep(0.003)

    def port(self, *a, **k):
        test = self
        class P(bench.Port):
            def read(self, n):
                time.sleep(0.01)
                with test.lock: return super().read(n)
            def write(self, d):
                with test.lock: super().write(d)
        return P(self.bus)

    def script(self, module, name, free, answers, keys, **options):
        """keys: function returning the key pressed now"""
        out = io.StringIO(); answers = iter(answers)
        with mock.patch.object(g.serial, 'Serial', self.port), \
             mock.patch.object(builtins, 'input', lambda p='': next(answers)), \
             mock.patch.object(module, 'taste', keys), contextlib.redirect_stdout(out):
            g.starten(name, name, module.ablauf, free, **options)
        text = out.getvalue()
        path = text.split('Logdatei: ')[1].split('\n')[0]
        with open(path, encoding='utf-8') as f: log = f.read()
        os.remove(path)
        self.assertNotIn('FEHLER', log); self.assertNotIn('Traceback', log)
        return text, log

    def check_print(self):
        self.assertEqual(self.ext.printed, g.kodieren(g.TESTTEXT))

    def user(self):
        """Dial, wait for the text, answer WRU, hang up"""
        def do(f, *a):
            with self.lock: f(*a)
        time.sleep(1.5); do(self.ext.dial, 105); time.sleep(0.3)
        for d in (1, 2): do(self.ext.digit, d); time.sleep(0.2)
        n = len(g.kodieren(g.TESTTEXT)); end = time.monotonic() + 50
        while len(self.ext.printed) < n and time.monotonic() < end: time.sleep(0.1)
        do(self.ext.type, g.kodieren(["47 HUGO D", g.WERDA])); time.sleep(3)
        do(self.ext.hangup); time.sleep(1); self.done = True

    def test_1(self):
        self.done = False; u = threading.Thread(target=self.user); u.start()
        text, log = self.script(t1, 'test1', True, ['x', '5', 'COM9', '50', ''],
            lambda: 'Q' if self.done else None)
        u.join(); self.check_print()
        for s in ('Ungueltige', 'Nebenstelle 25', 'Gewaehlt: 12', '47 HUGO D<WER DA>', 'Getrennt (von der Nebenstelle)'):
            self.assertIn(s, text)

    def test_2(self):
        self.assertEqual(self.bus.core.sim_listen(), 0)
        with mock.patch.object(t2, 'RUHEZEIT', 1):
            text, log = self.script(t2, 'test2', False,
                ['0', 'COM9', '', 'S', '25', '9', '33', 'Q', ''], lambda: None)
        self.check_print(); self.assertEqual(self.ext.state, 'off')
        for s in ('Nummer 25: frei (', 'Nummer  9: frei, Leitungskarte', '2 Karte(n)', 'Getrennt von hier', 'kein Fernschreiber', 'Nebenstelle 33: keine Antwort'):
            self.assertIn(s, text)

    def test_3(self):
        core = self.bus.core; self.done = False; seen = []
        def do(f, *a):
            with self.lock: f(*a)
        def look(): seen.append((core.sim_status(), core.sim_leds()))
        def user():
            time.sleep(6.5); do(look)                           # longer than the link timeout
            do(self.ext.dial, 105); time.sleep(0.3); do(self.ext.digit, 7)
            time.sleep(2); do(look); seen.append(self.ext.state)
            do(core.sim_init); time.sleep(2.5); do(look)        # card restarts
            for _ in range(2):
                self.bus.key = True; time.sleep(0.2); self.bus.key = False
                time.sleep(0.5); do(look)
            self.done = True
        u = threading.Thread(target=user); u.start()
        with mock.patch.object(t3, 'WAHLPAUSE', 1):
            text, log = self.script(t3, 'test3', True, ['5', 'COM9', ''],
                lambda: 'Q' if self.done else None, mit_baud=False)
        u.join(); time.sleep(0.2)
        self.assertEqual(seen, [(0xA0, 0), (0xA0, 0), 'off', (0xA0, 0), (0, 8), (0xA0, 0)])
        self.assertEqual(core.sim_status(), 0)
        for s in ('Belegt von Nebenstelle 25', 'Gewaehlt: 7', 'getrennt: von hier. Wieder', 'neu gestartet', 'Gesperrt: blaue', 'Freigegeben'):
            self.assertIn(s, text)

    def test_text_is_complete(self):
        sheet, seen = g.BU, set()
        for c in g.kodieren(g.TESTTEXT):
            if c in (g.BU, g.ZI): sheet = c
            seen.add((sheet, c))
        both = {2, 4, 8, 0, g.BU, g.ZI}      # same meaning on both sheets
        for c in range(32):
            if c in both: self.assertTrue({(g.BU, c), (g.ZI, c)} & seen, c)
            else: self.assertIn((g.BU, c), seen); self.assertIn((g.ZI, c), seen)

if __name__ == '__main__': unittest.main()
