"""
TWI Pi-Telex, Test 4: Anruf von aussen.

Ruft piTelex ueber das Netzwerk an wie eine i-Telex-Gegenstelle, schickt einen
kurzen Text mit "Wer da?" und zeigt, was zurueckkommt. Die TWI-Karte ist dabei
am Raspberry Pi angeschlossen, nicht an diesem Rechner.

Start unter Windows:  py test4_anruf_von_aussen.py
"""
import socket
import time
from twi_gemeinsam import Dekoder, Log, WERDA, fragen, kodieren, nummer_zu_adresse, taste

PORT = 2342
STILLE = 15         # wird so lange nichts gedruckt oder gesendet, wird getrennt
START = 40          # so lange darf der Anlauf des Fernschreibers dauern
GRUENDE = {'abs': "Leitung gesperrt oder TWI-Karte nicht bereit",
           'occ': "besetzt",
           'na': "Durchwahl nicht vorhanden oder nicht erlaubt",
           'der': "Fernschreiber ist nicht angelaufen",
           'nc': "keine Verbindung moeglich"}


def drehen(code):
    """Im Netzwerk laeuft das hoechstwertige Bit zuerst"""
    return int('{:05b}'.format(code & 31)[::-1], 2)


def lesen(s, anzahl):
    daten = b''
    while len(daten) < anzahl:
        teil = s.recv(anzahl - len(daten))
        if not teil:
            raise ConnectionError("Verbindung wurde geschlossen")
        daten += teil
    return daten


def anrufen(log, host, port, durchwahl):
    """durchwahl: Busadresse, 0 = Hauptanschluss"""
    def melden(text):
        log('INFO', text)
        print(text)

    def senden(art, daten=b''):
        log('->', bytes([art, len(daten)]).hex() + daten.hex())
        s.sendall(bytes([art, len(daten)]) + daten)

    dekoder, empfangen = Dekoder(), 0
    text = bytes(drehen(c) for c in kodieren(
        ["\r\nTEST VON AUSSEN ", time.strftime('%d.%m.%Y %H:%M'), "\r\nRYRYRYRYRY\r\n", WERDA]))
    try:
        s = socket.create_connection((host, port), timeout=5)
    except OSError as e:
        melden("piTelex ist nicht erreichbar: {}".format(e))
        return
    with s:
        try:
            senden(7, b'\x01')                      # Protokollversion
            senden(1, bytes([durchwahl]))
            print("Verbunden, warte auf den Fernschreiber (Taste X = trennen) ...\n")
            letztes, gedruckt, angenommen = time.monotonic(), None, False
            while taste() != 'X' and time.monotonic() - letztes < (STILLE if angenommen else START):
                s.settimeout(0.1)
                try:
                    art = s.recv(1)
                except socket.timeout:
                    continue
                if not art:
                    raise ConnectionError("Verbindung wurde geschlossen")
                s.settimeout(5)
                daten = lesen(s, lesen(s, 1)[0])
                log('<-', art.hex() + bytes([len(daten)]).hex() + daten.hex())
                if art[0] in (2, 6) and not angenommen:
                    # erst jetzt senden, sonst kann eine Abweisung verloren gehen
                    angenommen, letztes = True, time.monotonic()
                    for i in range(0, len(text), 40):
                        senden(2, text[i:i + 40])
                if art[0] == 6 and daten != gedruckt:
                    gedruckt, letztes = daten, time.monotonic()     # es wird noch gedruckt
                elif art[0] == 2:
                    letztes = time.monotonic()
                    empfangen += len(daten)
                    zeichen = ''.join(dekoder.zeichen(drehen(c)) for c in daten)
                    log('TEXT', repr(zeichen))
                    print(zeichen, end='', flush=True)
                    senden(6, bytes([empfangen & 255]))
                elif art[0] == 3:
                    melden("\nDie Gegenstelle hat getrennt.")
                    return
                elif art[0] == 4:
                    grund = daten.decode('ascii', 'replace').rstrip('\0')
                    melden("\nAbgewiesen mit '{}': {}".format(grund, GRUENDE.get(grund, "unbekannt")))
                    return
            senden(3)
            melden("\nGetrennt von hier." if angenommen else "\nKeine Antwort, getrennt.")
        except OSError as e:
            melden("\nVerbindung verloren: {}".format(e))


def main():
    titel = "TWI Pi-Telex, Test 4: Anruf von aussen"
    print(titel + '\n' + '=' * len(titel))
    log = Log('test4')
    print("Logdatei: " + log.pfad + "\n")
    try:
        host = ''
        while not host:
            host = input("IP-Adresse des Raspberry Pi: ").strip()
        port = fragen("Port (\"port\" in der telex.json)", str(PORT),
            lambda e: int(e) if e.isdigit() and 0 < int(e) < 65536 else None)[1]
        while True:
            e = input("\nDurchwahl, Enter = Hauptanschluss, Q = Ende: ").strip().upper()
            if e == 'Q':
                break
            durchwahl = nummer_zu_adresse(e) if e else 0
            if durchwahl is None:
                print("  Bitte eine ein- oder zweistellige Nummer eingeben.")
                continue
            log('INFO', "Anruf bei {}:{}, Durchwahl {}".format(host, port, e or '-'))
            anrufen(log, host, port, durchwahl)
    except (KeyboardInterrupt, EOFError):
        pass
    print("\nLogdatei: " + log.pfad)


if __name__ == '__main__':
    main()
