"""
TWI Pi-Telex: gemeinsamer Teil der Testscripts (unabhaengig von piTelex).

Serielle Verbindung zur TWI-Karte, Logdatei, CCITT-2-Code und Testtext.
Protokoll: siehe doc/txDevTWI.md, Abschnitt 5.
"""
import datetime
import os
import queue
import sys
import threading
import time

try:
    import serial
    import serial.tools.list_ports
except ImportError:
    print("Das Paket pyserial fehlt. Bitte einmal ausfuehren:\n\n    py -m pip install pyserial\n")
    input("Enter zum Beenden")
    sys.exit(1)

try:
    import msvcrt
except ImportError:         # nicht unter Windows: Tasten stehen nicht zur Verfuegung
    msvcrt = None

LINK_BAUD = 38400

# ---------------------------------------------------------------- CCITT-2

BU, ZI = 0x1F, 0x1B
BUCHSTABEN = "\0E\nA SIU\rDRJNFCKTZLWHYPQOBG\0MXV\0"
ZIFFERN = "\0" "3\n- '87\r\0" "4\0" ",\0:(5+)2\0" "6019?\0\0./=\0"
WERDA, KLINGEL = 0x09, 0x0B                 # auf der Ziffernseite
NAMEN_ZI = {WERDA: '<WER DA>', KLINGEL: '<KLINGEL>',
            0x0D: '<ZI-F>', 0x1A: '<ZI-G>', 0x14: '<ZI-H>'}


def kodieren(teile):
    """Texte und einzelne Codes (int, auf der Ziffernseite) in Codes wandeln"""
    codes, seite = [BU], BU
    for teil in teile:
        for z in ([teil] if isinstance(teil, int) else teil):
            if isinstance(z, int):
                neu, code = (seite if z == 0 else ZI), z
            elif z in BUCHSTABEN and (seite == BU or z not in ZIFFERN):
                neu, code = BU, BUCHSTABEN.index(z)
            else:
                neu, code = ZI, ZIFFERN.index(z)
            if neu != seite:
                codes.append(neu)
                seite = neu
            codes.append(code)
    return codes


# Kompletter Zeichenvorrat. "Wer da?" steht am Ende, weil der Fernschreiber
# darauf mit seinem Kennungsgeber antwortet.
TESTTEXT = [
    "\r\n\nTWI PI-TELEX TEST\r\n",
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ\r\n",
    "1234567890\r\n",
    "- ' ( ) + / : = ? , .\r\n",
    "RYRYRYRYRYRYRYRYRYRY\r\n",
    "ZI F G H: ", 0x0D, " ", 0x1A, " ", 0x14, "\r\n",
    "CODE 32: X", 0, "X\r\n",
    "KLINGEL: ", KLINGEL, KLINGEL, KLINGEL, "\r\n",
    "WER DA: ", WERDA,
]


class Dekoder:
    """Empfangene Codes in lesbaren Text wandeln"""
    def __init__(self):
        self.seite = BU

    def zeichen(self, code):
        if code in (BU, ZI):
            self.seite = code
            return ''
        if code == 0:
            return '<CODE 32>'
        if self.seite == ZI and code in NAMEN_ZI:
            return NAMEN_ZI[code]
        return (BUCHSTABEN if self.seite == BU else ZIFFERN)[code]

# ---------------------------------------------------------------- Nummern


def nummer_zu_adresse(n):
    """'0'..'9' -> 110, 101..109; '00'..'99' -> 100, 1..99; sonst None"""
    if not (n.isascii() and n.isdigit() and len(n) in (1, 2)):
        return None
    if len(n) == 1:
        return 100 + int(n) if n != '0' else 110
    return int(n) or 100


def adresse_zu_nummer(a):
    if a > 100:
        return str(a % 10)
    return '{:02d}'.format(a % 100)


def status_text(s):
    if s is None:
        return "keine Antwort (nicht vorhanden)"
    if not s & 0x80:
        return "besetzt oder deaktiviert"
    if s & 0x20:
        return "frei, Leitungskarte (z. B. Ethernet oder Modem)"
    if s & 0x10:
        return "frei, Spezialgeraet"
    return "frei"

# ---------------------------------------------------------------- Logdatei


class Log:
    def __init__(self, name):
        ordner = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'log')
        os.makedirs(ordner, exist_ok=True)
        self.pfad = os.path.join(ordner, '{}_{:%Y-%m-%d_%H-%M-%S}.log'.format(
            name, datetime.datetime.now()))
        self._datei = open(self.pfad, 'w', encoding='utf-8')
        self._sperre = threading.Lock()

    def __call__(self, art, text):
        zeit = datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]
        with self._sperre:
            self._datei.write('{}  {:<7} {}\n'.format(zeit, art, text))
            self._datei.flush()     # auch bei Absturz vollstaendig

# ---------------------------------------------------------------- Karte


def rahmen(nutzdaten):
    summe = 0
    for b in nutzdaten.encode('ascii'):
        summe ^= b
    return '{}*{:02X}\n'.format(nutzdaten, summe).encode('ascii')


def erklaeren(m):
    """Meldung der Karte im Klartext, fuer die Logdatei"""
    c, arg = m[0], m[1:]
    try:
        if c == 'i': return "Nebenstelle {} belegt die Karte".format(adresse_zu_nummer(int(arg)))
        if c in 'ks':
            a, w = arg.split(',')
            if c == 's':
                w = status_text(None if w == '-' else int(w, 16))
            else:
                w = {'0': 'angerufen', '1': 'besetzt', '2': 'keine Antwort'}.get(w, 'nicht moeglich')
            return "Nebenstelle {}: {}".format(adresse_zu_nummer(int(a)), w)
        if c == 'c': return "Nummer angenommen" if arg.endswith(',0') else "Nummer auf dem Bus schon vergeben"
        if c == 'x': return "getrennt: " + {'0': 'von hier', '1': 'von der Nebenstelle',
                                            '2': 'Nebenstelle antwortet nicht mehr'}.get(arg, arg)
        if c == 'b': return "{} Codes im Sendepuffer".format(arg)
        if c == 'w': return "Ziffer gewaehlt"
        if c == 'p': return "Taster lang gedrueckt" if arg == '1' else "Taster kurz gedrueckt"
    except (ValueError, IndexError):
        pass
    return {'r': "Karte moechte konfiguriert werden", 'a': "Nebenstelle darf waehlen",
            'o': "verbunden, Fernschreiber laeuft", 't': "Zeichen empfangen",
            'v': "Firmware-Version",
            '?': "Karte hat einen fehlerhaften Befehl erhalten"}.get(c, "unbekannt")


class Karte:
    """
    Verbindung zur TWI-Karte. Ein eigener Thread liest, schreibt die Logdatei
    und sendet Lebenszeichen, damit Eingaben beliebig lange dauern duerfen.
    """
    def __init__(self, port, log, freigeben):
        self.log = log
        self.freigeben = freigeben      # duerfen Nebenstellen uns anrufen?
        self.meldungen = queue.Queue()
        self.adresse = None
        self.fehler = None
        self._sperre = threading.Lock()
        self._ende = False
        self._tty = serial.Serial(port, LINK_BAUD, timeout=0.02, write_timeout=2)
        self._thread = threading.Thread(target=self._lesen, daemon=True)
        self._thread.start()

    def senden(self, nutzdaten):
        self.log('->Karte', nutzdaten)
        try:
            with self._sperre:
                self._tty.write(rahmen(nutzdaten))
        except (serial.SerialException, OSError) as e:
            self._verloren(e)

    def _verloren(self, e):
        if self.fehler is None and not self._ende:
            self.fehler = str(e)
            self.log('FEHLER', "Serielle Verbindung verloren: " + self.fehler)

    def _lesen(self):
        rest, lebenszeichen = b'', time.monotonic()
        while not self._ende and self.fehler is None:
            try:
                daten = self._tty.read(256)
            except (serial.SerialException, OSError) as e:
                self._verloren(e)
                return
            if daten:
                *zeilen, rest = (rest + daten).split(b'\n')
                for z in zeilen:
                    self._zeile(z)
                if len(rest) > 200:
                    self.log('FEHLER', "Keine gueltigen Zeilen, empfangen: {!r}".format(rest))
                    rest = b''
            if time.monotonic() - lebenszeichen >= 1:
                lebenszeichen = time.monotonic()
                self.senden('H')

    def _zeile(self, z):
        m = z[:-3].decode('ascii', 'replace')
        if not m or not m.isascii() or rahmen(m) != z + b'\n':
            self.log('FEHLER', "Fehlerhafte Zeile empfangen: {!r}".format(z))
            return
        self.log('<-Karte', '{:<12} {}'.format(m, erklaeren(m)))
        if m[0] == 'r' and self.adresse:
            self.senden('V')            # Karte wurde neu gestartet
            self._konfiguration()
        if m[0] == 'c' and self.freigeben and m.endswith(',0'):
            self.senden('E1')
        self.meldungen.put(m)

    def _konfiguration(self):
        self.senden('C{},1500,0'.format(self.adresse))

    def nummer_setzen(self, adresse):
        """True: ok, False: Nummer vergeben, None: Karte antwortet nicht"""
        self.adresse = adresse
        self.senden('V')
        for _ in range(3):
            self._konfiguration()
            m = self.warten('c', 2)
            if m:
                return m.endswith(',0')
        return None

    def warten(self, arten, sekunden):
        """Naechste Meldung einer der Arten, andere werden uebergangen"""
        ende = time.monotonic() + sekunden
        while self.fehler is None:
            try:
                m = self.meldungen.get(timeout=max(0, min(0.2, ende - time.monotonic())))
            except queue.Empty:
                if time.monotonic() >= ende:
                    return None
                continue
            if m[0] in arten:
                return m
        return None

    def meldung(self):
        try:
            return self.meldungen.get(timeout=0.05)
        except queue.Empty:
            return None

    def schliessen(self):
        self.senden('X')
        self.senden('E0')
        time.sleep(0.3)
        self._ende = True
        self._thread.join(1)
        self._tty.close()


class Sender:
    """Schickt Codes nur so schnell, wie der Fernschreiber sie druckt"""
    def __init__(self, karte):
        self.karte = karte
        self.codes = []
        self.puffer = 0
        self.warte = False

    @property
    def fertig(self):
        return not self.codes and not self.puffer and not self.warte

    def meldung(self, m):
        if m[0] == 'b':
            self.puffer, self.warte = int(m[1:]), False
        elif m[0] == '?':
            self.warte = False

    def weiter(self):
        if self.codes and not self.warte and self.puffer <= 20:
            block, self.codes = self.codes[:20], self.codes[20:]
            self.warte = True
            self.karte.senden('T' + bytes(block).hex().upper())

# ---------------------------------------------------------------- Bedienung


def taste():
    """Gedrueckte Taste als Grossbuchstabe, sonst None"""
    if msvcrt and msvcrt.kbhit():
        t = msvcrt.getwch()
        if t in '\x00\xe0':         # Sondertaste: zweiten Teil verwerfen
            msvcrt.getwch()
            return None
        if t == '\x03':
            raise KeyboardInterrupt
        return t.upper()
    return None


def fragen(text, vorgabe, umwandeln):
    while True:
        e = input('{} [{}]: '.format(text, vorgabe)).strip() or vorgabe
        wert = umwandeln(e)
        if wert is not None:
            return e, wert
        print("  Ungueltige Eingabe.")


def port_fragen():
    ports = sorted(serial.tools.list_ports.comports(), key=lambda p: p.device)
    print("\nVorhandene Anschluesse:")
    for n, p in enumerate(ports, 1):
        print("  {}: {}  {}".format(n, p.device, p.description))
    if not ports:
        print("  keine gefunden - Adapter angesteckt, Treiber installiert?")

    def wandeln(e):
        if e.isdigit() and 1 <= int(e) <= len(ports):
            return ports[int(e) - 1].device
        return e.upper() if e.upper().startswith('COM') else None
    return fragen("Anschluss der TWI-Karte (Zeilennummer oder z. B. COM3)",
                  ports[0].device if ports else 'COM3', wandeln)[1]


def baud_fragen():
    """Bitlaenge in us"""
    def wandeln(e):
        try:
            b = float(e.replace(',', '.'))
        except ValueError:
            return None
        return round(1000000 / b) if 25 <= b <= 250 else None
    return fragen("Geschwindigkeit des Fernschreibers in Baud", '50', wandeln)[1]


def starten(name, titel, ablauf, freigeben, mit_baud=True):
    """Gemeinsamer Rahmen der Scripts"""
    print(titel)
    print('=' * len(titel))
    log = Log(name)
    print("Logdatei: " + log.pfad + "\n")
    karte = None
    try:
        nummer, adresse = fragen("Welche Nummer soll die TWI-Karte bekommen (0 bis 9)", '0',
            lambda e: nummer_zu_adresse(e) if len(e) == 1 else None)
        port = port_fragen()
        bit_us = baud_fragen() if mit_baud else 20000
        log('INFO', "{}; Nummer {} (Busadresse {}), Anschluss {}, Bitlaenge {} us".format(
            titel, nummer, adresse, port, bit_us))
        try:
            karte = Karte(port, log, freigeben)
        except (serial.SerialException, OSError) as e:
            log('FEHLER', "Anschluss laesst sich nicht oeffnen: {}".format(e))
            print("\nFEHLER: {} laesst sich nicht oeffnen:\n  {}".format(port, e))
            return
        print("\nVerbinde mit der TWI-Karte ...")
        ok = karte.nummer_setzen(adresse)
        if ok is None:
            log('FEHLER', "Karte antwortet nicht")
            print("FEHLER: Die TWI-Karte antwortet nicht. Bitte pruefen:\n"
                  "  - Hat die Karte Strom und ist die neue Firmware eingespielt?\n"
                  "    (Die rote LED leuchtet, solange keine Verbindung besteht.)\n"
                  "  - Richtiger COM-Anschluss?\n"
                  "  - Nullmodem-Kabel verwendet (Leitungen 2 und 3 gekreuzt)?")
            return
        if not ok:
            log('FEHLER', "Nummer schon vergeben")
            print("FEHLER: Die Nummer {} benutzt schon eine andere Karte auf dem Bus,\n"
                  "z. B. die Ethernetkarte.".format(nummer))
            return
        print("TWI-Karte bereit, Nummer {}.\n".format(nummer))
        karte.senden('B{}'.format(bit_us))
        ablauf(karte, log, bit_us)
        if karte.fehler:
            print("\nFEHLER: Serielle Verbindung verloren: " + karte.fehler)
    except KeyboardInterrupt:
        log('INFO', "Abbruch mit Strg+C")
    except Exception as e:
        import traceback
        log('FEHLER', traceback.format_exc())
        print("\nUnerwarteter Fehler, Einzelheiten in der Logdatei: {!r}".format(e))
    finally:
        if karte:
            karte.schliessen()
        log('INFO', "Ende")
        print("\nLogdatei: " + log.pfad)
        try:
            input("Enter zum Beenden")
        except (EOFError, KeyboardInterrupt):
            pass
