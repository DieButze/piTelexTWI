"""
TWI Pi-Telex, Test 3: Die TWI-Karte im Ruhezustand.

Konfiguriert die Karte und haelt sie frei, als waere piTelex angeschlossen und
bereit: alle LEDs aus, Status A0 auf dem Bus. Das Script muss dafuer weiter
laufen, denn ohne Lebenszeichen sperrt sich die Karte nach 5 Sekunden.

Wird die Karte angerufen, zeigt das Script die gewaehlten Ziffern und trennt
wieder, wie piTelex bei einem nicht erreichbaren Teilnehmer.

Der Taster der Karte wirkt wie mit piTelex: Ein kurzer Druck sperrt die Karte
(blaue LED) und gibt sie wieder frei. Ein langer Druck wird nur angezeigt.

Start unter Windows:  py test3_ruhezustand.py
"""
import time
from twi_gemeinsam import adresse_zu_nummer, erklaeren, starten, taste

WAHLPAUSE = 10      # so viele Sekunden ohne neue Ziffer, dann wird getrennt


def ablauf(karte, log, bit_us):
    def melden(text):
        log('INFO', text)
        print('{}  {}'.format(time.strftime('%H:%M:%S'), text))

    print("Die Karte wird jetzt im Ruhezustand gehalten, bis Q gedrueckt wird:\n"
          "  - alle LEDs sind aus\n"
          "  - andere Karten sehen sie als freie Leitungskarte (Status A0)\n"
          "Kurzer Druck auf den Taster der Karte: sperren und freigeben.\n\n"
          "Tasten:  X = Anrufer trennen   Q = Ende\n")
    melden("Ruhezustand")
    ziffern = ''
    frist = None        # Zeitpunkt zum Trennen, None: kein Anrufer

    while karte.fehler is None:
        m = karte.meldung()
        if m:
            if m[0] == 'i':
                melden("Belegt von Nebenstelle " + adresse_zu_nummer(int(m[1:])))
            elif m[0] == 'a':
                ziffern, frist = '', time.monotonic() + WAHLPAUSE
                melden("Wahl freigegeben")
            elif m[0] == 'w':
                ziffern += m[1:]
                frist = time.monotonic() + WAHLPAUSE
                melden("Gewaehlt: " + ziffern)
            elif m[0] == 'x':
                frist = None
                melden(erklaeren(m) + ". Wieder im Ruhezustand")
            elif m[0] == 'r':
                frist = None
                melden("Die Karte wurde neu gestartet und wird neu konfiguriert")
            elif m[0] == 'c':
                melden(("Wieder im Ruhezustand" if karte.freigeben else
                        "Weiterhin gesperrt") if m.endswith(',0') else
                       "Die Nummer benutzt jetzt eine andere Karte, die TWI-Karte ist gesperrt")
            elif m[0] == 'p':
                melden(erklaeren(m))
                if m != 'p1' and frist is None:
                    karte.freigeben = not karte.freigeben
                    karte.senden('E1' if karte.freigeben else 'E0')
                    melden("Freigegeben, wieder im Ruhezustand" if karte.freigeben else
                           "Gesperrt: blaue LED an, fuer andere besetzt")

        t = taste()
        if t == 'Q':
            print("\nDie Karte wird gesperrt und ist fuer andere besetzt: blaue LED an,\nnach 5 Sekunden die rote.")
            return
        if frist and (t == 'X' or time.monotonic() > frist):
            frist = None
            karte.senden('X')


if __name__ == '__main__':
    starten('test3', "TWI Pi-Telex, Test 3: Ruhezustand", ablauf, True, mit_baud=False)
