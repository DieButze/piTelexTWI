# TWI-Karte mit Arduino Nano

Wer die i-Telex-Karte "TW39 + Seriell" nicht besitzt, kann die TWI-Karte mit einem **Arduino Nano v3** aufbauen. Firmware, LEDs, Taster und die Einstellungen in der `telex.json` sind gleich. Verbunden wird der Nano mit dem Raspberry Pi über seinen eigenen USB-Anschluss, RS232-Adapter und Nullmodem-Kabel entfallen.

**Stand: Testversion.** Die Firmware des Nano ist übersetzt und in einem Emulator geprüft, aber noch nicht mit einem echten Nano an einer Anlage. Die Buslogik ist dieselbe wie auf der i-Telex-Karte, die an einer echten Anlage getestet ist.

## 1. Bauteile

|Teil|Wert|
|---|---|
|Arduino Nano v3 oder Nachbau|**ATmega328P, 5 V, 16 MHz**. Nicht geeignet: Ausführungen mit ATmega168, Nano Every, Nano 33, Nano ESP32|
|D1|Schottky-Diode 1N5819 (oder 1N5817, 1N5818)|
|R1, R2, R3 (rot, gelb, grün)|270 Ω|
|R4 (blau)|1,5 kΩ|
|H1 bis H4|LED rot, gelb, grün, blau|
|S1|Taster, Schließer|
|Kabel|USB-**Daten**kabel passend zum Nano, am Zero 2 W dazu ein OTG-Adapter|

Die Vorwiderstände haben dieselben Werte wie auf den anderen i-Telex-Karten. Je nach LED fließen damit etwa 10 mA bei Rot, Gelb und Grün und etwa 1 mA bei Blau. LEDs und Taster dürfen entfallen, die Karte arbeitet auch ohne sie.

## 2. Schaltplan

![Schaltplan](TWI-Karte_Nano_Schaltplan.svg)

|Nano|Verbindung|
|---|---|
|5V|über D1 an +5 V, SV9 Pin 5; der Ring der Diode zeigt zum Nano|
|A4|SDA, SV9 Pin 10|
|A5|SCL, SV9 Pin 9|
|GND|GND, SV9 Pin 7|
|D10|R1, LED rot, GND|
|A1|R2, LED gelb, GND|
|A2|R3, LED grün, GND|
|A3|R4, LED blau, GND|
|A0|Taster nach GND|

SV9 ist der Versorgungsstecker der Busplatine. Die Signale liegen auch an jedem Steckplatz, siehe [Anschlüsse](iTelex_TWI_Bus.md#31-anschlüsse).

- **Achtung, 12 V:** SV9 führt an den Pins 1 bis 4 +12 V. Vor dem Anstecken des Nano messen: Zwischen den Leitungen für +5 V und GND müssen 5 V liegen.
- **D1 ist zwingend nötig.** Ohne sie speist der Raspberry Pi über USB die +5 V der ganzen Anlage, sobald diese ausgeschaltet ist.
- **+5 V der Anlage nicht weglassen.** Nur über USB versorgt, kann ein stromloser Nano SDA und SCL auf low ziehen und den ganzen Bus blockieren, sobald der Raspberry Pi aus ist.
- **Keine Pull-up-Widerstände** an SDA und SCL einbauen, sie sitzen schon auf der Stromversorgungskarte.
- Der Anschluss `VIN` und die übrigen Anschlüsse bleiben frei.
- Die Leitungen zum Bus kurz halten.

## 3. Firmware über USB einspielen

Die Datei ist `TWI-Karte/firmware/hex/TWI-Karte_nano.hex`. Ein Programmiergerät ist nicht nötig. Am besten wird der Nano programmiert, **bevor** er mit dem Bus verbunden ist.

Auf dem Raspberry Pi, mit piTelex im Ordner `~/piTelex`:

    sudo apt install -y avrdude
    sudo systemctl stop pitelex
    ls -l /dev/serial/by-id/
    cd ~/piTelex/TWI-Karte/firmware/hex
    avrdude -c arduino -p m328p -P /dev/ttyUSB0 -b 115200 -U flash:w:TWI-Karte_nano.hex:i

Der zweite Befehl ist nur nötig, wenn piTelex schon automatisch startet. Hängen mehrere Adapter am Raspberry Pi, statt `/dev/ttyUSB0` den Namen aus `/dev/serial/by-id/` verwenden.

Meldet avrdude `not in sync`, hat der Nano den älteren Bootloader. Dann `-b 57600` statt `-b 115200` verwenden.

Am Ende steht `flash verified`. Danach läuft der Lampentest (Rot, Gelb, Grün, Blau) und Rot leuchtet dauernd: Die Karte wartet auf piTelex.

Unter Windows geht es genauso mit dem COM-Port, z. B. `-P COM5`, wenn avrdude installiert ist.

## 4. In Betrieb nehmen

1. Anlage und Raspberry Pi ausschalten, Nano mit dem Bus und per USB mit dem Raspberry Pi verbinden, beides einschalten.
2. In der Konfiguration nur `portname` anpassen, z. B. `"/dev/ttyUSB0"` oder besser den Namen aus `/dev/serial/by-id/`.
3. Weiter mit [Erster Start](TWI_Inbetriebnahme.md#7-erster-start) und den Tests der Anleitung.

Beim Öffnen des USB-Anschlusses startet der Nano neu. Der Lampentest bei jedem Start von piTelex ist deshalb normal, die Karte ist nach wenigen Sekunden bereit. Bedienung: [LEDs und Taster](TWI-Karte_Bedienung.md)

Die Testscripts für Windows laufen ebenfalls, als Anschluss den COM-Port des Nano angeben.

## 5. Wenn etwas nicht klappt

|Beobachtung|Ursache und Abhilfe|
|---|---|
|Kein Eintrag unter `/dev/serial/by-id/`|Ladekabel ohne Datenleitungen, oder am Zero 2 W die falsche Buchse|
|avrdude: `not in sync`|andere Geschwindigkeit (57600 oder 115200), oder piTelex belegt den Anschluss noch|
|avrdude: falsche `signature`|kein ATmega328P. `0x1e9514` ist ein ATmega328 ohne P: mit `-p m328` programmieren|
|Eine LED leuchtet nie, auch nicht beim Lampentest|LED verpolt|
|Rot geht aus, aber kein Anruf kommt zustande|SDA und SCL vertauscht oder GND fehlt|
|Gelbe LED der Stromversorgungskarte leuchtet dauernd|SCL liegt auf low: Verdrahtung prüfen, Nano abziehen|

## 6. Technische Hinweise

- Übersetzen: `make` in `TWI-Karte/firmware` erzeugt beide Dateien. `make flash-nano PORT=/dev/ttyUSB0` schreibt sie auf den Nano.
- Der Unterschied steckt allein in `main.c` (`-DNANO`): Zeitgeber, Baudrate, Pull-ups und Watchdog. `core.c` ist gleich.
- 16 MHz ergeben 38461 statt 38400 Baud (+0,2 %) und 30,3 kHz Bustakt.
- Ältere Bootloader bleiben nach einem Watchdog-Reset hängen. Beim Nano startet der Watchdog deshalb nur die Firmware neu, nicht den ganzen Baustein.
