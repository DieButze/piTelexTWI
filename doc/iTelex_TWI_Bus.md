# Der TWI-Bus der i-Telex-Anlage

Über diesen Bus sprechen die Karten einer i-Telex-Anlage miteinander. Das Dokument richtet sich an alle, die eigene Busteilnehmer entwickeln oder eine Anlage untersuchen wollen. Die TWI-Karte von piTelex selbst ist in [txDevTWI.md](txDevTWI.md) beschrieben.

Die offizielle Spezifikation ist knapp. Ergänzt sind hier das Verhalten der Originalfirmware und Messungen an echten Anlagen. Die Herkunft der Angaben steht jeweils dabei:

|Herkunft|Grundlage|
|---|---|
|Spezifikation|`TWICommSpecification.doc`, Stand 07.11.2016|
|Quelltext|Originalfirmware der Karten, SVN-Stand 582|
|Schaltplan|Busplatine, Stromversorgung, Karte "TW39 + Seriell", Ethernetkarte|
|gemessen|Logikanalysator am 28.12.2026: ED1000-Karte (Nummer 44), Ethernetkarte (Nummer 0), TWI-Karte (Nummer 9)|
|2015|Busmitschnitte aus dem i-Telex-Projekt vom 05.12.2015|
|simuliert|Originalfirmware der Karte "TW39 + Seriell", auf dem PC an einem nachgebildeten Bus ausgeführt|
|abgeleitet|Schluss aus dem Quelltext, nicht ausprobiert|

Begriffe: Eine **Nebenstelle** ist eine Karte mit Fernschreiber (TW39, ED1000, V.21, seriell …), eine **Leitungskarte** stellt Verbindungen nach außen her (Ethernet, Analogmodem). Bytes stehen hexadezimal ohne Vorsatz, z. B. `A5`.

**Inhalt**

1. [Überblick](#1-überblick)
2. [Hardware](#2-hardware)
3. [Pakete](#3-pakete)
4. [Nummern und Adressen](#4-nummern-und-adressen)
5. [Statusbyte](#5-statusbyte)
6. [Kommandos](#6-kommandos)
7. [Abläufe](#7-abläufe)
8. [Zeichenübertragung](#8-zeichenübertragung)
9. [Uhrzeit](#9-uhrzeit)
10. [Zeiten und Grenzwerte](#10-zeiten-und-grenzwerte)
11. [Eigenheiten der Originalfirmware](#11-eigenheiten-der-originalfirmware)
12. [Regeln für eigene Busteilnehmer](#12-regeln-für-eigene-busteilnehmer)
13. [Buslast und Parallelbetrieb](#13-buslast-und-parallelbetrieb)
14. [Aufzeichnen und Fehlersuche](#14-aufzeichnen-und-fehlersuche)
15. [Abgleich mit Spezifikation und Aufnahmen](#15-abgleich-mit-spezifikation-und-aufnahmen)
16. [Quellen](#16-quellen)

## 1. Überblick

- **Bus:** I²C (bei Atmel "TWI") mit 5 V und rund 30 kHz. Jede Karte darf jederzeit senden (Multi-Master), eine Zentrale gibt es nicht.
- **Adresse:** Jede Karte hört auf ihre Nebenstellennummer.
- **Schreiben:** Ein Paket enthält genau ein Kommandobyte. Nur die Uhrzeit wird mit einem längeren Paket verteilt.
- **Lesen:** Jede Karte liefert jederzeit ihr Statusbyte. Antwortet niemand, ist die Nummer nicht vorhanden.
- **Zeichen:** Auf dem Bus laufen keine Zeichen, sondern Pegelwechsel. Jeder Wechsel zwischen Mark und Space wird sofort als eigenes Paket übertragen. Geschwindigkeit und Code spielen für den Bus deshalb keine Rolle, nur die beiden Partner müssen zusammenpassen.
- **Verbindung:** Sie besteht immer zwischen genau zwei Karten. Ist sie aufgebaut, sind beide Seiten gleichberechtigt.

Ein vollständiger Ruf von Nebenstelle 44 über die Ethernetkarte 0:

|Richtung|Byte|Bedeutung|
|---|---|---|
|44 liest 0|`A0`|Leitungskarte ist frei|
|44 → 0|`2C`|Connect: "hier ist 44"|
|44 → 0|`A3`|Einschalten|
|0 → 44|`A6`|Wahl frei|
|44 → 0|`B1` `B1` `B1` `B6` `B8`|gewählte Ziffern|
|0 → 44|`A5`|Verbindung steht|
|beide|`93`/`96`, `9C`/`9A`|Pegelwechsel, also der Text|
|beide|`A9`|Lebenszeichen, wenn sonst nichts zu senden ist|
|44 → 0|`AA`|Schluss|
|0 → 44|`AC`|Schlussquittung|

## 2. Hardware

### Anschlüsse

|Signal|Steckplatz (DIN 41612)|Versorgungsstecker SV9 der Busplatine|Steckverbinder auf den Karten|
|---|---|---|---|
|SCL|A2, C2|9|1|
|SDA|A6, C6|10|5|
|GND|A4, C4|7, 8|2, 3, 4, 6, 8, 10|
|+5 V|A8, C8|5, 6|7|
|+12 V|A10, C10|3, 4|9|
|+12 V für Relais|A12, C12|1, 2|–|
|je Steckplatz eigene Leitungen zum Gerät|A14–A24, C14–C24|–|–|
|VF0, VF30, VF60, VFWS (Fernschreibspannungen)|A26, A28, A30, A32 und C26, C28, C30, C32|–|–|

Der Steckverbinder auf den Karten heißt SV2 (TW39 + Seriell) oder SV6 (Ethernetkarte), die Belegung ist gleich. Alle Angaben stammen aus den Schaltplänen.

Vorsicht beim Messen: Auf dem Steckverbinder der Karten liegen an Pin 9 +12 V und an Pin 11 +15 V. Die Fernschreibspannungen sind von GND getrennt, auch VF0 ist nicht GND.

### Elektrische Eigenschaften

- **Pull-ups:** Die Widerstände nach +5 V (R3 und R4, je 2,2 kΩ) sitzen nur auf der Stromversorgungskarte (Schaltplan vom 19.08.2008). Eine einzelne Karte auf dem Labortisch braucht eigene, z. B. zweimal 4,7 kΩ.
- **Busanzeige:** Die gelbe LED (D13) auf der Stromversorgungskarte leuchtet, wenn SCL auf low liegt. Sie flackert bei Verkehr. Leuchtet sie dauernd, blockiert eine Karte den Takt.
- **5-V-Pegel:** Bausteine mit 3,3 V brauchen einen Pegelwandler.
- **Raspberry Pi:** Er kann nicht direkt am Bus teilnehmen. Sein I²C-Controller ist nur als einziger Master am Bus vorgesehen, und eine Karte muss hier zugleich Master und Slave sein.

## 3. Pakete

Ein **Paket** ist hier eine einzelne Übertragung auf dem Bus, von START bis STOP. Mit einem Telegramm, also dem Schriftstück aus einer Verbindung zweier Fernschreiber, hat das nichts zu tun: Dafür laufen Hunderte Pakete über den Bus.

### Aufbau

    Schreiben       S  Adresse+W  A   Kommando  N   P
    Status lesen    S  Adresse+R  A   Status    N   P
    Connect         S  Adresse+R  A   Status    N   Sr  Adresse+W  A   eigene Nummer  N   P
    Rundsendung     S  00         A   Byte 1    A   Byte 2  A  ...  Byte 9  A   P

    S = START   Sr = wiederholter START   P = STOP   A = ACK   N = NACK

- **NACK beim Datenbyte ist normal.** Der Empfänger nimmt genau ein Byte an und antwortet darauf mit NACK. Das Kommando ist trotzdem angekommen. Entscheidend ist nur das ACK auf die Adresse. In den Aufnahmen kam auf 5198 Kommandobytes ein einziges ACK vor, ohne Folgen.
- **Kein ACK auf die Adresse** heißt: Nummer nicht vorhanden, oder die Karte startet gerade neu oder steht im [Fehlerstopp](#fehlerstopp).
- **Connect** besteht aus Statusabfrage und Kommando, verbunden durch einen wiederholten START. Dazwischen kann keine andere Karte die Leitung belegen. Ist der Partner nicht frei, folgt auf den Status sofort STOP.
- **Rundsendungen** gehen an Adresse 0. Hier bestätigen die Empfänger jedes Byte mit ACK.

### Zeitverhalten (gemessen)

|Größe|Wert|
|---|---|
|Takt|29,4 bis 29,9 kHz, high und low je 16 bis 17 µs|
|START bis SCL low|16 bis 17 µs|
|SCL high bis STOP|17 bis 18 µs|
|Kommando|0,66 bis 0,68 ms, mit Taktdehnung bis 1,08 ms|
|Statusabfrage|0,66 bis 0,67 ms|
|Abfrage ohne Antwort|0,36 bis 0,37 ms|
|Connect mit Statusabfrage|1,33 ms|
|Uhrzeit-Rundsendung|3,1 ms|
|kleinste Pause zwischen zwei Paketen|1,2 µs|

Die Firmware stellt den Takt auf 30 kHz ein (`BusFrequenz` in `TxP2-Defs.h`). Laut Kommentar im Quelltext sollten auch 100 kHz möglich sein, geprüft ist das nicht.

### Mehrere Sender gleichzeitig

Beginnen zwei Karten im selben Augenblick, entscheidet die Arbitrierung von I²C: Es gewinnt, wer als Erster eine 0 sendet, während der andere eine 1 sendet. Praktisch heißt das:

- Die kleinere **Zieladresse** gewinnt, Rundsendungen gewinnen immer. Bei gleicher Adresse geht Schreiben vor Lesen.
- Der Verlierer wiederholt sein Paket sofort nach dem STOP. Ein Connect beginnt dabei wieder mit der Statusabfrage.
- Der Verlierer kann selbst der Angesprochene sein. Er muss dann mitten im Paket auf Empfang wechseln.

Das passiert ständig und ist kein Fehler. Einen ungeklärten Sonderfall gibt es: Fragen zwei Karten exakt gleichzeitig denselben Status ab und nur eine schließt ein Connect an, ist das Ergebnis laut Datenblatt des ATmega undefiniert. In der Simulation kam das bei über 90 000 Paketen nicht vor.

### Taktdehnung

Eine Karte hält SCL auf low, bis ihre Interruptroutine das Byte bearbeitet hat. Meist sind das nur rund 15 µs, gemessen wurden aber bis zu 0,44 ms nach dem Adressbyte. Ein eigener Master muss Taktdehnung daher unterstützen.

## 4. Nummern und Adressen

|Nummer|Busadresse|erstes Byte beim Schreiben / Lesen|
|---|---|---|
|01 bis 99|1 bis 99|`02`/`03` bis `C6`/`C7`|
|00|100|`C8`/`C9`|
|1 bis 9|101 bis 109|`CA`/`CB` bis `DA`/`DB`|
|0|110|`DC`/`DD`|
|Rundsendung|0|`00`|

- Beim Connect sendet die Karte ihre eigene Busadresse **unverschoben**: Nummer 44 sendet `2C`, Nummer 0 sendet `6E`.
- Der Quelltext und die Mitschnitte von 2015 verwenden 8-Bit-Adressen, also Busadresse mal 2: `3E` ist Nummer 31.
- Das erste Byte `EE` (Adresse 119) ist für das Laden von Firmware reserviert (Quelltext).
- Nach der ersten gewählten Ziffer fragt eine Nebenstelle die einstellige Nummer ab, erst nach der zweiten Ziffer die zweistellige. Gibt es eine Karte mit Nummer 3, sind 30 bis 39 intern daher nicht wählbar.
- Beim Einschalten liest jede Karte ihre eigene Adresse. Antwortet jemand, ist die Nummer schon vergeben, und die Karte bleibt inaktiv.

## 5. Statusbyte

|Bit|Maske|Karte ist frei|Karte ist nicht frei|
|---|---|---|---|
|7|`80`|1|0|
|6|`40`|Kommando empfangen, noch nicht verarbeitet|ebenso|
|5|`20`|Leitungskarte|Verbindung steht|
|4|`10`|Sondergerät, soll keine Rufe bekommen|wurde angerufen|
|3|`08`|–|Gerät soll laufen (Einschaltbefehl)|
|2|`04`|–|Pegel **zum** Gerät: Mark|
|1|`02`|–|Gerät meldet "läuft"|
|0|`01`|–|Pegel **vom** Gerät: Mark|

Werte, die auf dem Bus vorkommen:

|Status|Bedeutung|Herkunft|
|---|---|---|
|`80`|Nebenstelle, frei|gemessen|
|`90`|Sondergerät, frei (Messgerät oder Nebenstelle mit der Einstellung "Weiterleitungen abweisen")|simuliert|
|`A0`|Leitungskarte, frei|gemessen|
|`00`|Nebenstelle wählt oder ist deaktiviert (gesperrt, Lokalbetrieb, Konfiguration)|simuliert|
|`18`|Nebenstelle wird angerufen, Fernschreiber läuft an|simuliert|
|`27`|Nebenstelle verbunden, hat selbst gerufen|gemessen|
|`3F`|verbunden, wurde angerufen|2015|
|`2F`|Leitungskarte verbunden, wurde von einer Nebenstelle belegt|gemessen|
|`03`|Leitungskarte nimmt die Wahl entgegen|Quelltext|
|`10`, `1C`|Leitungskarte ruft eine Nebenstelle, wartet auf `A5`|Quelltext|
|`14`|Nebenstelle hängt, siehe [Gleichzeitiges Trennen](#gleichzeitiges-trennen)|simuliert|

Während einer Verbindung wechseln die Bits 2 und 0 mit jedem Pegel. Aus `27` wird also `23`, solange Space zum Drucker läuft, und `26`, solange Space von der Tastatur kommt. Beides wurde so gemessen.

Eine rufende Nebenstelle zeigt `27` statt `2F`, weil sie bei einem abgehenden Ruf nie `A3` bekommt und Bit 3 deshalb nicht setzt. Das ist kein Fehler.

Auswertung in eigenen Programmen:

- keine Antwort: Nummer nicht vorhanden
- Bit 7 gelöscht: besetzt oder deaktiviert, von außen nicht zu unterscheiden
- Bit 7 und Bit 5 gesetzt: freie Leitungskarte, nicht als Fernschreiber anrufen
- Bit 7 gesetzt, Bit 5 gelöscht: freie Nebenstelle

## 6. Kommandos

|Byte|Name in der Spezifikation|Bedeutung|erwartete Antwort|
|---|---|---|---|
|`01`–`6E`|Connect|Leitung belegen; der Wert ist die Busadresse des Rufenden. Nur an freie Karten.|keine|
|`A3`|ActivateCmd|Einschalten. Eine Nebenstelle startet den Fernschreiber, eine Leitungskarte bereitet die Wahl vor.|`A5` oder `A6`, bei Störung `AA`|
|`A6`|DialAck|Wahl frei|Ziffern|
|`B0`–`B9`|Dial|eine Wahlziffer|keine|
|`A5`|ActivateAck|Fernschreiber läuft bzw. Verbindung nach außen steht|keine|
|`9C`|MarkCmd|Wechsel nach Mark|keine|
|`9A`|RepMarkCmd|Wiederholung von `9C`|keine|
|`93`|SpaceCmd|Wechsel nach Space|keine|
|`96`|RepSpaceCmd|Wiederholung von `93`|keine|
|`A9`|Heartbeat|Lebenszeichen|keine|
|`AA`|DisconnCmd|Schluss, auch bei Fehlern im Aufbau|`AC`|
|`AC`|DisconnAck|Schlussquittung|keine|
|`6F`–`7F`|SpecialConnect|reserviert|ignorieren|
|übrige|–|reserviert, nicht senden|ignorieren|

## 7. Abläufe

Die Zeiten zählen jeweils ab dem ersten Paket.

### Einschalten der Karte

Simuliert mit Nummer 33: Nach 0,76 s antwortet die Karte auf Statusabfragen mit `80`. Nach 1,07 s liest sie ihre eigene Adresse, um eine doppelte Vergabe zu erkennen. Der Zeitpunkt ist 1 s plus 2 ms mal Busadresse, damit nicht alle Karten gleichzeitig prüfen. Laut Quelltext soll eine Karte frühestens 1 s nach dem Einschalten selbst senden.

### Abgehender Ruf

Gemessen: Nebenstelle 44 wählt über die Ethernetkarte 0 die Nummer 11168.

|Zeit|Richtung|Byte|Bedeutung|
|---|---|---|---|
|0 ms|44 liest 0|`A0`|frei|
|0,67 ms|44 → 0|`2C`|Connect mit wiederholtem START|
|1,35 ms|44 → 0|`A3`|Einschalten|
|7,03 ms|0 → 44|`A6`|Wahl frei|
|524 bis 3030 ms|44 → 0|`B1` `B1` `B1` `B6` `B8`|Ziffern, wie sie gewählt werden|
|4449 ms|0 → 44|`A5`|Verbindung nach außen steht|
|4948 ms|44 → 0|Pegel|Karte 44 fragt selbst den Namengeber ab ("Wer da?")|
|5969 ms|0 → 44|Pegel|erstes Zeichen der Ethernetkarte|

- Erst `A5` schaltet den Fernschreiber der rufenden Nebenstelle ein. Wann er läuft, erfährt die Leitungskarte im üblichen Ablauf nicht. Sie wartet deshalb **1,5 s** bis zum ersten Zeichen.
- Die Abfrage "Wer da?" sendet die Nebenstelle, wenn an ihr "Wählscheibe = nein" eingestellt ist: 0,5 s nach `A5`, dann alle 5 s, höchstens fünfmal (Quelltext).
- Kommt keine Verbindung zustande, sendet die Leitungskarte `AA`.

**"Neues internes Busprotokoll":** Hier sendet die Leitungskarte statt `A5` ein `A3`. Die Nebenstelle startet den Fernschreiber und meldet mit `A5`, dass er läuft. Die feste Wartezeit entfällt (simuliert: `A5` nach 0,80 s, Status danach `2F` statt `27`). Alle Karten brauchen dafür mindestens Firmware 450, serielle Karten 549.

### Ankommender Ruf

Gemessen: Die TWI-Karte (Nummer 9) ruft Nebenstelle 44.

|Zeit|Richtung|Byte|Bedeutung|
|---|---|---|---|
|0 ms|9 liest 44|`80`|frei|
|0,67 ms|9 → 44|`6D`|Connect (109 = Nummer 9)|
|2,07 ms|9 → 44|`A3`|Einschalten|
|619 ms|44 → 9|`A5`|Fernschreiber läuft|

- Nach `A5` darf sofort Text folgen.
- Eine Leitungskarte ruft nur Karten mit Status "frei" und ohne Bit 5. Sondergeräte (Bit 4) ruft sie nur bei Durchwahl, oder wenn sie als Hauptanschluss eingetragen sind (Quelltext).

### Interner Ruf

Mitschnitt 2015: Nebenstelle 31 ruft 33.

|Zeit|Richtung|Byte|Bedeutung|
|---|---|---|---|
|0 ms|31 liest 33|`80`|frei|
|0,67 ms|31 → 33|`1F`|Connect|
|1,50 ms|31 → 33|`A3`|Einschalten|
|1234 ms|33 → 31|`A5`|Fernschreiber läuft|
|16 668 ms|31 → 33|`AA`|Schluss|
|20 032 ms|33 → 31|`AC`|Schlussquittung|

Davor steht noch die Abfrage der einstelligen Nummer 3 nach der ersten Ziffer. Sie bleibt hier ohne Antwort.

### Trennen

Jede Seite kann mit `AA` trennen, die andere bestätigt mit `AC`. Danach sind beide frei.

- Die Ethernetkarte quittiert sofort (gemessen 1,15 ms).
- Eine Nebenstelle quittiert erst, wenn ihr Fernschreiber steht: gemessen 1,60 und 1,61 s, 2015 zwischen 0,28 und 3,36 s. Bis dahin sendet sie weiter Lebenszeichen.
- Wird am TW39-Fernschreiber selbst abgeschaltet, erkennt die Karte das erst nach 0,8 s ohne Strom. So lange überträgt sie Space. Der Partner empfängt also vor dem `AA` eine lange Space-Phase und muss Zeichen ohne Stoppbit verwerfen (simuliert).

### Wenn etwas nicht klappt

|Fall|Verlauf|Herkunft|
|---|---|---|
|Nummer nicht vorhanden|Weder die einstellige noch die zweistellige Adresse antwortet, die rufende Karte bricht ab.|simuliert|
|besetzt|Im Status fehlt `80`: STOP ohne Connect, die rufende Karte bricht ab.|simuliert|
|Fernschreiber läuft nicht an|Nach 7 s sendet die Nebenstelle `AA` und sperrt sich für weitere Rufe (Status `00`, blaue LED blinkt). Die Sperre endet, wenn jemand den Fernschreiber einschaltet oder den Taster der Karte drückt.|simuliert|
|Partner verstummt|Die Ethernetkarte trennt nach 4 s mit `AA`. Eine Nebenstelle startet nach 2 s neu und ist nach 2,8 s wieder frei.|Quelltext, simuliert|
|`AC` bleibt aus|Die Karte geht nach Ablauf ihrer Wartezeit trotzdem in Ruhe.|Quelltext|

## 8. Zeichenübertragung

Mark ist der Ruhezustand (Strom fließt), Space der stromlose Zustand. Jeder Wechsel wird sofort übertragen und kurz darauf einmal wiederholt: `9C` und `9A` für Mark, `93` und `96` für Space. Die Wiederholung sichert gegen Verluste, denn bestätigt wird nichts. Der Empfänger übernimmt den Pegel aus jedem der vier Kommandos.

Ein Zeichen besteht aus Startbit (Space), fünf Datenbits mit dem niederwertigsten zuerst und 1,5 Stoppbits (Mark). Beispiel aus einer Aufnahme: Die Ethernetkarte sendet bei 50 Baud die Ziffer 2 (Datenbits 1 1 0 0 1).

|Zeit|Bytes|Pegel danach|Teil des Zeichens|
|---|---|---|---|
|0,0 und 3,4 ms|`93` `96`|Space|Startbit|
|20,1 und 23,5 ms|`9C` `9A`|Mark|Datenbits 1 1|
|60,5 und 63,8 ms|`93` `96`|Space|Datenbits 0 0|
|100,8 und 104,2 ms|`9C` `9A`|Mark|Datenbit 1 und Stoppbits|
|151,2 ms|`93`|Space|Startbit des nächsten Zeichens|

|Geschwindigkeit|Bitlänge genau|Nebenstelle (Quelltext)|
|---|---|---|
|45,45 Baud (USTTY)|22,0 ms|22 ms|
|50 Baud|20,0 ms|20 ms|
|75 Baud|13,3 ms|13 ms|
|100 Baud|10,0 ms|10 ms|

Gemessener Zeichenabstand bei 50 Baud: Ethernetkarte 151,2 ms, TWI-Karte 150,25 ms, ED1000-Karte 149,8 bis 150 ms (rechnerisch 150 ms).

Die Empfänger tasten rund um die Bitmitte ab. Verzögerungen von ein bis drei Millisekunden, wie sie auf dem Bus vorkommen, stören bei 50 Baud deshalb nicht. Bei 100 Baud ist der Spielraum nur halb so groß.

## 9. Uhrzeit

Ethernetkarten können jede Minute die Uhrzeit an alle Karten verteilen, als Rundsendung mit 9 Bytes:

|Byte|1|2|3|4|5|6|7|8|9|
|---|---|---|---|---|---|---|---|---|---|
|Inhalt|`c`|`l`|`k`|Jahr − 2000|Monat|Tag|Stunde|Minute|Wochentag|
|28.12.2026 23:05|`63`|`6C`|`6B`|`1A`|`0C`|`1C`|`17`|`05`|`01`|

- Alle Werte sind binär. Der Wochentag läuft von 1 (Montag) bis 7 (Sonntag).
- Die Ethernetkarte sendet nur, wenn sie selbst keine Verbindung hat (Quelltext).
- Empfänger verlangen mindestens 8 Bytes und den Anfang `clk`. Firmware von 2015 sendete noch keinen Wochentag und füllte mit Nullen auf 16 Bytes auf.
- Ausgewertet wird die Uhrzeit von TW39 + Seriell, ED1000, V.21, Hellschreiber, Analogmodem, Seriell mit Speicher, T loch 15 und der Karte für Fernschreiber ohne Fernschaltgerät. Die alte TW39-Karte, Seriell ohne Speicher, Messgerät und Wahlbrücke ignorieren sie.
- **Falle:** Eine Ethernetkarte ohne Netzwerkzeit verteilt trotzdem, und zwar ab dem 1.1.1900 (gemessen: `63 6C 6B 9C 01 01 00 09 01`). Die Empfänger übernehmen das ungeprüft. Eigene Empfänger sollten Jahreswerte über 99 verwerfen.

## 10. Zeiten und Grenzwerte

|Vorgang|Spezifikation|Originalfirmware|gemessen|
|---|---|---|---|
|Lebenszeichen, Nebenstelle|höchstens 2 s|785 ms|784 bis 785 ms (2015: 682 ms)|
|Lebenszeichen, Ethernetkarte|höchstens 2 s|500 ms|503 bis 506 ms|
|Lebenszeichen, Analogmodem|höchstens 2 s|674 ms|–|
|Partner gilt als verloren, Ethernetkarte|4 s|4 s|–|
|Partner gilt als verloren, Nebenstelle|4 s|**2 s, dann Neustart**|–|
|Wiederholung eines Pegels, Nebenstelle|1 ms|sofort|0,78 bis 1,47 ms|
|Wiederholung eines Pegels, Ethernetkarte|1 ms|–|2,8 bis 3,6 ms (2015: 6 ms)|
|Connect bis `A3`|–|sofort|0,68 ms|
|`A3` bis `A6`|6 s|sofort|5,7 ms (2015: 17 ms)|
|`A3` bis `A5`, Nebenstelle|6 s|bis 7,5 s, siehe unten|0,62 s (2015: 0,38 bis 1,23 s)|
|Warten auf `A5`, Ethernetkarte|–|30 s|–|
|`A5` bis zum ersten Zeichen, Ethernetkarte|–|1,5 s|1,52 s|
|`AA` bis `AC`, Ethernetkarte|–|sofort|1,15 ms|
|`AA` bis `AC`, Nebenstelle|–|wenn der Fernschreiber steht|1,6 s (2015: 0,28 bis 3,36 s)|
|Warten auf `AC`|–|Ethernetkarte 3 s, Nebenstelle 4 s, Analogmodem 1,5 oder 2,5 s, Messgerät 2,5 s|–|
|Wahlpause, Nebenstelle|–|15 s bis zur ersten Ziffer, 45 s nach der letzten|–|
|Wahlpause, Ethernetkarte|–|nach 15 s Abbruch mit "bk"|–|
|keine Pegelwechsel in beiden Richtungen, Ethernetkarte|–|nach 10 min Trennung|–|

**Anlaufzeit der Nebenstelle:** Meldet der Fernschreiber innerhalb von 7 s kein "läuft", gibt die Karte auf. Einstellbar sind 3 bis 25 s, beim Hellschreiber sind 20 s voreingestellt. Die Meldung muss 0,3 s stabil sein, danach folgt eine einstellbare Verzögerung von normalerweise 0,5 s. Mit den Voreinstellungen kann `A5` also bis zu 7,5 s auf sich warten lassen (simuliert). Wer eine Nebenstelle ruft, sollte **mindestens 10 s** warten.

## 11. Eigenheiten der Originalfirmware

Diese Punkte stehen nicht in der Spezifikation. Sie können erklären, warum eine Karte scheinbar grundlos hängt, und sind beim Bau eigener Teilnehmer wichtig. Geprüft wurden sie mit der Karte "TW39 + Seriell". ED1000, V.21, Hellschreiber und serielle Karten verwenden denselben Programmteil für den Bus.

### Neustart ohne Lebenszeichen

Während einer Verbindung startet eine Nebenstelle neu, wenn sie 2 s lang nicht beschrieben wird. **Statusabfragen und Rundsendungen zählen nicht**, nur Kommandos an ihre Adresse. Der Neustart dauert 0,8 s, danach ist die Karte frei. Der Partner erfährt davon nichts.

### Freie Karte wird durch Steuerkommandos blockiert

Bekommt eine **freie** Nebenstelle ein Kommando außer `A9` und den vier Pegelkommandos, löscht sie ihr Frei-Bit und setzt es nicht wieder. Sie meldet dann dauerhaft `00` (Sondergeräte `10`) und gilt als besetzt, obwohl keine Verbindung besteht. Simuliert mit `AA`, `AC`, `A3`, `A5`, `A6`, einer Ziffer und `C0`.

Frei wird sie erst wieder durch einen eigenen Ruf, durch Sperren und Entsperren am Taster oder durch Aus- und Einschalten. Die Ethernetkarte ist nicht betroffen, sie erholt sich selbst.

So kommt es dazu:

- Eine Karte ist während der Verbindung neu gestartet, und der Partner schickt ihr anschließend `AA`. Die Ethernetkarte vermeidet das: Sie liest vor jedem `AA` den Status und sendet nur, wenn der Partner noch belegt ist.
- **Verspätete Schlussquittung:** Bei einem internen Ruf legt der Rufende auf, während der andere Fernschreiber noch anläuft. Die angerufene Karte quittiert erst nach dem Anlaufen. Dauert das länger als 4 s, ist der Rufende schon wieder frei und wird durch das späte `AC` blockiert (simuliert).

### Gleichzeitiges Trennen

Senden beide Seiten im selben Augenblick `AA`, hängt die Nebenstelle danach fest. Das Zeitfenster ist gut 1 ms breit (simuliert). Die Karte meldet Status `14` und schickt dem alten Partner endlos alle 0,79 s ein `A9`. Ein weiteres Kommando befreit sie nicht. Beim nächsten eigenen Ruf geht sie in den Fehlerstopp 8.

Trifft das `AA` des Partners genau mit dem Ende eines Fehlstarts zusammen (7 s nach `A3`), folgt Fehlerstopp 10.

### Deaktivierte Karte

Ist eine Nebenstelle gesperrt, im Lokalbetrieb oder in der Konfiguration, meldet sie `00`. Bekommt sie jetzt `AA`, `AC` oder `A5`, geht sie in den Fehlerstopp 1. `A9` und Pegelkommandos schaden nicht (simuliert).

### Fehlerstopp

Bei Zuständen, die nicht vorkommen dürfen, hält die Karte dauerhaft an. Sie antwortet dann **nicht mehr auf dem Bus**, die Nummer erscheint also als nicht vorhanden. Die LEDs blinken den Fehlercode binär: rot = 1, gelb = 2, grün = 4, blau = 8. Abhilfe: Taster etwa 3 s drücken und loslassen, oder Aus- und Einschalten.

|Code|LEDs|Ursache|
|---|---|---|
|1|rot|Kommando an eine deaktivierte Karte|
|2|gelb|Rundsendung ohne Freigabe|
|3|rot, gelb|Kommando im falschen Zustand|
|7|rot, gelb, grün|interner Fehler|
|8|blau|unerlaubte Einschaltung|
|9|rot, blau|unerlaubte Wahl|
|10|gelb, blau|unerlaubte Aktivierung oder Deaktivierung|

### Weitere Abweichungen

- Eine Nebenstelle behandelt jedes Kommando von `00` bis `7F` als Connect, auch die reservierten Werte ab `6F`. Kommt kein weiteres Paket, startet sie nach 2 s neu und ist dann wieder frei.
- Rufen sich zwei Karten im selben Augenblick gegenseitig, startet die Nebenstelle schlimmstenfalls einmal neu. Danach sind beide frei (simuliert mit der TWI-Karte).

## 12. Regeln für eigene Busteilnehmer

**Senden**

1. Vor jedem Ruf den Status lesen und das Connect mit wiederholtem START anschließen, nur bei gesetztem Frei-Bit.
2. `A3`, `A5`, `A6`, `AA`, `AC` und Ziffern nur an den Partner der eigenen Verbindung schicken, nie an eine freie oder fremde Karte. Statusabfragen sind immer erlaubt.
3. Vor `AA` den Status des Partners lesen, ebenso vor einem `A5` oder `A3`, das erst nach längerem Warten kommt. Ist der Partner frei oder antwortet er nicht, ist die Verbindung bereits zu Ende, und es wird nichts mehr gesendet.
4. Dem Partner vom Connect bis zur Schlussquittung mindestens alle 0,8 s etwas senden, notfalls `A9`. Die Grenze liegt bei 2 s.
5. `AA` sofort mit `AC` beantworten.
6. Ein NACK auf das Datenbyte als Erfolg werten, ein NACK auf die Adresse als nicht zugestellt.
7. Nach verlorener Arbitrierung automatisch wiederholen, ein Connect von der Statusabfrage an.
8. Auf `A5` mindestens 10 s warten.

**Empfangen**

9. Statusabfragen in jedem Zustand beantworten.
10. Das Frei-Bit schon beim Empfang des Connect löschen, nicht erst in der Hauptschleife. Sonst belegen zwei Rufer dieselbe Leitung.
11. Unbekannte Bytes ignorieren.
12. 4 s ohne Paket vom Partner als Verbindungsende werten.
13. Interrupts nur kurz sperren. Solange die eigene Karte ein Byte nicht abholt, steht der ganze Bus.
14. Zeichen ohne Stoppbit verwerfen und auf Mark warten.

**Allgemein**

15. Nach dem Einschalten die eigene Adresse lesen und bei einer Antwort inaktiv bleiben.
16. Die Uhrzeit nur ohne eigene Verbindung verteilen, und nur, wenn die eigene Uhr gestellt ist.

## 13. Buslast und Parallelbetrieb

Mehrere Verbindungen laufen gleichzeitig auf demselben Bus. Die Pakete mischen sich, ohne sich zu stören.

- Eine Verbindung mit 50 Baud belegt den Bus im Mittel zu 1,6 %, in einzelnen Sekunden bis zu 5,9 % (gemessen).
- Ein Pegelwechsel wartet, bis das laufende Paket beendet ist: 0,7 ms, bei einem Connect 1,3 ms, bei der Uhrzeit 3,1 ms. Wollen mehrere Karten gleichzeitig senden, kommen deren Pakete dazu.
- Im Paralleltest am 28.12.2026 fragte die TWI-Karte alle Nummern ab, während 44 über die Ethernetkarte verbunden war. Alle 13 Durchgänge mit zusammen 1417 Abfragen lieferten stimmige Ergebnisse. Aufgezeichnet sind davon die ersten 14 Abfragen. Die Pegelwechsel der fremden Verbindung wichen dabei höchstens 0,96 ms vom 20-ms-Raster ab, genauso viel wie ohne Abfragen.
- In der Simulation blieben drei gleichzeitige Verbindungen auch bei 78 % Buslast in beiden Richtungen fehlerfrei.

Ein Durchgang über alle 109 fremden Nummern dauert vom PC aus rund 3,3 s, weil jede Abfrage einzeln über die serielle Schnittstelle läuft. Am Bus selbst wären es etwa 45 ms.

## 14. Aufzeichnen und Fehlersuche

### Aufnahme mit PulseView

1. GND, SDA und SCL am Versorgungsstecker SV9 (Pins 7, 10, 9) oder am Steckverbinder einer Karte anschließen. Der Analysator muss 5 V vertragen.
2. Abtastrate **1 MHz**. Das ergibt über 30 Messpunkte je Takt und reicht für alles in diesem Dokument. Höhere Raten verkürzen nur die mögliche Aufnahmedauer.
3. Decoder "I²C" hinzufügen und SDA und SCL zuordnen. Bei den Aufnahmen vom 28.12.2026 liegt SDA auf D0 und SCL auf D1.
4. Als `.sr` speichern. Dieses Format enthält die Rohdaten, eine Aufnahme von 90 s ist nur rund 150 kB groß.

Beim Lesen helfen die Bytes aus [Abschnitt 6](#6-kommandos). Lebenszeichen und Pegel machen den größten Teil des Verkehrs aus. Wer sie ausblendet, sieht den Verbindungsablauf auf einen Blick.

### Typische Anzeichen

|Beobachtung|Wahrscheinliche Ursache|
|---|---|
|gelbe LED der Stromversorgungskarte leuchtet dauernd|eine Karte hält SCL fest; Karten einzeln ziehen|
|kein Verkehr, beide Leitungen auf low|Pull-ups fehlen, z. B. ohne Stromversorgungskarte|
|Nummer antwortet nicht, obwohl die Karte steckt, LEDs blinken gemeinsam|[Fehlerstopp](#fehlerstopp)|
|Status dauernd `00` oder `10`, kein Verkehr zu dieser Karte|[blockierte freie Karte](#freie-karte-wird-durch-steuerkommandos-blockiert) oder absichtlich gesperrt (blaue LED)|
|Status `14`, alle 0,79 s ein `A9` an immer dieselbe Nummer|Karte hängt nach [gleichzeitigem Trennen](#gleichzeitiges-trennen)|
|Verbindung bricht nach 2 s ab, Nummer 0,8 s lang ohne Antwort|Nebenstelle hat neu gestartet, weil Lebenszeichen fehlten|
|`AA` rund 7 s nach `A3`|Fernschreiber ist nicht angelaufen|
|auf jedes Datenbyte folgt NACK|normal|
|Rundsendung mit Jahr `9C`|Ethernetkarte ohne Netzwerkzeit|

## 15. Abgleich mit Spezifikation und Aufnahmen

### Wo die Wirklichkeit von der Spezifikation abweicht

|Thema|Spezifikation|Wirklichkeit|
|---|---|---|
|Partner ohne Lebenszeichen|Verbindung gilt nach 4 s als verloren|Nebenstellen starten schon nach 2 s neu|
|Antwort auf `A3`|innerhalb von 6 s|`A5` regulär bis 7,5 s, Hellschreiber noch später|
|Wiederholung der Pegel|nach 1 ms|0,8 bis 3,6 ms, je nach Karte|
|Datenbyte|nicht beschrieben|wird mit NACK beantwortet|
|Connect|nicht beschrieben|Statusabfrage und Kommando mit wiederholtem START|
|reservierte Werte `6F`–`7F`|ignorieren|Nebenstellen behandeln sie als Connect|
|Uhrzeit|"will be added soon"|[Abschnitt 9](#9-uhrzeit)|

### Verglichene Aufnahmen

|Quelle|Inhalt|Umfang|Ergebnis|
|---|---|---|---|
|`LOGALT`|44 ruft über Ethernetkarte 0, vollständiger Ruf|36 s, 887 Pakete|stimmt überein|
|`Test1`|44 ruft TWI-Karte 9|88 s, 2083 Pakete|stimmt überein|
|`Test2`|TWI-Karte 9 ruft 44|90 s, 2130 Pakete|stimmt überein|
|`LogPAL`|44 ruft über Ethernetkarte 0, dazu Abfragen der TWI-Karte|23 s, 236 Pakete|stimmt überein; Aufnahme endet während der Verbindung, das Trennen fehlt|
|sechs Protokolle der Testscripts|Rufe in beide Richtungen, 13 Durchgänge über alle Nummern|1417 Abfragen|stimmt überein|
|sieben Mitschnitte 2015|interne Rufe zwischen 31, 33, 44 und 55, Rufe über Ethernet|rund 4100 Pakete|gleicher Ablauf, abweichende Zeiten in [Abschnitt 10](#10-zeiten-und-grenzwerte) vermerkt; einzelne Pakete unlesbar|

Die Aufnahmen vom 28.12.2026 sind nicht Teil des Repositorys.

### Noch offen

- Zwei gleichzeitige Verbindungen, davon eine über die TWI-Karte, sind an echter Hardware nicht aufgezeichnet, nur simuliert.
- Andere Geschwindigkeiten als 50 Baud und das "Neue interne Busprotokoll" sind nur aus dem Quelltext und der Simulation bekannt.
- Die Eigenheiten aus Abschnitt 11 wurden an echter Hardware nicht ausgelöst.
- Nicht untersucht ist die Karte "UniversalIF".

## 16. Quellen

- [i-Telex auf SourceForge](https://sourceforge.net/p/itelex/): Spezifikation, Quelltexte und Schaltpläne. Für den Bus maßgeblich sind `TxP2-Defs.h` (Kommandos), `BusKomm.c` (Pakete), `TxP2-Endgeraet.c` (Nebenstelle) und `iTelex.c` (Ethernetkarte).
- [Fertige Firmware der Karten](http://www.telexupdate.de/stab_binaries/)
- [txDevTWI.md](txDevTWI.md): TWI-Karte und TWI-Device von piTelex
