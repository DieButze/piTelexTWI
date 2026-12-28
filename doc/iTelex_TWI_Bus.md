# TWI-Bus der i-Telex-Anlage – Technische Spezifikation

Über den TWI-Bus sind die Karten einer i-Telex-Anlage miteinander verbunden. Dieses Dokument legt fest, wie ein Teilnehmer an diesem Bus arbeiten muss: Anschluss, Adressen, Pakete, Kommandos, Abläufe und Zeiten. Es genügt, um eine eigene Karte zu entwickeln, die mit den vorhandenen Karten zusammenarbeitet.

**Inhalt**

1. [Geltung und Schreibweise](#1-geltung-und-schreibweise)
2. [Überblick](#2-überblick)
3. [Hardware](#3-hardware)
4. [Pakete](#4-pakete)
5. [Nummern und Adressen](#5-nummern-und-adressen)
6. [Statusbyte](#6-statusbyte)
7. [Kommandos](#7-kommandos)
8. [Verbindungen](#8-verbindungen)
9. [Zeichenübertragung](#9-zeichenübertragung)
10. [Uhrzeit](#10-uhrzeit)
11. [Zeiten](#11-zeiten)
12. [Anforderungen an Teilnehmer](#12-anforderungen-an-teilnehmer)
13. [Eigenheiten vorhandener Karten](#13-eigenheiten-vorhandener-karten)

Anhang: [A. Fehlersuche](#a-fehlersuche), [B. Unterschiede zur Originalspezifikation](#b-unterschiede-zur-originalspezifikation), [C. Grundlagen](#c-grundlagen)

## 1. Geltung und Schreibweise

Die Spezifikation gilt für alle Karten am i-Telex-Bus. Sie ergänzt die knappe Originalspezifikation des i-Telex-Projekts um das Verhalten der vorhandenen Karten.

- **MUSS** und **DARF NICHT**: notwendig, sonst arbeitet der Teilnehmer nicht mit den vorhandenen Karten zusammen oder stört andere.
- **SOLL**: empfohlen. Abweichungen sind möglich, haben aber Nachteile.
- **DARF**: freigestellt.

Bytes stehen hexadezimal ohne Vorsatz, z. B. `A5`. Bit 7 ist das höchstwertige Bit.

|Begriff|Bedeutung|
|---|---|
|Teilnehmer|jede Karte am Bus. Enthält eine Karte zwei unabhängige Teile mit eigener Nummer, zählt jeder Teil als Teilnehmer.|
|Nebenstelle|Teilnehmer mit angeschlossenem Fernschreiber (TW39, ED1000, V.21, seriell …)|
|Leitungskarte|Teilnehmer, der Verbindungen nach außen herstellt (Ethernet, Analogmodem)|
|Partner|der andere Teilnehmer einer Verbindung|
|Paket|eine Übertragung auf dem Bus, von START bis STOP|
|Telegramm|das Schriftstück, das bei der Verbindung zweier Fernschreiber entsteht. Es besteht auf dem Bus aus vielen Paketen.|
|Mark, Space|Strom fließt (Ruhezustand), Strom unterbrochen|

## 2. Überblick

- **Bus:** I²C (bei Atmel "TWI") mit 5 V und 30 kHz. Eine Zentrale gibt es nicht, jeder Teilnehmer darf jederzeit senden (Multi-Master).
- **Adresse:** Die Busadresse eines Teilnehmers ergibt sich aus seiner Nummer.
- **Schreiben:** überträgt ein Kommando, das aus genau einem Byte besteht.
- **Lesen:** liefert das Statusbyte des Teilnehmers.
- **Verbindung:** besteht immer zwischen genau zwei Teilnehmern. Mehrere Verbindungen laufen gleichzeitig auf demselben Bus.
- **Text:** wird nicht als Zeichen übertragen, sondern als Folge von Wechseln zwischen Mark und Space, in Echtzeit. Der Bus kennt deshalb weder Geschwindigkeit noch Code, nur die beiden Partner müssen darin übereinstimmen.

## 3. Hardware

### 3.1 Anschlüsse

|Signal|Steckplatz (DIN 41612)|Versorgungsstecker SV9 der Busplatine|Steckverbinder auf den Karten|
|---|---|---|---|
|SCL|A2, C2|9|1|
|SDA|A6, C6|10|5|
|GND|A4, C4|7, 8|2, 3, 4, 6, 8, 10|
|+5 V|A8, C8|5, 6|7|
|+12 V|A10, C10|3, 4|9|
|+12 V für Relais|A12, C12|1, 2|–|
|+15 V|–|–|11|
|je Steckplatz eigene Leitungen zum Gerät|A14–A24, C14–C24|–|–|
|VF0, VF30, VF60, VFWS (Fernschreibspannungen)|A26, A28, A30, A32 und C26, C28, C30, C32|–|–|

Der Steckverbinder auf den Karten heißt SV2 (TW39 + Seriell) oder SV6 (Ethernetkarte).

**Achtung:** Die Fernschreibspannungen sind von GND getrennt. VF0 ist nicht GND und DARF NICHT damit verbunden werden.

### 3.2 Elektrische Eigenschaften

- **Pegel:** 5 V. Bausteine mit 3,3 V brauchen einen Pegelwandler.
- **Pull-ups:** je 2,2 kΩ von SDA und SCL nach +5 V. Sie sitzen auf der Stromversorgungskarte (R3, R4). Andere Karten SOLLEN keine eigenen haben. Beim Betrieb ohne Stromversorgungskarte sind externe nötig, z. B. je 4,7 kΩ.
- **Busanzeige:** Die gelbe LED (D13) der Stromversorgungskarte leuchtet, solange SCL auf low liegt. Bei Verkehr flackert sie.

### 3.3 Anforderungen an den I²C-Baustein

Ein Teilnehmer MUSS zugleich Master und Slave sein und Arbitrierung sowie Taktdehnung beherrschen. Der I²C-Controller des Raspberry Pi ist für diesen Betrieb nicht vorgesehen. Geeignet ist z. B. das TWI der ATmega-Bausteine.

## 4. Pakete

### 4.1 Aufbau

    Schreiben       S  Adresse+W  A   Kommando  N   P
    Status lesen    S  Adresse+R  A   Status    N   P
    Connect         S  Adresse+R  A   Status    N   Sr  Adresse+W  A   eigene Adresse  N   P
    Rundsendung     S  00         A   Byte 1    A   Byte 2  A  ...  Byte 9  A   P

    S = START   Sr = wiederholter START   P = STOP   A = ACK   N = NACK

- **Schreiben:** Der Empfänger nimmt genau ein Byte an und beantwortet es mit NACK. Das Kommando ist damit zugestellt. Der Sender MUSS auch ein ACK an dieser Stelle akzeptieren.
- **Kein ACK auf die Adresse:** Das Paket ist nicht zugestellt. Die Nummer ist nicht vorhanden, oder die Karte startet gerade neu oder steht im [Fehlerstopp](#fehlerstopp).
- **Connect:** Statusabfrage und Kommando sind durch einen wiederholten START verbunden. So kann kein anderer Teilnehmer den Partner dazwischen belegen. Ist der Partner nicht frei, folgt auf den Status STOP, und das Kommando entfällt.
- **Rundsendung:** geht an Adresse 0. Empfänger bestätigen jedes Byte mit ACK. Jeder Teilnehmer DARF Rundsendungen ignorieren.

### 4.2 Takt

|Größe|Wert|
|---|---|
|Taktfrequenz|30 kHz nominell|
|high- und low-Zeit|je 16 bis 17 µs|
|Kommando oder Statusabfrage|0,67 ms, mit Taktdehnung bis 1,1 ms|
|Statusabfrage ohne Antwort|0,37 ms|
|Connect|1,33 ms|
|Rundsendung der Uhrzeit|3,1 ms|
|Pause zwischen zwei Paketen|ab 1,2 µs|

Die kürzeste Pause liegt unter dem Mindestwert der I²C-Norm. Ein Teilnehmer MUSS auch dann das nächste START erkennen.

### 4.3 Gleichzeitiges Senden

Beginnen mehrere Teilnehmer im selben Augenblick, entscheidet die Arbitrierung von I²C. Der Verlierer bricht ab, ohne das Paket des Gewinners zu stören.

- Die kleinere Zieladresse gewinnt, Rundsendungen gewinnen immer. Bei gleicher Adresse geht Schreiben vor Lesen.
- Der Verlierer MUSS sein Paket nach dem STOP wiederholen, ein Connect von der Statusabfrage an.
- Ist der Verlierer selbst der Angesprochene, MUSS er noch im laufenden Paket auf Empfang wechseln.

### 4.4 Taktdehnung

Der Empfänger hält SCL auf low, bis er das Byte verarbeitet hat, typisch 15 µs, nach dem Adressbyte bis etwa 0,45 ms. Solange steht der ganze Bus. Interrupts SOLLEN deshalb nur kurz gesperrt werden.

### 4.5 Buslast

Eine Verbindung mit 50 Baud belegt den Bus zu höchstens etwa 6 %, im Mittel zu weniger als 2 %. Ein Paket wartet auf das Ende des laufenden Pakets, also höchstens 3,1 ms. Senden mehrere Teilnehmer gleichzeitig, kommen deren Pakete hinzu.

## 5. Nummern und Adressen

|Nummer|Busadresse|erstes Byte beim Schreiben / Lesen|
|---|---|---|
|01 bis 99|1 bis 99|`02`/`03` bis `C6`/`C7`|
|00|100|`C8`/`C9`|
|1 bis 9|101 bis 109|`CA`/`CB` bis `DA`/`DB`|
|0|110|`DC`/`DD`|
|Rundsendung|0|`00`|
|reserviert (Laden von Firmware)|119|`EE`/`EF`|

- Das erste Byte ist die Busadresse mal 2, beim Lesen plus 1. Der Quelltext des i-Telex-Projekts nennt meist diesen Wert statt der Busadresse.
- Beim Connect steht die eigene Busadresse als Datenbyte **nicht** mal 2: Nummer 44 sendet `2C`, Nummer 0 sendet `6E`.
- **Doppelte Vergabe:** Ein Teilnehmer MUSS nach dem Einschalten zuerst seine eigene Adresse lesen. Antwortet ein anderer Teilnehmer, ist die Nummer vergeben, und er bleibt inaktiv. Er SOLL damit 1 s plus 2 ms mal Busadresse warten, damit nicht alle Karten gleichzeitig prüfen.
- **Wahl einer internen Nummer:** Nebenstellen prüfen nach der ersten Ziffer die einstellige Nummer und nach der zweiten die zweistellige. Gibt es die Nummer 3, sind 30 bis 39 intern nicht wählbar.

## 6. Statusbyte

Ein Teilnehmer MUSS Statusabfragen in jedem Zustand beantworten.

|Bit|Maske|bei freier Karte (Bit 7 = 1)|bei nicht freier Karte (Bit 7 = 0)|
|---|---|---|---|
|7|`80`|frei, bereit für ein Connect|belegt oder gesperrt|
|6|`40`|Kommando empfangen, noch nicht verarbeitet|ebenso|
|5|`20`|Leitungskarte|Verbindung steht|
|4|`10`|Sondergerät, soll keine Rufe bekommen|wurde angerufen|
|3|`08`|–|Gerät soll laufen (Einschaltbefehl)|
|2|`04`|–|Pegel **zum** Gerät ist Mark|
|1|`02`|–|Gerät meldet "läuft"|
|0|`01`|–|Pegel **vom** Gerät ist Mark|

Auswertung vor einem Ruf:

|Antwort|Bedeutung|
|---|---|
|keine|Nummer nicht vorhanden|
|Bit 7 = 0|besetzt oder gesperrt, von außen nicht zu unterscheiden|
|Bit 7 = 1, Bit 5 = 0|freie Nebenstelle|
|Bit 7 = 1, Bit 5 = 1|freie Leitungskarte, kein Ziel für ankommende Rufe|
|Bit 7 = 1, Bit 4 = 1|freies Sondergerät. Nur rufen, wenn es ausdrücklich gewählt oder als Hauptanschluss eingetragen ist.|

Übliche Werte:

|Status|Nebenstelle|Leitungskarte|
|---|---|---|
|frei|`80`, Sondergerät `90`|`A0`|
|gesperrt, Lokalbetrieb, Konfiguration|`00`|–|
|wählt bzw. nimmt die Wahl entgegen|`00`|`03`|
|ruft und wartet auf `A5`|–|`10`, `1C`|
|wird angerufen, Fernschreiber läuft an|`18`|–|
|verbunden, hat selbst gerufen|`27`|–|
|verbunden, wurde angerufen|`3F`|`2F`|

Die Werte für "verbunden" gelten bei Mark in beiden Richtungen. Die Bits 2 und 0 folgen dem Pegel, aus `27` wird bei Space zum Gerät `23` und bei Space vom Gerät `26`. Einer rufenden Nebenstelle fehlt Bit 3, weil sie kein `A3` bekommen hat.

Verlässlich auswerten lassen sich nur die Bits 7, 5 und 4. Eigene Teilnehmer MÜSSEN Bit 7 und Bit 5 richtig bilden und SOLLEN auch die übrigen Bits liefern.

## 7. Kommandos

|Byte|Name|Bedeutung|Antwort|
|---|---|---|---|
|`01`–`6E`|Connect|Partner belegen. Der Wert ist die Busadresse des Rufenden.|keine|
|`A3`|ActivateCmd|Einschalten. Eine Nebenstelle startet den Fernschreiber, eine Leitungskarte bereitet die Wahl vor.|`A5` bzw. `A6`, bei Störung `AA`|
|`A6`|DialAck|Wahl frei|Ziffern|
|`B0`–`B9`|Dial|eine Wahlziffer, 0 bis 9|keine|
|`A5`|ActivateAck|Fernschreiber läuft bzw. Verbindung nach außen steht|keine|
|`9C`|MarkCmd|Wechsel nach Mark|keine|
|`9A`|RepMarkCmd|Wiederholung von `9C`|keine|
|`93`|SpaceCmd|Wechsel nach Space|keine|
|`96`|RepSpaceCmd|Wiederholung von `93`|keine|
|`A9`|Heartbeat|Lebenszeichen|keine|
|`AA`|DisconnCmd|Schluss, auch bei Fehlern im Verbindungsaufbau|`AC`|
|`AC`|DisconnAck|Schlussquittung|keine|
|`6F`–`7F`|SpecialConnect|reserviert|keine|
|übrige|–|reserviert|keine|

Reservierte Werte DARF ein Teilnehmer NICHT senden. Empfangene SOLL er ignorieren.

**Wer was bekommen darf:** Ein Connect geht nur an freie Teilnehmer. Alle anderen Kommandos gehen ausschließlich an den Partner der eigenen Verbindung. An eine freie oder fremde Karte DÜRFEN sie NICHT gesendet werden, denn sie können diese [blockieren](#freie-karte-wird-durch-steuerkommandos-blockiert) oder ein fremdes Gespräch trennen. Statusabfragen sind immer erlaubt.

## 8. Verbindungen

### 8.1 Zustände

|Zustand|Ereignis|Aktion|nächster Zustand|
|---|---|---|---|
|Frei|Connect empfangen|Bit 7 löschen, Partner merken|Belegt|
|Frei|eigener Ruf|Connect, danach `A3`|Ruf|
|Belegt|`A3` empfangen, Nebenstelle|Fernschreiber einschalten; sobald er läuft, `A5` senden|Verbunden|
|Belegt|`A3` empfangen, Leitungskarte|`A6` senden|Wahl|
|Wahl|Ziffer empfangen|auswerten, Verbindung nach außen aufbauen|Wahl|
|Wahl|Verbindung nach außen steht|`A5` senden|Verbunden|
|Ruf|`A6` empfangen|Ziffern senden|Ruf|
|Ruf|`A5` empfangen|–|Verbunden|
|alle außer Frei|`AA` empfangen|Gerät abschalten, `AC` senden|Frei|
|alle außer Frei|Verbindung beenden, Fehler oder Zeitüberschreitung|[Trennen](#85-trennen)|Trennen|
|Trennen|`AC` empfangen oder Wartezeit abgelaufen|–|Frei|

- Bit 7 MUSS schon beim Empfang des Connect gelöscht werden, also in der Interruptroutine. Sonst können zwei Rufende dieselbe Karte belegen.
- Nach dem Aufbau sind beide Partner gleichberechtigt.
- Vom Connect bis zum Ende der Verbindung MÜSSEN beide Seiten [Lebenszeichen](#86-lebenszeichen) senden.

### 8.2 Ruf über eine Leitungskarte

Nebenstelle 44 wählt über die Ethernetkarte 0 die Nummer 11168:

    Nebenstelle 44                                Leitungskarte 0
         |  Status lesen                        ->  |
         |  <-                       A0  (frei)     |
         |  2C  Connect                         ->  |
         |  A3  Einschalten                     ->  |
         |  <-                       A6  Wahl frei  |
         |  B1 B1 B1 B6 B8  Ziffern             ->  |
         |  <-          A5  Verbindung steht        |   Verbindung nach außen aufgebaut
         |  <->  93 96 9C 9A  Text             <->  |
         |  AA  Schluss                         ->  |
         |  <-                 AC  Schlussquittung  |

- `A5` schaltet den Fernschreiber der rufenden Nebenstelle ein. Sie meldet nicht zurück, wann er läuft. Die Leitungskarte MUSS deshalb bis zum ersten Zeichen warten, üblich sind **1,5 s**.
- Kommt keine Verbindung zustande, sendet die Leitungskarte `AA`.
- Ist an der Nebenstelle "Wählscheibe = nein" eingestellt, sendet sie 0,5 s nach `A5` selbst "Wer da?" und wiederholt das alle 5 s, höchstens fünfmal.

**Variante "Neues internes Busprotokoll":** Statt `A5` sendet die Leitungskarte `A3`. Die Nebenstelle schaltet den Fernschreiber ein und antwortet mit `A5`, sobald er läuft. Die feste Wartezeit entfällt. Alle Karten der Anlage brauchen dafür mindestens Firmware 450, serielle Karten 549. Die Variante MUSS deshalb abschaltbar sein.

### 8.3 Ruf an eine Nebenstelle

Leitungskarte 9 ruft Nebenstelle 44:

    Leitungskarte 9                               Nebenstelle 44
         |  Status lesen                        ->  |
         |  <-                       80  (frei)     |
         |  6D  Connect                         ->  |
         |  A3  Einschalten                     ->  |
         |  <-          A5  Fernschreiber läuft     |   nach dem Anlaufen
         |  <->  93 96 9C 9A  Text             <->  |

- Nach `A5` darf sofort Text folgen.
- Der Rufende MUSS **mindestens 10 s** auf `A5` warten. Mit den Voreinstellungen der Karten kann es bis zu 7,5 s dauern, beim Hellschreiber bis über 20 s.

### 8.4 Interner Ruf

Ruft eine Nebenstelle eine andere, gilt derselbe Ablauf wie in 8.3. Die rufende Nebenstelle prüft vorher die gewählte Nummer wie in [Abschnitt 5](#5-nummern-und-adressen) beschrieben.

### 8.5 Trennen

Jede Seite DARF jederzeit trennen:

1. Status des Partners lesen. Ist er frei oder antwortet er nicht, ist die Verbindung schon beendet. Es wird nichts mehr gesendet.
2. Sonst `AA` senden und auf `AC` warten. Beides SOLL unmittelbar aufeinander folgen, am besten verbunden durch einen wiederholten START wie beim Connect.
3. Kommt innerhalb von 4 s kein `AC`, gilt die Verbindung ebenfalls als beendet.

Wer `AA` empfängt, SOLL sofort mit `AC` antworten. Vorhandene Nebenstellen quittieren erst, wenn ihr Fernschreiber steht, das dauert bis etwa 3,5 s. Bis dahin senden sie weiter Lebenszeichen.

Wird ein Fernschreiber am Gerät selbst abgeschaltet, erkennt die TW39-Karte das erst nach 0,8 s. So lange überträgt sie Space. Der Partner empfängt also vor dem `AA` eine lange Space-Phase.

### 8.6 Lebenszeichen

Jedes Kommando an den Partner gilt als Lebenszeichen. Statusabfragen und Rundsendungen gelten nicht.

- Gibt es nichts anderes zu senden, MUSS vor Ablauf von 2 s ein `A9` folgen. Er SOLL schon nach höchstens 0,8 s gesendet werden, weil vorhandene Nebenstellen nach genau 2 s ohne Kommando [neu starten](#neustart-ohne-lebenszeichen).
- Kommt 4 s lang nichts vom Partner, gilt die Verbindung als verloren und wird nach 8.5 beendet.

### 8.7 Fehlerfälle

|Fall|Verhalten|
|---|---|
|Nummer nicht vorhanden|keine Antwort auf die Statusabfrage, der Rufende bricht ab|
|besetzt|Bit 7 fehlt, der Rufende sendet kein Connect und bricht ab|
|Fernschreiber läuft nicht an|Die Nebenstelle sendet nach 7 s `AA` und sperrt sich (Status `00`, blaue LED blinkt). Die Sperre endet durch Einschalten des Fernschreibers oder den Taster der Karte.|
|Partner verstummt|Eine Leitungskarte trennt nach 4 s. Eine Nebenstelle startet nach 2 s neu und ist nach 2,8 s wieder frei.|
|gegenseitiger Ruf im selben Augenblick|Die Rufe können scheitern. Eine Nebenstelle startet dabei schlimmstenfalls einmal neu, danach sind beide wieder frei.|

## 9. Zeichenübertragung

Jeder Pegelwechsel wird sofort als eigenes Paket übertragen und kurz darauf einmal wiederholt:

|Wechsel nach|Kommando|Wiederholung|
|---|---|---|
|Mark|`9C`|`9A`|
|Space|`93`|`96`|

- Die Wiederholung gleicht Verluste aus, denn eine Bestätigung gibt es nicht. Sie SOLL 1 bis 4 ms nach dem Kommando folgen und DARF das Lebenszeichen ersetzen.
- Der Empfänger MUSS den Pegel aus jedem der vier Kommandos übernehmen.
- Ein Teilnehmer, der Zeichen selbst erzeugt, SOLL die Bitgrenzen auf etwa 1 ms genau einhalten. Abweichungen DÜRFEN sich NICHT aufsummieren.
- Der Empfänger tastet die Bits in der Mitte ab. Zeichen ohne Stoppbit SOLL er verwerfen und auf Mark warten.

Ein Zeichen besteht aus Startbit (Space), fünf Datenbits mit dem niederwertigsten zuerst und 1,5 Stoppbits (Mark). Eine Datenbit-1 ist Mark. Beispiel: Ziffer 2 (Datenbits 1 1 0 0 1) bei 50 Baud.

|Zeit|Bytes|Pegel danach|Teil des Zeichens|
|---|---|---|---|
|0 ms|`93` `96`|Space|Startbit|
|20 ms|`9C` `9A`|Mark|Datenbits 1 1|
|60 ms|`93` `96`|Space|Datenbits 0 0|
|100 ms|`9C` `9A`|Mark|Datenbit 1 und Stoppbits|
|150 ms|`93` `96`|Space|Startbit des nächsten Zeichens|

|Geschwindigkeit|Bitlänge|
|---|---|
|45,45 Baud (USTTY)|22 ms|
|50 Baud|20 ms|
|75 Baud|13,3 ms (vorhandene Nebenstellen: 13 ms)|
|100 Baud|10 ms|

## 10. Uhrzeit

Leitungskarten mit gestellter Uhr DÜRFEN jede Minute Datum und Uhrzeit als Rundsendung mit 9 Bytes verteilen:

|Byte|1|2|3|4|5|6|7|8|9|
|---|---|---|---|---|---|---|---|---|---|
|Inhalt|`c`|`l`|`k`|Jahr − 2000|Monat|Tag|Stunde|Minute|Wochentag|
|28.12.2026 23:05|`63`|`6C`|`6B`|`1A`|`0C`|`1C`|`17`|`05`|`01`|

- Alle Werte sind binär. Der Wochentag läuft von 1 (Montag) bis 7 (Sonntag).
- Sekunden werden nicht übertragen. Der Sender SOLL deshalb zu Beginn der Minute senden.
- Der Sender SOLL nur senden, solange er selbst keine Verbindung hat, und nur, wenn seine Uhr gestellt ist. Ethernetkarten ohne Netzwerkzeit senden trotzdem, beginnend mit dem 1.1.1900 (Jahr = `9C`).
- Der Empfänger MUSS den Anfang `clk` prüfen und SOLL Jahreswerte über 99 verwerfen. Er SOLL auch 8 Bytes ohne Wochentag und längere, mit Nullen aufgefüllte Rundsendungen annehmen, wie ältere Firmware sie sendet.

Ausgewertet wird die Uhrzeit von TW39 + Seriell, ED1000, V.21, Hellschreiber, Analogmodem, Seriell mit Speicher, T loch 15 und der Karte für Fernschreiber ohne Fernschaltgerät. Die alte TW39-Karte, Seriell ohne Speicher, Messgerät und Wahlbrücke ignorieren sie.

## 11. Zeiten

|Vorgang|Vorgabe|vorhandene Karten|
|---|---|---|
|erstes Senden nach dem Einschalten|frühestens nach 1 s|1 s + 2 ms × Busadresse|
|Abstand der Lebenszeichen|höchstens 0,8 s (Grenze 2 s)|Nebenstelle 0,68 bis 0,79 s, Ethernetkarte 0,5 s, Analogmodem 0,67 s|
|Partner gilt als verloren|4 s|Ethernetkarte 4 s, Nebenstelle 2 s mit Neustart|
|Wiederholung eines Pegels|1 bis 4 ms|Nebenstelle 0,8 bis 1,5 ms, Ethernetkarte 2,8 bis 6 ms|
|Connect bis `A3`|sofort|sofort|
|`A3` bis `A6`|höchstens 6 s|6 bis 17 ms|
|Warten auf `A5` nach `A3`|mindestens 10 s|Ethernetkarte 30 s|
|`A3` bis `A5`|sobald der Fernschreiber läuft|typisch 0,4 bis 1,3 s, höchstens 7,5 s mit Voreinstellungen|
|`A5` bis zum ersten Zeichen, Leitungskarte|1,5 s|Ethernetkarte 1,5 s|
|`AA` bis `AC`|sofort|Ethernetkarte etwa 1 ms, Nebenstelle 0,3 bis 3,5 s|
|Warten auf `AC`|4 s|Ethernetkarte 3 s, Nebenstelle 4 s, Analogmodem 1,5 oder 2,5 s, Messgerät 2,5 s|
|Warten auf die erste Ziffer|–|Nebenstelle 15 s|
|Warten auf weitere Ziffern|–|Nebenstelle 45 s, Ethernetkarte 15 s, dann Abbruch mit "bk"|
|Trennung ohne Pegelwechsel in beiden Richtungen|–|Ethernetkarte 10 min|

**Anlaufzeit der Nebenstelle:** Meldet der Fernschreiber innerhalb von 7 s nicht "läuft", bricht die Karte ab. Einstellbar sind 3 bis 25 s, beim Hellschreiber sind 20 s voreingestellt. Die Meldung muss 0,3 s stabil sein, danach folgt eine einstellbare Verzögerung von normalerweise 0,5 s. Zusammen ergibt das den Höchstwert von 7,5 s.

## 12. Anforderungen an Teilnehmer

Zusammenfassung zum Prüfen eigener Entwicklungen:

|Nr.|Anforderung|Abschnitt|
|---|---|---|
|1|zugleich Master und Slave, mit Arbitrierung und Taktdehnung|3.3, 4.3, 4.4|
|2|nach dem Einschalten die eigene Adresse prüfen, bei doppelter Vergabe inaktiv bleiben|5|
|3|Statusabfragen in jedem Zustand beantworten|6|
|4|Bit 7 schon in der Interruptroutine löschen, wenn ein Connect eintrifft|8.1|
|5|Connect nur bei gesetztem Bit 7, mit wiederholtem START|4.1|
|6|NACK auf das Datenbyte als Erfolg werten, NACK auf die Adresse als nicht zugestellt|4.1|
|7|nach verlorener Arbitrierung wiederholen|4.3|
|8|Kommandos nur an den Partner der eigenen Verbindung|7|
|9|vor `AA` den Status lesen, ebenso vor einem `A5` oder `A3`, das erst nach längerem Warten kommt|8.5|
|10|Lebenszeichen spätestens alle 0,8 s, vom Connect bis zum Ende der Verbindung|8.6|
|11|Verbindung nach 4 s ohne Kommando des Partners beenden|8.6|
|12|`AA` mit `AC` beantworten|8.5|
|13|mindestens 10 s auf `A5` warten|8.3|
|14|Pegel aus allen vier Pegelkommandos übernehmen|9|
|15|Uhrzeit nur ohne eigene Verbindung und nur mit gestellter Uhr verteilen|10|

## 13. Eigenheiten vorhandener Karten

Die Firmware der vorhandenen Karten verhält sich in einigen Fällen anders, als man es nach den Abschnitten 4 bis 11 erwartet. Eigene Teilnehmer müssen darauf Rücksicht nehmen. Die Angaben gelten für die Karte "TW39 + Seriell". ED1000, V.21, Hellschreiber und serielle Karten verwenden denselben Programmteil für den Bus.

### Neustart ohne Lebenszeichen

Während einer Verbindung startet eine Nebenstelle neu, wenn sie 2 s lang kein Kommando bekommt. Der Neustart dauert 0,8 s, so lange antwortet sie nicht. Danach ist sie frei. Der Partner wird nicht benachrichtigt und muss das Ende am Status oder am Ausbleiben der Lebenszeichen erkennen.

### Freie Karte wird durch Steuerkommandos blockiert

Bekommt eine **freie** Nebenstelle ein Kommando außer `A9` und den vier Pegelkommandos, löscht sie Bit 7 und setzt es nicht wieder. Sie meldet dann dauerhaft `00` (Sondergeräte `10`) und gilt als besetzt, obwohl keine Verbindung besteht.

Frei wird sie erst wieder durch einen eigenen Ruf (Anruftaste, dann Schlusstaste), durch Sperren und Entsperren am Taster oder durch Aus- und Einschalten. Ethernetkarten sind nicht betroffen.

Dazu kommt es in zwei Fällen:

- **`AA` nach einem Neustart:** Die Nebenstelle ist während der Verbindung neu gestartet, und der Partner sendet trotzdem noch `AA`. Die Statusabfrage nach [8.5](#85-trennen) verhindert das.
- **Verspätetes `AC`:** Bei einem internen Ruf legt der Rufende auf, während der andere Fernschreiber noch anläuft. Die angerufene Karte quittiert erst nach dem Anlaufen. Dauert das länger als 4 s, ist der Rufende schon wieder frei und wird durch das `AC` blockiert.

### Gleichzeitiges Trennen

Senden beide Seiten innerhalb von etwa 1 ms `AA`, bleibt die Nebenstelle hängen. Sie meldet Status `14` und sendet dem alten Partner alle 0,79 s ein `A9`. Über den Bus lässt sie sich nicht befreien, beim nächsten eigenen Ruf geht sie in den Fehlerstopp 8.

Vollständig vermeiden lässt sich das nicht. Das Zeitfenster wird kleiner, wenn der Trennende vor `AA` auch Bit 5 prüft: Fehlt es bei einer bestehenden Verbindung, trennt der Partner gerade selbst. Dann SOLL zunächst etwa 50 ms auf sein `AA` gewartet werden.

Trifft ein `AA` genau mit dem Abbruch eines Fehlstarts zusammen (7 s nach `A3`), folgt Fehlerstopp 10.

### Gesperrte Karte

Eine Nebenstelle, die gesperrt, im Lokalbetrieb oder in der Konfiguration ist, meldet `00`. Bekommt sie jetzt `AA`, `AC` oder `A5`, geht sie in den Fehlerstopp 1. `A9` und Pegelkommandos schaden nicht.

### Fehlerstopp

Bei unzulässigen Zuständen hält eine Karte dauerhaft an. Sie antwortet dann **nicht mehr auf dem Bus**, ihre Nummer erscheint als nicht vorhanden. Die LEDs blinken den Fehlercode binär: rot = 1, gelb = 2, grün = 4, blau = 8. Abhilfe: Taster etwa 3 s drücken und loslassen, oder aus- und einschalten.

|Code|LEDs|Ursache|
|---|---|---|
|1|rot|Kommando an eine gesperrte Karte|
|2|gelb|Rundsendung ohne Freigabe|
|3|rot, gelb|Kommando im falschen Zustand|
|7|rot, gelb, grün|interner Fehler|
|8|blau|unerlaubte Einschaltung|
|9|rot, blau|unerlaubte Wahl|
|10|gelb, blau|unerlaubte Aktivierung oder Deaktivierung|

### Reservierte Kommandos

Nebenstellen behandeln jeden Wert von `00` bis `7F` als Connect, auch die reservierten ab `6F`. Kommt danach kein weiteres Kommando, starten sie nach 2 s neu und sind wieder frei.

## A. Fehlersuche

### Bus aufzeichnen

1. Logikanalysator an GND, SDA und SCL anschließen, am Versorgungsstecker SV9 (Pins 7, 10, 9) oder am Steckverbinder einer Karte. Er muss 5 V vertragen.
2. Abtastrate 1 MHz einstellen. Mehr ist nicht nötig.
3. In PulseView den Decoder "I²C" hinzufügen und SDA und SCL zuordnen. Als `.sr` gespeichert bleiben die Rohdaten erhalten.

Pegelkommandos und Lebenszeichen machen den größten Teil des Verkehrs aus. Ohne sie ist der Verbindungsablauf direkt zu erkennen.

### Typische Anzeichen

|Beobachtung|wahrscheinliche Ursache|
|---|---|
|gelbe LED der Stromversorgungskarte leuchtet dauernd|eine Karte hält SCL fest; Karten einzeln ziehen|
|kein Verkehr, beide Leitungen auf low|Pull-ups fehlen, z. B. ohne Stromversorgungskarte|
|NACK auf jedes Datenbyte|normal, siehe [4.1](#41-aufbau)|
|Nummer antwortet nicht, obwohl die Karte steckt, LEDs blinken gemeinsam|[Fehlerstopp](#fehlerstopp)|
|Status dauernd `00` oder `10`, kein Verkehr zu dieser Karte|[blockierte freie Karte](#freie-karte-wird-durch-steuerkommandos-blockiert) oder absichtlich gesperrt (blaue LED)|
|Status `14`, alle 0,79 s ein `A9` an dieselbe Nummer|Karte hängt nach [gleichzeitigem Trennen](#gleichzeitiges-trennen)|
|Verbindung bricht nach 2 s ab, Nummer 0,8 s ohne Antwort|[Neustart ohne Lebenszeichen](#neustart-ohne-lebenszeichen)|
|`AA` rund 7 s nach `A3`|Fernschreiber ist nicht angelaufen|
|Rundsendung mit Jahr `9C`|Ethernetkarte ohne Netzwerkzeit|

## B. Unterschiede zur Originalspezifikation

Die Originalspezifikation ist `TWICommSpecification.doc` des i-Telex-Projekts, Stand 07.11.2016. Wo die vorhandenen Karten davon abweichen, folgt dieses Dokument den Karten:

|Thema|Originalspezifikation|dieses Dokument|
|---|---|---|
|Lebenszeichen|mindestens alle 2 s|höchstens 0,8 s Abstand, weil Nebenstellen nach 2 s neu starten|
|Antwort auf `A3`|innerhalb von 6 s|`A5` bis 7,5 s, Hellschreiber später|
|Wiederholung der Pegel|nach 1 ms|1 bis 4 ms|
|Antwort auf das Datenbyte|nicht beschrieben|NACK|
|Connect|nicht als Ablauf beschrieben|Statusabfrage und Kommando mit wiederholtem START|
|Status vor `AA`|nicht beschrieben|muss gelesen werden|
|Uhrzeit|angekündigt, nicht beschrieben|[Abschnitt 10](#10-uhrzeit)|

## C. Grundlagen

Dies ist keine offizielle Veröffentlichung des i-Telex-Projekts. Die Angaben beruhen auf der Originalspezifikation, den Schaltplänen, dem Quelltext der Karten (SVN-Stand 582) und dem Verhalten der Karten am Bus.

An echter Hardware bestätigt sind Aufbau, Text und Trennen bei 50 Baud sowie die Uhrzeit. Nur aus Quelltext und Simulation bekannt sind andere Geschwindigkeiten, das "Neue interne Busprotokoll" und die meisten Eigenheiten aus Abschnitt 13. Die Karte "UniversalIF" ist nicht berücksichtigt.

- [i-Telex auf SourceForge](https://sourceforge.net/p/itelex/): Originalspezifikation, Schaltpläne und Quelltext. Für den Bus maßgeblich sind `TxP2-Defs.h` (Kommandos), `BusKomm.c` (Pakete), `TxP2-Endgeraet.c` (Nebenstelle) und `iTelex.c` (Ethernetkarte).
- [Fertige Firmware der Karten](http://www.telexupdate.de/stab_binaries/)
- [TWI Pi-Telex](txDevTWI.md): Karte und Modul, mit denen piTelex an diesem Bus teilnimmt
