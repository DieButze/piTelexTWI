"""
TWI Pi-Telex, Test 1: Ein Fernschreiber ruft die TWI-Karte an.

Zeigt Belegung und Wahlziffern, nimmt die Verbindung an, druckt den Testtext
und zeigt, was am Fernschreiber getippt wird.

Start unter Windows:  py test1_fernschreiber_ruft_karte.py
"""
import time
from twi_gemeinsam import (Dekoder, Sender, TESTTEXT, adresse_zu_nummer,
                           kodieren, starten, taste)
import twi_gemeinsam

WAHLPAUSE = 4       # so viele Sekunden nach der letzten Ziffer wird angenommen


def ablauf(karte, log, bit_us):
    print("Jetzt am Fernschreiber die Nummer der TWI-Karte waehlen, danach beliebige\n"
          "weitere Ziffern. {} Sekunden nach der letzten Ziffer wird angenommen.\n\n"
          "Tasten:  A = sofort annehmen   T = Testtext nochmal   X = trennen   Q = Ende\n"
          .format(WAHLPAUSE))
    zustand = 'frei'                # frei, wahl, verbunden
    ziffern, letzte = '', 0
    sender, dekoder = Sender(karte), Dekoder()

    while karte.fehler is None:
        m = karte.meldung()
        if m:
            sender.meldung(m)
            if m[0] == 'i':
                print("Belegt von Nebenstelle " + adresse_zu_nummer(int(m[1:])))
            elif m[0] == 'a':
                zustand, ziffern = 'wahl', ''
                print("Wahl freigegeben, Ziffern: ", end='', flush=True)
            elif m[0] == 'w':
                ziffern += m[1:]
                letzte = time.monotonic()
                print(m[1:], end='', flush=True)
            elif m[0] == 'o':
                zustand = 'verbunden'
                sender, dekoder = Sender(karte), Dekoder()
                sender.codes = kodieren(TESTTEXT)
                print("Verbunden. Der Testtext wird gedruckt, danach bitte tippen:\n")
            elif m[0] == 't':
                z = dekoder.zeichen(int(m[1:], 16))
                log('TEXT', repr(z))
                print(z, end='', flush=True)
            elif m[0] == 'x':
                print("\nGetrennt ({}). Bereit fuer den naechsten Anruf.\n".format(
                    twi_gemeinsam.erklaeren(m).split(': ')[1]))
                zustand, ziffern = 'frei', ''
                sender = Sender(karte)
            elif m[0] == 'r' and zustand != 'frei':
                print("\nDie Karte wurde neu gestartet!")
                zustand, ziffern = 'frei', ''

        t = taste()
        if t == 'Q':
            return
        if t == 'X' and zustand != 'frei':
            karte.senden('X')
        if t == 'T' and zustand == 'verbunden' and sender.fertig:
            sender.codes = kodieren(TESTTEXT)
        if zustand == 'wahl' and (t == 'A' or ziffern and time.monotonic() - letzte > WAHLPAUSE):
            print("\nGewaehlt: {}. Verbindung wird angenommen ...".format(ziffern or 'nichts'))
            log('INFO', "Annahme, gewaehlt: " + ziffern)
            karte.senden('A')
            zustand = 'annahme'
        if zustand == 'verbunden':
            sender.weiter()


if __name__ == '__main__':
    starten('test1', "TWI Pi-Telex, Test 1: Fernschreiber ruft TWI-Karte", ablauf, True)
