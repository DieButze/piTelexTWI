"""
TWI Pi-Telex, Test 2: Die TWI-Karte ruft einen Fernschreiber an.

Sucht den Bus nach Karten ab, fragt den Status ab, schaltet einen
Fernschreiber ein, druckt den Testtext und trennt wieder.

Start unter Windows:  py test2_karte_ruft_fernschreiber.py
"""
import time
from twi_gemeinsam import (Dekoder, Sender, TESTTEXT, adresse_zu_nummer, kodieren,
                           nummer_zu_adresse, starten, status_text, taste)

ANLAUFZEIT = 20     # so lange darf der Fernschreiber zum Einschalten brauchen
RUHEZEIT = 10       # so lange nach dem letzten Zeichen wird getrennt


def abfragen(karte, adresse):
    """(Karte hat geantwortet, Statusbyte oder None)"""
    karte.senden('S{}'.format(adresse))
    ende = time.monotonic() + 1
    while time.monotonic() < ende:
        m = karte.warten('s', 0.3)
        if m:
            a, wert = m[1:].split(',')
            if int(a) == adresse:
                return True, None if wert == '-' else int(wert, 16)
    return False, None


def bus_absuchen(karte, log):
    print("\nSuche alle Nummern ab ...")
    gefunden = 0
    for adresse in range(1, 111):
        if karte.fehler:
            return
        if adresse == karte.adresse:
            continue
        ok, status = abfragen(karte, adresse)
        if not ok:
            print("  Abbruch: Die TWI-Karte antwortet nicht.")
            return
        if status is not None:
            gefunden += 1
            text = "Nummer {:>2}: {} (Status {:02X})".format(
                adresse_zu_nummer(adresse), status_text(status), status)
            log('INFO', text)
            print("  " + text)
    print("  {} Karte(n) gefunden.".format(gefunden) if gefunden else
          "  Keine andere Karte gefunden. SDA, SCL und Pull-ups pruefen.")


def anrufen(karte, log, nummer, adresse):
    ok, status = abfragen(karte, adresse)
    print("\nNebenstelle {}: {}".format(nummer, status_text(status) if ok else
          "TWI-Karte antwortet nicht"))
    if status is None or not status & 0x80:
        return
    if status & 0x20:
        print("Das ist eine Leitungskarte, kein Fernschreiber. Kein Anruf.")
        return
    karte.senden('K{}'.format(adresse))
    m = karte.warten('k', 2)
    if not m or not m.endswith(',0'):
        print("Anruf nicht moeglich, siehe Logdatei.")
        return
    print("Angerufen, warte auf den Fernschreiber (Taste X = trennen) ...")

    beginn = letztes = time.monotonic()
    sender, dekoder = Sender(karte), Dekoder()
    verbunden = getrennt = False
    while karte.fehler is None:
        m = karte.meldung()
        if m:
            sender.meldung(m)
            if m[0] == 'o':
                dauer = time.monotonic() - beginn
                log('INFO', "Anlaufzeit {:.1f} s".format(dauer))
                print("Fernschreiber laeuft nach {:.1f} s. Der Testtext wird gedruckt.\n"
                      "Danach bitte tippen; {} s nach dem letzten Zeichen wird getrennt.\n"
                      .format(dauer, RUHEZEIT))
                verbunden = True
                sender.codes = kodieren(TESTTEXT)
            elif m[0] == 't':
                letztes = time.monotonic()
                z = dekoder.zeichen(int(m[1:], 16))
                log('TEXT', repr(z))
                print(z, end='', flush=True)
            elif m[0] == 'x':
                print("\nGetrennt {}.".format({'0': "von hier", '1': "vom Fernschreiber",
                      '2': "- die Nebenstelle antwortet nicht mehr"}.get(m[1:], '')))
                return
            elif m[0] == 'r':
                print("\nDie Karte wurde neu gestartet!")
                return
        jetzt = time.monotonic()
        if verbunden and not getrennt:
            sender.weiter()
            if not sender.fertig:
                letztes = jetzt
        grund = None
        if taste() == 'X':
            grund = "Taste X"
        elif not verbunden and jetzt - beginn > ANLAUFZEIT:
            grund = "Fernschreiber ist nicht angelaufen"
        elif verbunden and jetzt - letztes > RUHEZEIT:
            grund = "Test beendet"
        if grund and not getrennt:
            getrennt = True
            log('INFO', "Trennen: " + grund)
            print("\n{}, trenne ...".format(grund))
            karte.senden('X')


def ablauf(karte, log, bit_us):
    while karte.fehler is None:
        e = input("\nNummer der Nebenstelle zum Anrufen, S = Bus absuchen, Q = Ende: ").strip().upper()
        # Meldungen von vorher sind erledigt
        while karte.meldungen.qsize():
            karte.meldungen.get()
        if e == 'Q':
            return
        if e == 'S':
            bus_absuchen(karte, log)
            continue
        adresse = nummer_zu_adresse(e)
        if adresse is None or adresse == karte.adresse:
            print("Bitte eine ein- oder zweistellige Nummer eingeben, nicht die der TWI-Karte.")
            continue
        anrufen(karte, log, e, adresse)


if __name__ == '__main__':
    starten('test2', "TWI Pi-Telex, Test 2: TWI-Karte ruft Fernschreiber", ablauf, False)
