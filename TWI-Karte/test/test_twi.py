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


class PartnerLeaves(unittest.TestCase):
    """A free terminal card must not get commands, they would block it"""
    def after_restart(self, r, e, seconds=0.0):
        e.log.clear(); e.restart(); r.run(seconds)
        r.send('\x1bZ'); r.run(6)
        self.assertEqual(e.log, []); self.assertEqual(e.status(), 0x80)
        self.assertEqual(r.bus.core.sim_status(), 0xA0); self.assertEqual(r.dev._state, 0)
        r.send('\x1bA', 'O', 'K'); r.run(4)        # still usable
        self.assertEqual(plain(e.printed)[-2:], 'OK')

    def test_restart_while_connected(self):
        for wait in (0.1, 1, 6):                # hang up before, after the restart, never
            r = Rig(main_extensions=['11']); e = Extension(r.bus, 11, start=0.3); r.run(1)
            r.send('\x1bA'); r.run(2); self.assertEqual(e.status() & 0x20, 0x20)
            self.after_restart(r, e, wait)

    def test_restart_while_starting(self):
        for wait in (0.1, 1, 6):
            r = Rig(main_extensions=['11']); e = Extension(r.bus, 11, start=0.7); r.run(1)
            r.send('\x1bA'); r.run(0.3); self.assertEqual(e.state, 'starting')
            self.after_restart(r, e, wait)

    def test_restart_while_dialling(self):
        for wait in (0.1, 1, 6):
            r = Rig(main_extensions=['25']); e = Extension(r.bus, 25, start=0.3); r.run(1)
            e.dial(110); r.run(0.5); e.digit(1); r.run(0.2)
            self.after_restart(r, e, wait)

    def test_restart_before_activation(self):
        for new in (False, True):
            r = Rig(main_extensions=['25'], new_handshake=new)
            e = Extension(r.bus, 25, start=0.3); r.run(1)
            e.dial(110); r.run(0.5); e.log.clear(); e.restart(); r.run(1)
            r.send('\x1bA'); r.run(6)
            self.assertEqual(e.log, []); self.assertEqual(e.status(), 0x80)
            self.assertEqual(r.bus.core.sim_status(), 0xA0); self.assertEqual(r.cmds()[-1], 'ST')

    def test_both_disconnect(self):
        for ticks in range(-12, 13):
            r = Rig(main_extensions=['11']); e = Extension(r.bus, 11, start=0.2); r.run(1)
            r.send('\x1bA'); r.run(2)
            first, second = e.hangup, lambda: r.dev._hangup()
            if ticks < 0: first, second = second, first
            first(); r.run(abs(ticks) * TICK); second(); r.run(6)
            self.assertEqual(e.status(), 0x80, ticks); self.assertEqual(r.bus.core.sim_status(), 0xA0)

    def test_status_without_connected_bit(self):
        r = Rig(main_extensions=['11']); e = Extension(r.bus, 11, start=0.2); e.connected_bit = False
        r.run(1); r.send('\x1bA'); r.run(2); r.send('\x1bZ'); r.run(0.5)
        self.assertEqual(e.log[-1], 0xAA); self.assertEqual(e.status(), 0x80)
        self.assertEqual(r.bus.core.sim_status(), 0xA0)


class Clock(unittest.TestCase):
    START = time.mktime((2026, 12, 28, 21, 57, 50, 0, 0, -1))

    def broadcasts(self, r, seconds, synced=True):
        local = time.localtime
        with mock.patch.object(txDevTWI, 'clock_is_set', lambda: synced), \
             mock.patch.object(txDevTWI.time, 'localtime', lambda t=None: local(self.START + r.bus.now if t is None else t)):
            r.run(seconds)
        return [b[3:] for b in r.bus.broadcasts]

    def test_at_start_of_minute(self):
        r = Rig(send_time=True)
        self.assertEqual(self.broadcasts(r, 75), [bytes([26, 12, 28, 21, 58, 1]), bytes([26, 12, 28, 21, 59, 1])])

    def test_not_during_connection(self):
        r = Rig(send_time=True); e = Extension(r.bus, 25, start=0.3); r.run(1)
        e.dial(110); r.run(0.5); r.send('\x1bA')
        self.assertEqual(self.broadcasts(r, 20), [])
        e.hangup(); self.assertEqual(self.broadcasts(r, 50), [bytes([26, 12, 28, 21, 59, 1])])

    def test_only_if_clock_is_set(self):
        self.assertEqual(self.broadcasts(Rig(send_time=True), 15, False), [])
        self.assertEqual(len(self.broadcasts(Rig(send_time='always'), 15, False)), 1)
        self.assertEqual(self.broadcasts(Rig(), 15), [])
        for bad in ('immer', 1, None):
            with self.assertRaises(ValueError): txDevTWI.TelexTWI(send_time=bad)

    def test_clock_is_set(self):
        for result, wanted in ((0, True), (5, False), (-1, True)):
            with mock.patch.object(txDevTWI.ctypes, 'CDLL') as lib:
                lib.return_value.adjtimex.return_value = result
                self.assertEqual(txDevTWI.clock_is_set(), wanted)
        with mock.patch.object(txDevTWI.ctypes, 'CDLL', side_effect=OSError):
            self.assertTrue(txDevTWI.clock_is_set())


class Leds(unittest.TestCase):
    """Same display as on the original cards TW39 and ED1000"""
    RED, YELLOW, GREEN, BLUE = 1, 2, 4, 8

    def seen(self, r, seconds):
        """(LEDs which were always on, LEDs which were on at least once)"""
        always, once = 15, 0
        for _ in range(int(seconds / 0.004)):
            r.run(0.004); m = r.bus.core.sim_leds(); always &= m; once |= m
        return always, once

    def test_lamp_test(self):
        r = Rig(); m = []
        for _ in range(4): r.run(0.125); m.append(r.bus.core.sim_leds()); r.run(0.125)
        self.assertEqual(m, [self.RED, self.YELLOW, self.GREEN, self.BLUE])
        r.run(0.5); self.assertEqual(self.seen(r, 2), (0, 0))

    def test_extension_calls(self):
        Y, G, B = self.YELLOW, self.GREEN, self.BLUE
        r = Rig(); e = Extension(r.bus, 25); r.run(1.5)
        e.dial(110); r.run(0.2); self.assertEqual(self.seen(r, 0.3), (Y, Y))
        r.send('\x1bA'); r.run(2); self.assertEqual(self.seen(r, 0.3), (Y, Y))
        r.send(*'RYRY'); r.run(0.1); self.assertEqual(self.seen(r, 0.5), (Y, Y | B)); r.run(1)
        e.type(code('RYRY')); r.run(0.05); self.assertEqual(self.seen(r, 0.5), (Y, Y | G)); r.run(1)
        e.hangup(); r.run(0.2); self.assertEqual(self.seen(r, 0.3), (0, 0))

    def test_extension_is_called(self):
        R, Y, G, B = self.RED, self.YELLOW, self.GREEN, self.BLUE
        r = Rig(main_extensions=['11']); e = Extension(r.bus, 11, start=1); r.run(1.5)
        r.send('\x1bA'); r.run(0.2); self.assertEqual(self.seen(r, 0.5), (R | G, R | G))
        r.run(1); self.assertEqual(self.seen(r, 0.3), (G, G))
        r.send(*'RYRY'); r.run(0.1); self.assertEqual(self.seen(r, 0.5), (G, G | B)); r.run(1)
        e.type(code('RYRY')); r.run(0.05); self.assertEqual(self.seen(r, 0.5), (G, G | Y)); r.run(1)
        r.send('\x1bZ'); r.run(0.5); self.assertEqual(self.seen(r, 0.3), (0, 0))
        e.dial(110); r.run(0.2); self.assertEqual(self.seen(r, 0.3), (Y, Y))

    def test_locked(self):
        r = Rig(); r.run(1.5); r.send('\x1bWB'); r.run(0.2)
        self.assertEqual(self.seen(r, 0.5), (self.BLUE, self.BLUE))
        r.send('\x1bZ'); r.run(0.2); self.assertEqual(self.seen(r, 0.5), (0, 0))

    def test_no_pitelex(self):
        r = Rig(); r.run(1.5); r.link = False; r.run(6)
        self.assertEqual(self.seen(r, 2), (self.RED, self.RED))

    def test_number_in_use(self):
        r = Rig(number='5'); Extension(r.bus, 105, exchange=True); r.run(1.5); on = 0
        for _ in range(280): r.run(0.01); on += r.bus.core.sim_leds() == self.RED
        self.assertAlmostEqual(on, 40, delta=3)     # 0.2 of 1.4 s


class Button(unittest.TestCase):
    def push(self, r, seconds):
        r.bus.key = True; r.run(seconds); r.bus.key = False; r.run(0.3)

    def rig(self, **cfg):
        r = Rig(main_extensions=['11', '12'], **cfg); r.run(1.5); return r

    def test_short_and_long(self):
        for seconds, wanted in ((0.01, []), (0.1, ['S']), (0.7, ['S']), (1, ['L']), (3, ['L'])):
            r = self.rig(button_short='S', button_long='L'); self.push(r, seconds)
            self.assertEqual(r.cmds(), wanted, seconds)

    def test_bouncing(self):
        r = self.rig(button_short='S', button_long='L')
        for down in (1, 0) * 5 + (1,): r.bus.key = down; r.run(0.004)
        r.run(0.1)
        for down in (0, 1) * 5: r.bus.key = down; r.run(0.004)
        r.bus.key = False; r.run(0.3); self.assertEqual(r.cmds(), ['S'])

    def test_lock(self):
        r = self.rig(); core = r.bus.core; e = Extension(r.bus, 11, start=0.2)
        self.push(r, 0.1); self.assertEqual((core.sim_status(), core.sim_leds()), (0, 8))
        self.assertEqual(r.dev.check_direct_dial(0), 'abs')
        r.send('\x1bA'); r.run(0.5); self.assertEqual(r.cmds(), ['ST']); self.assertEqual(e.log, [])
        r.send('\x1bWB'); r.run(0.2); r.send('\x1bZ'); r.run(0.2); self.assertEqual(core.sim_status(), 0)
        core.sim_init(); r.run(2); self.assertEqual(core.sim_status(), 0)     # card restarts
        self.push(r, 1); self.assertEqual(e.log, [])                         # no test page
        self.push(r, 0.1); self.assertEqual((core.sim_status(), core.sim_leds()), (0xA0, 0))

    def test_no_effect_on_connection(self):
        r = self.rig(); e = Extension(r.bus, 25, start=0.2)
        e.dial(110); r.run(0.3); self.push(r, 0.1); self.push(r, 1)
        r.send('\x1bA', *'ABC'); r.run(3); self.push(r, 0.1); self.push(r, 1); r.run(1)
        self.assertEqual(e.state, 'on'); self.assertEqual(plain(e.printed), 'ABC')
        e.hangup(); r.run(0.5); self.assertEqual(r.bus.core.sim_status(), 0xA0)

    def test_testpage(self):
        r = self.rig(); a = Extension(r.bus, 11); a.state = 'on'; a.partner = 50     # busy
        e = Extension(r.bus, 12, start=0.5)
        with mock.patch.object(txDevTWI, 'own_ip', lambda: '192.168.1.23'):
            self.push(r, 1); r.run(3); r.send(*'XYZ'); e.type(code('ABC')); r.run(60)
        text = plain(e.printed)
        self.assertRegex(text, r'^\r\n\nTWI PI-TELEX\r\nIP: 192.168.1.23\r\nDATUM: \d\d\.\d\d\.\d{4} \d\d:\d\d:\d\d\r\n((RY){25}\r\n){5}\n\n$')
        self.assertEqual(e.state, 'off'); self.assertEqual(a.log, []); self.assertEqual(r.out, [])
        self.assertEqual(r.bus.core.sim_status(), 0xA0); self.assertEqual(r.dev._state, 0)

    def test_testpage_not_possible(self):
        r = self.rig(); self.push(r, 1); r.run(0.5)         # nobody there
        self.assertEqual(r.dev._state, 0); self.assertEqual(r.out, [])
        e = Extension(r.bus, 11, start=None)                # printer does not start
        self.push(r, 1); r.run(33); self.assertEqual(e.state, 'off')
        self.assertEqual(r.bus.core.sim_status(), 0xA0); self.assertEqual(r.dev._state, 0)

    def test_own_ip(self): self.assertRegex(txDevTWI.own_ip(), r'^(\d+\.\d+\.\d+\.\d+|-)$')

if __name__ == '__main__': unittest.main()
