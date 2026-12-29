# TWI Pi-Telex

Mit "TWI Pi-Telex" übernimmt piTelex in einer i-Telex-Anlage die Aufgabe der Ethernetkarte.

- **TWI-Karte**: die Hardware am i-Telex-Bus. Verwendet wird der serielle Teil der Karte "TW39 + Seriell" (TW39 "Plus") mit neuer Firmware oder ersatzweise ein [Arduino Nano v3](TWI-Karte_Nano.md).
- **TWI-Device**: das Modul `txDevTWI.py` in piTelex.

Zum Einstieg: [Schritt für Schritt in Betrieb nehmen](TWI_Inbetriebnahme.md)

**Stand: Testversion.** Die TWI-Karte wurde am 28.12.2026 mit Firmware 1 an einer echten Anlage mit den Testscripts aus `TWI-Karte/windows-test` und einem Logikanalysator geprüft (RS232, 50 Baud): Rufe in beide Richtungen und Statusabfragen, während zwei andere Karten verbunden waren. Noch nicht an echter Hardware geprüft: eine eigene Verbindung gleichzeitig mit einer fremden, andere Geschwindigkeiten, die direkte Verbindung zum GPIO und der Betrieb mit eigener i-Telex-Nummer anstelle der Ethernetkarte.

**Aktuell ist Firmware 3.** Neu gegenüber Firmware 2 sind die Anzeige der LEDs und die Funktionen des Tasters ([Kurzanleitung](TWI-Karte_Bedienung.md)). Wer noch Firmware 1 auf der Karte hat, sollte neu flashen: Startete eine Nebenstellenkarte während einer Verbindung neu, z. B. nach einem Spannungseinbruch, blieb sie danach dauerhaft besetzt ([Erklärung](iTelex_TWI_Bus.md#freie-karte-wird-durch-steuerkommandos-blockiert)). Mit Firmware 3 liefen am 29.12.2026 alle drei Testscripts an einer echten Anlage durch. Geprüft wurden auch LEDs, Taster, eine schon vergebene Nummer und eine Nebenstellenkarte, die während der Verbindung kurz gezogen wurde: Sie war danach wieder frei. Am selben Tag wurde auch piTelex mit dem TWI-Device auf einem Raspberry Pi an dieser Anlage in Betrieb genommen und erfolgreich getestet (USB-RS232-Adapter, 50 Baud, [Anleitung](TWI_Inbetriebnahme.md)). Die Version steht in der Logdatei der Testscripts (`v3`) und im Protokoll von piTelex.

## 1. Firmware einspielen

Dieser Abschnitt und Abschnitt 2 gelten für die i-Telex-Karte. Für den Arduino Nano steht beides mit Schaltplan in [TWI-Karte_Nano.md](TWI-Karte_Nano.md).

Die fertige Datei ist `TWI-Karte/firmware/hex/TWI-Karte_m328p_v2.hex`. Sie ist für den **ATmega328P** auf Platinen **ab Version 2.00** (serieller Teil unten). `v2` steht für die Platine, nicht für die Firmware.

Programmiert wird über den 10-poligen ISP-Stecker des seriellen Teils (SV12 bei Platine 2.x), nicht über den des TW39-Teils.

1. Alte Firmware sichern:
   `avrdude -c usbasp -p m328p -U flash:r:alt_flash.hex:i -U eeprom:r:alt_eeprom.hex:i`
2. Neue Firmware schreiben:
   `avrdude -c usbasp -p m328p -U flash:w:TWI-Karte_m328p_v2.hex:i`

Die Fuses bleiben unverändert (Quarz 6,144 MHz). Mit der gesicherten Datei lässt sich die alte Funktion jederzeit wiederherstellen.

## 2. Verbindung zum Raspberry Pi

Es gibt zwei Wege. Die Übertragung läuft immer mit 38400 Baud, 8N1.

### A: RS232, Karte unverändert

Ein USB-RS232-Adapter am Raspberry Pi wird mit einem Nullmodem-Kabel mit dem Sub-D-Stecker der Karte verbunden. `"portname": "/dev/ttyUSB0"`

### B: Direkt an die serielle Schnittstelle des Raspberry Pi (GPIO)

1. MAX232 aus der Fassung nehmen. **Niemals** gleichzeitig MAX232 und Brücken einsetzen.
2. In der leeren Fassung **Pin 11 mit 14** und **Pin 12 mit 13** verbinden.
3. Ist der USB-Baustein FT232R (IC51) bestückt, geht dieser Weg nicht: Sein Ausgang würde gegen den Raspberry Pi arbeiten.

Am Sub-D-Stecker liegen jetzt 5-V-Logikpegel statt RS232 an. Der Raspberry Pi verträgt nur 3,3 V, daher ist an seinem Eingang ein Spannungsteiler **zwingend** nötig:

|Karte (Sub-D)|Raspberry Pi|
|---|---|
|3 (Ausgang der Karte)|über 1,8 kΩ an Pin 10 (GPIO15, RXD); von Pin 10 zusätzlich 3,3 kΩ nach GND|
|2 (Eingang der Karte)|Pin 8 (GPIO14, TXD)|
|5 (GND)|Pin 6 (GND)|

Vor dem Anschließen messen: Am Teiler dürfen höchstens 3,3 V anliegen. In der Gegenrichtung reichen die 3,3 V des Raspberry Pi knapp aus (der ATmega braucht mindestens 3,0 V). Bei Störungen hilft ein Pegelwandler, z. B. 74AHCT125.

Einrichten auf dem Zero 2 W: Mit `raspi-config` die serielle Schnittstelle einschalten, die Login-Shell darauf ausschalten, und in der `config.txt` `dtoverlay=disable-bt` eintragen. `"portname": "/dev/serial0"`

### Karte ohne piTelex prüfen

Für Windows liegen in `TWI-Karte/windows-test` drei Scripts, die ohne piTelex laufen. Sie brauchen Python und pyserial (`py -m pip install pyserial`), fragen Nummer und Anschluss ab und schreiben eine Logdatei in den Unterordner `log`.

|Script|Zweck|
|---|---|
|`test1_fernschreiber_ruft_karte.py`|Fernschreiber ruft die Karte, der Testtext wird gedruckt|
|`test2_karte_ruft_fernschreiber.py`|Bus absuchen, Fernschreiber anrufen, Testtext drucken|
|`test3_ruhezustand.py`|Karte konfigurieren und frei halten, als wäre piTelex angeschlossen: alle LEDs aus, Status `A0`. Ein kurzer Druck auf den Taster sperrt die Karte und gibt sie wieder frei. Anrufer werden angezeigt und nach 10 s ohne Ziffer getrennt.|

Ein viertes Script, `test4_anruf_von_aussen.py`, prüft piTelex selbst: Es ruft über das Netzwerk an wie eine i-Telex-Gegenstelle ([Anleitung](TWI_Inbetriebnahme.md#8-testen)).

Test 3 muss laufen, solange die Karte im Ruhezustand bleiben soll. Ohne Lebenszeichen vom Rechner sperrt sie sich nach 5 Sekunden, genauso wie bei einem Ausfall von piTelex.

## 3. Konfiguration

Alle Einstellungen stehen in der `telex.json`, Beispiel: `doc/examples/telex_Example_TWI.json`. Die Karte selbst speichert nichts, sie bekommt ihre Einstellungen bei jedem Start von piTelex. Nummern mit führender Null müssen in Anführungszeichen stehen ("05").

|Parameter|Standard|Bedeutung|
|---|---|---|
|`portname`|`/dev/serial0`|serielle Schnittstelle zur TWI-Karte|
|`number`|`"0"`|eigene, einstellige Durchwahl; bestimmt die Busadresse|
|`main_extensions`|`[]`|Hauptanschluss oder mehrere Hauptanschlüsse|
|`main_selection`|`"rotate"`|`rotate`: reihum, `first`: immer der erste freie. Besetzte Anschlüsse werden übersprungen.|
|`direct_dial`|`true`|Durchwahl von außen zulassen|
|`direct_dial_allowed`|`[]`|erlaubte Durchwahlen, auch Bereiche (`"20-29"`); leer: alle|
|`direct_dial_map`|`{}`|Umsetzung, z. B. `{"1": "25"}`|
|`direct_dial_fallback`|`false`|bei besetzter oder fehlender Durchwahl den Hauptanschluss rufen|
|`baudrate`, `coding`|`50`, `0`|Geschwindigkeit und Codetabelle (0=ITA2, 1=USTTY, 2=MKT2, 3=Zuse)|
|`extensions`|`{}`|Abweichungen für einzelne Nebenstellen oder Bereiche|
|`new_handshake`|`false`|"Neues internes Busprotokoll"; alle Karten brauchen dafür mindestens Firmware 450, serielle Karten 549|
|`print_delay`|`1.5`|Sekunden vom Einschalten bis zum ersten Zeichen (abgehende Rufe)|
|`send_time`|`false`|Uhrzeit zu Beginn jeder Minute an die anderen Karten senden, außer während einer eigenen Verbindung. `true`: erst, wenn ein Zeitserver die Uhr des Raspberry Pi gestellt hat; `"always"`: ohne diese Prüfung, z. B. bei einer Uhr mit Batterie ohne Netzwerk|
|`button_short`, `button_long`|`"lock"`, `"testpage"`|Funktion des Tasters bei kurzem und langem Druck ([Werte](TWI-Karte_Bedienung.md#taster))|

Außerhalb des Abschnitts `devices` gibt es neu `printer_start_timeout` (Standard 5): So viele Sekunden darf ein Fernschreiber zum Anlaufen brauchen. Für die TWI-Karte sind **mindestens 10** nötig, denn eine Nebenstellenkarte meldet sich mit ihren Voreinstellungen erst nach bis zu 7,5 Sekunden, ein Hellschreiber noch später. Im Beispiel stehen 15.

### Firmwarevarianten der Schnittstellenkarten

Alle Varianten verwenden dasselbe Busprotokoll. Unterschiede gibt es nur bei Geschwindigkeit und Code:

|Variante|Eintrag unter `extensions`|
|---|---|
|ohne Zusatz, EN, PL10, DOPAUS, CodeSw, Full, 110-7|keiner nötig|
|US45|`{"baudrate": 45.45, "coding": 1}`|
|75Bd|`{"baudrate": 75}`|
|100Bd|`{"baudrate": 100}`|
|KOI7N2, KOI8R|`{"coding": 2}`|

### Mehrere TWI-Karten

piTelex kennt pro Programm nur eine Verbindung. Für mehrere gleichzeitige Leitungen läuft daher je TWI-Karte ein eigenes piTelex mit eigener Konfigurationsdatei:

    python3 telex.py -c telex-0.json
    python3 telex.py -c telex-9.json

Unterschiedlich sein müssen `portname`, `number`, der i-Telex-`port`, die i-Telex-Nummer und `errorlog_path`. Der Zero 2 W hat nur eine gut nutzbare serielle Schnittstelle am GPIO, weitere Karten werden über USB angeschlossen. Auch ein Mischbetrieb mit Ethernetkarten ist möglich. Ist eine Nummer auf dem Bus schon vergeben, bleibt die TWI-Karte inaktiv und piTelex meldet das im Fehlerprotokoll.

## 4. LEDs und Taster

LEDs und Taster sind in der Kurzanleitung [TWI-Karte_Bedienung.md](TWI-Karte_Bedienung.md) beschrieben.

Test 2 der Windows-Scripts sperrt die Karte für Anrufe. Zwischen den eigenen Rufen leuchtet dort also Blau.

Fällt piTelex aus, trennt die Karte nach 5 Sekunden und meldet sich am Bus als besetzt.

## 5. Protokoll zwischen TWI-Karte und TWI-Device

Zeilen aus ASCII-Zeichen: `<Nutzdaten>*<XOR-Prüfsumme, 2 Hexziffern>\n`. Adressen sind Busadressen (1 bis 110).

|piTelex → Karte|Bedeutung|
|---|---|
|`C<Adresse>,<Wartezeit ms>,<Handshake 0/1>`|Konfiguration|
|`E0` / `E1`|Leitung sperren / freigeben|
|`B<µs>`|Bitlänge|
|`K<Adresse>`|Nebenstelle anrufen|
|`S<Adresse>`|Status einer Nebenstelle abfragen|
|`A`|Verbindung nach außen steht|
|`T<Hex>`|5-Bit-Codes senden, je zwei Hexziffern|
|`X`|trennen|
|`U<J>,<M>,<T>,<h>,<m>,<Wochentag>`|Uhrzeit auf dem Bus verteilen|
|`H`, `V`|Lebenszeichen, Versionsabfrage|

|Karte → piTelex|Bedeutung|
|---|---|
|`r`|bitte konfigurieren|
|`c<Adresse>,<0 ok / 1 vergeben>`|Ergebnis der Konfiguration|
|`i<Adresse>`, `a`, `w<Ziffer>`|Nebenstelle belegt uns, beginnt zu wählen, wählt|
|`k<Adresse>,<0 ok / 1 besetzt / 2 keine Antwort / 3 nicht möglich>`|Ergebnis von `K`|
|`s<Adresse>,<Hex oder ->`|Ergebnis von `S`|
|`o`|Verbunden, Fernschreiber läuft|
|`t<Hex>`|Zeichen vom Fernschreiber|
|`b<n>`|Codes im Sendepuffer|
|`x<0 selbst / 1 Gegenseite / 2 Zeitüberschreitung>`|getrennt|
|`p<0 kurz / 1 lang>`|Taster|
|`v<n>`, `?`|Version, fehlerhafter Befehl|

## 6. Entwicklung

Firmware übersetzen: `make` in `TWI-Karte/firmware` (benötigt avr-gcc). Tests: `python3 -m unittest -v` in `TWI-Karte/test` (benötigt einen C-Compiler; `CC` wählt ihn aus).

Der Bus der i-Telex-Anlage ist in [iTelex_TWI_Bus.md](iTelex_TWI_Bus.md) vollständig spezifiziert, mit Eigenheiten der vorhandenen Karten und Hinweisen zur Fehlersuche.

Grundlagen: [i-Telex auf SourceForge](https://sourceforge.net/p/itelex/), dort besonders `TWICommSpecification.doc`.
