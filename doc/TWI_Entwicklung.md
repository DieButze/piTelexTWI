# TWI Pi-Telex weiterentwickeln

Für alle, die an der TWI-Karte oder am TWI-Device arbeiten: Aufbau, Werkzeuge, Prüfungen und die Gründe hinter wichtigen Entscheidungen. Was noch an echter Hardware zu prüfen ist, steht in der [Testliste](TWI_Testliste.md).

## 1. Stand

Firmware 3 läuft auf zwei Karten: auf dem seriellen Teil der i-Telex-Karte "TW39 + Seriell" ab Platine 2.00 und auf dem Arduino Nano v3. Die i-Telex-Karte ist mit piTelex an einer echten Anlage getestet, der Nano bisher nur im Emulator.

## 2. Wo was steht

|Datei|Inhalt|
|---|---|
|[txDevTWI.md](txDevTWI.md)|Übersicht, Einbau, alle Parameter der `telex.json`, Protokoll zwischen Karte und piTelex|
|[TWI_Inbetriebnahme.md](TWI_Inbetriebnahme.md)|Schritt für Schritt auf dem Raspberry Pi|
|[TWI-Karte_Nano.md](TWI-Karte_Nano.md)|Aufbau mit Arduino Nano, Schaltplan|
|[TWI-Karte_Bedienung.md](TWI-Karte_Bedienung.md)|LEDs und Taster|
|[iTelex_TWI_Bus.md](iTelex_TWI_Bus.md)|Spezifikation des Busses|
|`txDevTWI.py`|TWI-Device, das Modul in piTelex|
|`TWI-Karte/firmware/core.c`, `core.h`|Firmware ohne Hardwarebezug: Buszustände, Zeichen, Protokoll zu piTelex|
|`TWI-Karte/firmware/main.c`|Hardware: TWI, UART, Zeitgeber, LEDs, Taster. `NANO` wählt den Arduino Nano|
|`TWI-Karte/firmware/hex/`|fertige Firmware|
|`TWI-Karte/test/`|automatische Prüfungen, siehe unten|
|`TWI-Karte/windows-test/`|Testscripts für die echte Karte, Logdateien im Unterordner `log` (nicht in Git)|
|`TWI-Karte/schaltplan/schaltplan.py`|erzeugt den Schaltplan des Nano|

Geänderte Stellen im übrigen piTelex:

|Datei|Änderung|
|---|---|
|`telex.py`|lädt den Typ `TWI`|
|`txDevITelexCommon.py`|`direct_dial_handler`: Ein Modul darf Durchwahlen annehmen oder abweisen|
|`txDevMCP.py`|`printer_start_timeout`|
|`telex.json`|abgeschalteter Beispielabschnitt `TWI`|

## 3. Regeln

- **Begriffe:** "TWI Pi-Telex" ist das Projekt, "TWI-Device" das Modul in piTelex, "TWI-Karte" die Hardware. Eine Übertragung auf dem Bus heißt **Paket**. "Telegramm" bezeichnet nur das vollständige Schriftstück einer Fernschreibverbindung.
- **Konfiguration:** Jede Einstellung muss in der `telex.json` möglich sein. Die Karte speichert nichts.
- **Zielgruppe:** alle Nutzer einer i-Telex-Anlage, mit allen Schnittstellenkarten und mehreren TWI-Karten nebeneinander.
- **Dateien in `windows-test`:** nur ASCII, keine Umlaute.
- **Version:** `FW_VERSION` in `core.h` erhöhen, sobald sich das Verhalten der Karte ändert.

## 4. Entscheidungen und Gründe

|Entscheidung|Grund|
|---|---|
|Eigener Mikrocontroller statt I²C des Raspberry Pi|Der Bus braucht Master und Slave zugleich, Arbitrierung und genaue Zeiten, siehe [Anforderungen](iTelex_TWI_Bus.md#3-hardware)|
|Zeichen werden in der Karte in Mark und Space zerlegt|Linux hält 20-ms-Schritte nicht zuverlässig ein|
|Karte sperrt sich nach 5 s ohne Lebenszeichen|Fällt piTelex aus, darf keine Nebenstelle hängen bleiben|
|Vor `AA` wird der Status gelesen (ab Firmware 2)|Steuerkommandos an eine freie Karte blockieren sie dauerhaft|
|Rufe an andere Leitungskarten werden mit `na` abgewiesen|Leitungskarten erwarten nach `A3` Wählziffern, und die TWI-Karte kann auf dem Bus keine senden. Außerdem käme ein Anruf von außen sonst über eine zweite Leitung wieder hinaus. Eine Erweiterung bräuchte neue Firmware und einen eigenen Parameter, ab Werk aus.|
|LEDs wie TW39 und ED1000|einheitliche Bedienung der Anlage|
|`printer_start_timeout` 15 s|Nebenstellen melden sich erst nach bis zu 7,5 s, Hellschreiber noch später|
|Nano: Diode in der +5-V-Leitung|Sonst speist der Raspberry Pi über USB die ausgeschaltete Anlage|
|Nano: Watchdog startet nur die Firmware neu|Ältere Bootloader bleiben nach einem Watchdog-Reset hängen|
|`V` nach jeder Meldung `r`|Der Nano startet beim Öffnen des USB-Anschlusses neu und verpasst die erste Abfrage|

## 5. Werkzeuge

### Linux

    sudo apt install gcc gcc-avr avr-libc binutils-avr make python3-serial

### Windows

Ohne Installation, alles in eigene Ordner entpackbar:

|Werkzeug|Zweck|
|---|---|
|Python 3 mit `pyserial` und `ziglang` (`py -m pip install pyserial ziglang`)|Tests; ziglang bringt den C-Compiler mit|
|avr-gcc für Windows, verwendet wurde 14.1.0|Firmware übersetzen|
|Node.js mit `npm install avr8js`|Emulator|

Ohne `make` übersetzt man in `TWI-Karte/firmware` mit den Aufrufen aus dem Makefile. Mit avr-gcc 14.1.0 entstehen genau die mitgelieferten hex-Dateien, andere Versionen liefern abweichende, aber gleichwertige.

## 6. Prüfungen

### Simulation

Die echte `core.c` und das echte TWI-Device laufen gegen nachgebildete Nebenstellen. In `TWI-Karte/test`:

    python3 -m unittest -v

Unter Windows vorher den Compiler wählen (PowerShell):

    $env:CC = "py -m ziglang cc"
    py -m unittest -v

|Datei|prüft|
|---|---|
|`test_twi.py`|Rufe, Fehlerfälle, Geschwindigkeiten, LEDs, Taster, Uhrzeit|
|`test_network.py`|ganze Kette vom i-Telex-Netzwerk bis zum Fernschreiber, auch Test 4; nur lokale Ports|
|`test_windows_scripts.py`|Testscripts 1 bis 3|

`bench.py` enthält die Nebenstellen, `hal_sim.c` ersetzt `main.c`. Die beiden letzten Dateien laufen in Echtzeit und dauern zusammen einige Minuten. Einzelne Tests lassen sich nebeneinander starten, z. B. `python3 -m unittest test_twi.Button`.

### Emulator

Prüft die fertigen hex-Dateien samt `main.c`: Baudrate, Bustakt, LEDs, Taster, Rufe in beide Richtungen, 50 Baud, Watchdog. In `TWI-Karte/test/emulator`:

    npm install avr8js
    node emulator.js ../../firmware/hex/TWI-Karte_nano.hex 16000000
    node emulator.js ../../firmware/hex/TWI-Karte_m328p_v2.hex 6144000

`-v` zeigt alle Ereignisse. Nicht erfasst werden Kollisionen auf dem Bus, Taktdehnung, Bootloader und USB.

### Vor einer neuen Firmware

1. Beide hex-Dateien neu übersetzen, ohne Warnungen.
2. Simulation und Emulator für beide Dateien.
3. Testscripts 1 bis 3 an der echten Karte, dann die [Tests mit piTelex](TWI_Inbetriebnahme.md#8-testen).
4. Teststand in [TWI_Testliste.md](TWI_Testliste.md) und [txDevTWI.md](txDevTWI.md) nachtragen.

## 7. Fehlersuche an der Anlage

- Fehlerprotokoll von piTelex mit `--errorlog-level DEBUG`: zeigt jede Zeile zwischen Karte und piTelex (`to card`, `from card`).
- Logdateien der Testscripts: dieselben Zeilen mit Erklärung.
- Logikanalysator am Bus: [Anleitung und typische Anzeichen](iTelex_TWI_Bus.md#a-fehlersuche).

Protokolle können IP-Adressen und geschriebenen Text enthalten, vor dem Weitergeben durchsehen.

## 8. Bekannte Einschränkungen

- piTelex kennt je Programm nur eine Verbindung. Mehrere Leitungen brauchen je eine TWI-Karte und ein eigenes piTelex.
- Verbundene Nebenstellen müssen dieselbe Geschwindigkeit haben, der Bus wandelt nicht um. Zwischen Nebenstelle und Netz spielt sie keine Rolle.
- Ein Fehler in der Konfigurationsdatei führt mit `commentjson` zu einer langen Fehlermeldung. Die Ursache steht darin bei `Unexpected token ... at line ...`.
- Weist piTelex einen Ruf wegen einer bestehenden Verbindung mit `occ` ab, kann die Meldung beim Anrufer verloren gehen, weil die Verbindung sofort geschlossen wird. Das betrifft piTelex allgemein.
- Die Anleitung zum Autostart geht vom Benutzer `pi` aus. Bei einem anderen Namen `User=` und alle Pfade anpassen.
