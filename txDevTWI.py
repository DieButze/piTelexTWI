#!/usr/bin/python3
"""
Telex Device - TWI-Device of the project "TWI Pi-Telex"

Connects piTelex to the bus (TWI) of an i-Telex system, taking the place of
the i-Telex Ethernet card. The bus itself is handled by the TWI-Karte (see
TWI-Karte/firmware), which is connected to a serial port.

Documentation: doc/txDevTWI.md
"""
__license__     = "GPL3"
__version__     = "0.0.1"

import ctypes
import socket
import time
from collections import deque
from threading import Event, Lock

import serial

import logging
l = logging.getLogger("piTelex." + __name__)

import txCode
import txBase
import txDevITelexCommon
from txDevITelexCommon import decode_ext_from_direct_dial, encode_ext_for_direct_dial

LINK_BAUDRATE = 38400

# States of the TWI-Device
S_IDLE = 0          # no connection
S_FOREIGN = 1       # another piTelex device is dialling, our line is blocked
S_DIALLING = 2      # extension has called us and is dialling
S_CONNECTING = 3    # extension is to be switched on after successful dialling
S_CALLING = 4       # we are calling an extension
S_CONNECTED = 5

# Status bits of i-Telex cards
ST_FREE = 0x80
ST_EXCHANGE = 0x20

# At most this many codes are sent to the card at once, and only if its buffer
# (63 codes) doesn't contain more than this.
CHUNK = 20

#######

def ext_to_addr(ext) -> int:
    """
    Convert extension number ("0".."9", "00".."99") to bus address (1..110).
    """
    ext = str(ext).strip()
    if not (ext.isdecimal() and len(ext) in (1, 2)):
        raise ValueError("TWI: invalid extension number {!r}".format(ext))
    return encode_ext_for_direct_dial(ext)


def ext_range(text) -> list:
    """
    Convert "25", "70-78" or "19,70-78" to a list of bus addresses.
    """
    ret = []
    for part in str(text).split(','):
        first, _, last = part.strip().partition('-')
        last = last or first
        if len(first) != len(last) or int(first) > int(last):
            raise ValueError("TWI: invalid extension range {!r}".format(text))
        for n in range(int(first), int(last) + 1):
            ret.append(ext_to_addr(str(n).zfill(len(first))))
    return ret


def frame(payload:str) -> bytes:
    """ Add checksum and line end """
    c = 0
    for b in payload.encode('ascii'):
        c ^= b
    return '{}*{:02X}\n'.format(payload, c).encode('ascii')


def unframe(line:bytes):
    """ Check and remove checksum; return None if faulty """
    try:
        payload = line[:-3].decode('ascii')
    except UnicodeDecodeError:
        return None
    if payload and frame(payload) == line + b'\n':
        return payload
    return None


def clock_is_set() -> bool:
    """
    Ask the kernel (Linux) if the system clock has been set by a time server.
    Without a battery-backed clock, e.g. on the Raspberry Pi Zero 2 W, it is
    wrong after switching on. Return True if the kernel cannot tell.
    """
    TIME_ERROR = 5      # clock not synchronised
    try:
        # struct timex has at most 208 bytes; all zero: only read
        return ctypes.CDLL(None).adjtimex(ctypes.create_string_buffer(512)) != TIME_ERROR
    except (AttributeError, OSError, TypeError):    # not Linux
        return True


def own_ip() -> str:
    """ IP address of this computer in the local network """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            # UDP: only selects the interface, nothing is sent
            s.connect(('192.0.2.1', 9))
            return s.getsockname()[0]
        except OSError:
            return '-'

#######

class TelexTWI(txBase.TelexBase):
    def __init__(self, **params):
        super().__init__()

        self.id = 'TWI'
        self.params = params

        self._portname = params.get('portname', '/dev/serial0')

        number = str(params.get('number', '0'))
        if len(number) != 1:
            raise ValueError("TWI: 'number' must have one digit, but is {!r}".format(number))
        self._addr = ext_to_addr(number)

        self._main = [ext_to_addr(e) for e in params.get('main_extensions', [])]
        if not self._main:
            l.warning("No 'main_extensions' configured, incoming calls need direct dialling")
        self._selection = params.get('main_selection', 'rotate')
        if self._selection not in ('rotate', 'first'):
            raise ValueError("TWI: 'main_selection' must be 'rotate' or 'first'")
        self._next_main = 0

        self._direct_dial = params.get('direct_dial', True)
        self._direct_dial_allowed = set()
        for e in params.get('direct_dial_allowed', []):
            self._direct_dial_allowed.update(ext_range(e))
        self._direct_dial_map = {ext_to_addr(k): ext_to_addr(v)
            for k, v in params.get('direct_dial_map', {}).items()}
        self._direct_dial_fallback = params.get('direct_dial_fallback', False)

        self._new_handshake = params.get('new_handshake', False)
        self._print_delay = float(params.get('print_delay', 1.5))
        if not 0 <= self._print_delay <= 60:
            raise ValueError("TWI: 'print_delay' must be between 0 and 60")
        self._send_time = params.get('send_time', False)
        if self._send_time is not True and self._send_time not in (False, 'always'):
            raise ValueError("TWI: 'send_time' must be true, false or 'always'")
        self._clock_set = self._send_time == 'always'
        # Button on the card: 'lock', 'testpage', piTelex command or '' (none)
        self._button = (params.get('button_short', 'lock'), params.get('button_long', 'testpage'))
        for b in self._button:
            if not isinstance(b, str):
                raise ValueError("TWI: invalid button function {!r}".format(b))

        # Properties of the single extensions; defaults in _profile_default
        self._profile_default = {
            'baudrate': params.get('baudrate', 50),
            'coding': params.get('coding', 0),
            }
        self._profiles = {}
        for exts, profile in params.get('extensions', {}).items():
            for addr in ext_range(exts):
                self._profiles[addr] = {**self._profile_default, **profile}
        for profile in [self._profile_default, *self._profiles.values()]:
            if not 25 <= profile['baudrate'] <= 250:
                raise ValueError("TWI: invalid baud rate {!r}".format(profile['baudrate']))

        self._rx_buffer = []        # to piTelex
        self._text = deque()        # to extension
        self._card_buffer = 0       # codes in buffer of the card
        self._await_buffer = False
        self._state = S_IDLE
        self._closing = False       # hang up when everything is printed
        self._hangup_time = 0       # hang up at the latest if printer doesn't start
        self._hangup_sent = False
        self._recall = False        # call requested while still hanging up
        self._locked = False        # by the button on the card
        self._testpage = False      # we are printing the test page
        self._hunt = []             # extensions still to try
        self._partner = 0
        self._requested = 0         # extension wanted by direct dialling
        self._codec = None

        self._tty = None
        self._line = b''
        self._card_ready = False
        self._next_open = 0
        self._next_config = 0
        self._tick2Hz = 0
        self._last_minute = None

        # Status queries, used from the threads of the i-Telex server
        self._query_lock = Lock()
        self._query_event = Event()
        self._query_addr = 0
        self._query_send = False
        self._query_result = None

        # The i-Telex server asks us before it accepts a call
        txDevITelexCommon.TelexITelexCommon.direct_dial_handler = self.check_direct_dial

    # -----

    def exit(self):
        txDevITelexCommon.TelexITelexCommon.direct_dial_handler = None
        if self._tty:
            self._send('X')
            self._send('E0')
        if self._tty:
            self._tty.flush()
            self._tty.close()
            self._tty = None

    # =====

    def read(self) -> str:
        if self._rx_buffer:
            return self._rx_buffer.pop(0)

    # -----

    def write(self, a:str, source:str):
        if not a:
            return

        if len(a) > 1:
            if a[0] == '\x1b':
                self._command(a[1:])
            return

        if self._state >= S_CONNECTING and a != '@' and not self._testpage:
            if a == '#':   # WRU, see txDevRPiTTY
                a = '@'
            self._text.append(a)

    # -----

    def _command(self, a:str):
        if a == 'A':
            if self._state == S_DIALLING:
                # Connection established: switch on the calling extension
                self._state = S_CONNECTING
                self._send('A')
            elif self._closing:
                self._recall = True
            elif self._state == S_IDLE:
                self._call()

        elif a == 'WB':
            if self._state == S_IDLE:
                self._state = S_FOREIGN
                self._send('E0')

        elif a in ('Z', 'ZZ'):
            self._recall = False
            if self._state == S_FOREIGN:
                self._state = S_IDLE
                self._send('E0' if self._locked else 'E1')
            elif self._state != S_IDLE and not self._closing:
                self._closing = True
                self._hangup_time = time.monotonic() + 20
                self._hunt = []
                if self._state in (S_DIALLING, S_CALLING):
                    self._hangup()
                # else: idle() hangs up as soon as everything is printed

    # =====

    def idle(self):
        if not self._tty:
            self._open()
            return
        try:
            data = self._tty.read(256)
        except (serial.SerialException, OSError) as e:
            self._lost(e)
            return
        if data:
            *lines, self._line = (self._line + data).split(b'\n')
            if len(self._line) > 100:   # garbage
                self._line = b''
            for line in lines:
                payload = unframe(line)
                if payload:
                    l.debug("from card: {!r}".format(payload))
                    try:
                        self._message(payload[0], payload[1:])
                    except (ValueError, IndexError):
                        l.warning("Unknown message from TWI-Karte: {!r}".format(payload))
                else:
                    l.info("Faulty line from TWI-Karte ignored: {!r}".format(line))

        if self._query_send and self._card_ready:
            self._query_send = False
            self._send('S{}'.format(self._query_addr))

        if self._state == S_CONNECTED and not self._await_buffer:
            if self._text:
                if self._card_buffer <= CHUNK:
                    codes = bytearray()
                    # one character may need two codes
                    while self._text and len(codes) < CHUNK - 1:
                        codes += self._codec.encodeA2BM(self._text.popleft())
                    if codes:
                        self._await_buffer = True
                        self._send('T' + codes.hex().upper())
            elif self._closing and not self._card_buffer:
                self._hangup()
        elif self._closing and self._state != S_CONNECTED and time.monotonic() > self._hangup_time:
            self._hangup()

    # -----

    def _hangup(self):
        if not self._hangup_sent:
            self._hangup_sent = True
            self._text.clear()
            self._send('X')

    # -----

    def idle2Hz(self):
        self._tick2Hz += 1
        if self._tty:
            if self._tick2Hz % 2:
                self._send('H')
            if self._next_config and time.monotonic() >= self._next_config:
                self._configure()
        if self._state == S_CONNECTED and not self._testpage:
            self._emit('~' + str(len(self._text) + self._card_buffer))
        if self._send_time:
            self._broadcast_time()

    # -----

    def _broadcast_time(self):
        """ Send the time to all cards at the start of a minute """
        t = time.localtime()
        # Seconds cannot be sent, so skip this minute if it is not just
        # beginning or if there is a connection.
        if t.tm_min != self._last_minute and t.tm_sec < 3:
            self._last_minute = t.tm_min
            if not self._clock_set:
                self._clock_set = clock_is_set()
            if self._clock_set and self._card_ready and self._state == S_IDLE and not self._partner:
                self._send('U{},{},{},{},{},{}'.format(t.tm_year - 2000, t.tm_mon,
                    t.tm_mday, t.tm_hour, t.tm_min, t.tm_wday + 1))

    # =====
    # serial link

    def _open_port(self):
        return serial.Serial(self._portname, LINK_BAUDRATE, timeout=0, write_timeout=1)

    # -----

    def _open(self):
        if time.monotonic() < self._next_open:
            return
        try:
            self._tty = self._open_port()
        except (serial.SerialException, OSError) as e:
            if not self._next_open:
                l.error("Cannot open port of TWI-Karte, will keep trying: {!s}".format(e))
            self._next_open = time.monotonic() + 5
            return
        l.info("Port of TWI-Karte opened: {}".format(self._portname))
        self._line = b''
        self._send('V')
        self._configure()

    # -----

    def _lost(self, e):
        l.error("Connection to TWI-Karte lost: {!s}".format(e))
        try:
            self._tty.close()
        except Exception:
            pass
        self._tty = None
        self._next_open = time.monotonic() + 5
        self._card_ready = False
        self._ended()

    # -----

    def _send(self, payload:str):
        if not self._tty:
            return
        l.debug("to card: {!r}".format(payload))
        try:
            self._tty.write(frame(payload))
        except (serial.SerialException, OSError) as e:
            self._lost(e)

    # -----

    def _configure(self):
        self._card_ready = False
        # Repeat if there is no answer
        self._next_config = time.monotonic() + 10
        self._send('C{},{},{}'.format(self._addr, int(self._print_delay * 1000),
            1 if self._new_handshake else 0))

    # =====

    def _message(self, cmd:str, arg:str):
        """ Process message from card """
        if cmd == 't':   # character typed
            if self._state == S_CONNECTED and not self._closing:
                if self._codec._mode is None:
                    self._codec._mode = 0   # letters after switching on
                for a in self._codec.decodeBM2A(bytes.fromhex(arg)):
                    self._rx_buffer.append(a)

        elif cmd == 'b':   # number of codes in buffer
            self._card_buffer = int(arg)
            self._await_buffer = False

        elif cmd == 'w':   # digit dialled
            if self._state == S_DIALLING:
                self._rx_buffer.append(str(int(arg)))

        elif cmd == 'i':   # extension wants a connection
            if self._state == S_IDLE:
                self._set_partner(int(arg))

        elif cmd == 'a':   # extension may dial now
            if self._state == S_IDLE and self._partner:
                self._state = S_DIALLING
                l.info("Extension {} is dialling".format(decode_ext_from_direct_dial(self._partner)))
                self._emit('AT')
            else:
                self._send('X')

        elif cmd == 'o':   # printer of the extension is running
            if self._state in (S_CONNECTING, S_CALLING):
                self._state = S_CONNECTED
                self._card_buffer = 0
                self._await_buffer = False
                if not self._testpage:
                    self._emit('AA')
                    self._emit('~' + str(len(self._text)))

        elif cmd == 'k':   # result of calling an extension
            addr, result = (int(i) for i in arg.split(','))
            if self._state != S_CALLING or addr != self._partner:
                return
            ext = decode_ext_from_direct_dial(addr)
            if result == 0:
                l.info("Extension {} called".format(ext))
                if addr in self._main:
                    self._next_main = (self._main.index(addr) + 1) % len(self._main)
            else:
                l.info("Extension {} {}".format(ext, {1: 'is busy', 2: 'does not answer'}.get(result, 'cannot be called now')))
                if self._closing and not self._testpage or result == 3:
                    self._ended()
                else:
                    self._call_next()

        elif cmd == 'x':   # connection has ended
            if arg == '2':
                l.warning("Extension does not respond any more")
            self._ended()

        elif cmd == 's':   # status of an extension
            addr, status = arg.split(',')
            if int(addr) == self._query_addr:
                self._query_result = None if status == '-' else int(status, 16)
                self._query_event.set()

        elif cmd == 'r':   # card has been restarted or has missed us
            l.info("TWI-Karte requests configuration")
            self._ended()
            self._send('V')     # may be lost if opening the port has reset the card
            self._configure()

        elif cmd == 'c':   # result of configuration
            addr, result = arg.split(',')
            if int(addr) != self._addr:
                return
            if result == '0':
                self._next_config = 0
                self._card_ready = True
                self._send('E0' if self._state == S_FOREIGN or self._locked else 'E1')
                l.info("TWI-Karte ready, extension {}".format(decode_ext_from_direct_dial(self._addr)))
            else:
                self._next_config = time.monotonic() + 30
                l.error("Extension {} is already in use on the bus, TWI-Karte is inactive".format(
                    decode_ext_from_direct_dial(self._addr)))

        elif cmd == 'v':
            l.info("Firmware version of TWI-Karte: {}".format(arg))

        elif cmd == 'p':
            self._button_pressed(self._button[arg == '1'])

        elif cmd == '?':
            l.warning("TWI-Karte has received a faulty command")
            self._await_buffer = False

        else:
            raise ValueError

    # =====
    # button on the card

    def _button_pressed(self, function:str):
        """
        'lock' and 'testpage' work like on the Ethernet card, i.e. only while
        there is no connection. Anything else is a piTelex command.
        """
        if function not in ('lock', 'testpage'):
            if function:
                self._emit(function)
        elif self._state != S_IDLE or self._partner or not self._card_ready:
            pass
        elif function == 'lock':
            self._locked = not self._locked
            l.info("Line {} by button".format('locked' if self._locked else 'unlocked'))
            self._send('E0' if self._locked else 'E1')
        elif not self._locked:
            l.info("Test page requested by button")
            # Other modules don't take part, so this is a connection which is
            # closing from the beginning.
            self._testpage = self._closing = True
            self._hangup_time = time.monotonic() + 30
            self._text.extend(self._testpage_text())
            self._call()

    # -----

    def _testpage_text(self) -> str:
        return ('\r\n\nTWI PI-TELEX\r\nIP: {}\r\nDATUM: {}\r\n'.format(own_ip(),
            time.strftime('%d.%m.%Y %H:%M:%S')) + ('RY' * 25 + '\r\n') * 5 + '\n\n')

    # -----

    def _emit(self, cmd:str):
        self._rx_buffer.append('\x1b' + cmd)

    # -----

    def _set_partner(self, addr:int):
        """ Prepare for speed and code of the extension """
        self._partner = addr
        profile = self._profiles.get(addr, self._profile_default)
        self._codec = txCode.BaudotMurrayCode(False, coding=profile['coding'])
        self._send('B{}'.format(round(1000000 / profile['baudrate'])))

    # -----

    def _ended(self):
        """ Connection to extension is closed """
        recall = self._recall
        if self._state in (S_IDLE, S_FOREIGN):
            self._partner = 0
            return
        if not self._closing:
            self._emit('ST')
        # Everything is printed or will never be
        if not self._testpage:
            self._emit('~0')
        self._testpage = False
        self._state = S_IDLE
        self._closing = self._hangup_sent = self._recall = self._await_buffer = False
        self._card_buffer = 0
        self._text.clear()
        self._hunt = []
        self._partner = 0
        if recall:
            self._call()

    # =====
    # incoming calls

    def _main_order(self) -> list:
        """ Main extensions in the order in which they are to be tried """
        n = self._next_main if self._selection == 'rotate' else 0
        return self._main[n:] + self._main[:n]

    # -----

    def _call(self):
        if self._requested:
            self._hunt = [self._requested]
            if self._direct_dial_fallback:
                self._hunt += [a for a in self._main_order() if a != self._requested]
            self._requested = 0
        else:
            self._hunt = self._main_order()
        if self._locked:
            self._hunt = []
        self._state = S_CALLING
        self._call_next()

    # -----

    def _call_next(self):
        if self._hunt and self._card_ready:
            self._set_partner(self._hunt.pop(0))
            self._send('K{}'.format(self._partner))
        else:
            l.warning("Incoming call: no extension available")
            self._ended()

    # -----

    def _query(self, addr:int):
        """
        Return status byte of an extension or None. Called by other threads.
        """
        self._query_event.clear()
        self._query_result = None
        self._query_addr = addr
        self._query_send = True
        if not self._query_event.wait(1.0):
            l.warning("TWI-Karte does not answer status query")
        return self._query_result

    # -----

    def _is_callable(self, addr:int):
        """ True: free, False: busy, None: not present or no teleprinter """
        status = self._query(addr)
        if status is None:
            return None
        if not status & ST_FREE:
            return False
        return None if status & ST_EXCHANGE else True

    # -----

    def check_direct_dial(self, addr:int) -> str:
        """
        Called by the i-Telex server (in its thread) when a call with direct
        dial packet arrives. addr is the content of the packet, i.e. a bus
        address: 0 (none) and 110 (extension 0) mean the main extension.

        Return '' to accept the call, i-Telex error code otherwise.
        """
        with self._query_lock:
            self._requested = 0
            if not self._card_ready or self._locked:
                return 'abs'
            if self._state != S_IDLE or self._partner:
                return 'occ'

            if addr not in (0, 110):
                addr = self._direct_dial_map.get(addr, addr)
                if not self._direct_dial or not 1 <= addr <= 110 or addr == self._addr:
                    return 'na'
                if self._direct_dial_allowed and addr not in self._direct_dial_allowed:
                    return 'na'
                free = self._is_callable(addr)
                if free:
                    self._requested = addr
                    return ''
                if not self._direct_dial_fallback:
                    return 'na' if free is None else 'occ'

            for main in self._main_order():
                if self._is_callable(main):
                    return ''
            return 'occ' if self._main else 'na'

#######
