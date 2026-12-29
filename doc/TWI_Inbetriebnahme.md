# TWI Pi-Telex Schritt für Schritt in Betrieb nehmen

Diese Anleitung führt vom leeren Raspberry Pi bis zum ersten Fernschreiben über piTelex. Alle Einstellungen im Einzelnen: [txDevTWI.md](txDevTWI.md)

**Stand: Testversion.** piTelex und die TWI-Karte mit Firmware 3 wurden am 29.12.2026 nach dieser Anleitung an einer echten Anlage in Betrieb genommen und erfolgreich getestet (USB-RS232-Adapter, 50 Baud). Der Ersatz der Ethernetkarte (Schritt 10) ist noch nicht erprobt.

Beispielwerte, bitte an die eigene Anlage anpassen:

|Wert|Beispiel|
|---|---|
|Nummer der vorhandenen Ethernetkarte|0|
|Nummer der TWI-Karte|9 (muss auf dem Bus frei sein)|
|Nebenstelle mit Fernschreiber|44|
|Benutzer auf dem Raspberry Pi|`pi`|

Die Ethernetkarte bleibt während der Tests eingebaut und in Betrieb. Erst in Schritt 10 übernimmt piTelex ihre Aufgabe.

## 1. Benötigte Teile

- Raspberry Pi Zero 2 W mit Netzteil und microSD-Karte (ab 8 GB)
- TWI-Karte mit Firmware 3 ([Firmware einspielen](txDevTWI.md#1-firmware-einspielen))
- USB-RS232-Adapter und Nullmodem-Kabel, dazu ein Adapter von Micro-USB auf USB-A (OTG)
- PC im selben Netzwerk

Wer die i-Telex-Karte nicht besitzt, kann einen Arduino Nano v3 verwenden: [Aufbau mit Schaltplan](TWI-Karte_Nano.md). RS232-Adapter und Nullmodem-Kabel entfallen dann.

Der USB-Adapter ist für den Anfang am einfachsten, weil die Karte unverändert bleibt. Auf den direkten Anschluss am GPIO lässt sich später umstellen, siehe [Verbindung zum Raspberry Pi](txDevTWI.md#2-verbindung-zum-raspberry-pi).

## 2. SD-Karte vorbereiten

1. [Raspberry Pi Imager](https://www.raspberrypi.com/software/) auf dem PC installieren und starten.
2. Als Gerät "Raspberry Pi Zero 2 W" wählen, als System **Raspberry Pi OS Lite (64-bit)**.
3. In den Anpassungen eintragen: Hostname `pitelex`, Benutzer `pi` mit eigenem Passwort, WLAN-Name und WLAN-Passwort (der Zero 2 W kann nur 2,4 GHz), Zeitzone, **SSH einschalten**.
4. Karte schreiben, in den Raspberry Pi stecken und ihn einschalten. Der erste Start dauert einige Minuten.

## 3. Anmelden und Pakete installieren

In der Eingabeaufforderung des PCs:

    ssh pi@pitelex.local

Wird der Name nicht gefunden, die IP-Adresse aus dem Router verwenden. Dann auf dem Raspberry Pi:

    sudo apt update
    sudo apt full-upgrade -y
    sudo apt install -y git python3-serial python3-commentjson

Prüfen, es darf keine Fehlermeldung erscheinen:

    python3 -c "import serial, commentjson"

## 4. piTelex herunterladen

    cd ~
    git clone https://github.com/DieButze/piTelexTWI.git piTelex

## 5. TWI-Karte anschließen

1. Anlage und Raspberry Pi ausschalten.
2. TWI-Karte einstecken, Nullmodem-Kabel zwischen Karte und USB-Adapter stecken, den Adapter an die Buchse **USB** des Raspberry Pi (nicht `PWR IN`).
3. Beides einschalten. Die Karte zeigt den Lampentest, danach leuchtet **Rot** dauernd: Sie wartet auf piTelex.
4. Namen des Adapters anzeigen:

       ls -l /dev/serial/by-id/

   Der Name bleibt gleich, auch wenn weitere Adapter angeschlossen werden. Gibt es das Verzeichnis nicht, wurde der Adapter nicht erkannt.

## 6. Konfiguration anlegen

Die Konfiguration liegt außerhalb des Programmordners, damit Updates sie nicht überschreiben:

    nano ~/telex-twi.json

Inhalt einfügen und `portname`, `number` und `main_extensions` anpassen:

```
{
  # So viele Sekunden darf ein Fernschreiber zum Anlaufen brauchen
  "printer_start_timeout": 15,
  "continue_with_no_printer": false,

  "devices": {
    "TWI": {
      "type": "TWI",
      "enable": true,
      "portname": "/dev/ttyUSB0",    # besser: /dev/serial/by-id/... aus Schritt 5
      "number": "9",                 # eigene Nummer der TWI-Karte
      "main_extensions": ["44"]      # Hauptanschluss
    },
    "i-Telex": {
      "type": "i-Telex",
      "enable": true,
      "port": 2342,
      "tns_dynip_number": 0,         # 0: nicht beim Teilnehmerserver anmelden
      "tns_pin": 0
    }
  }
}
```

Speichern mit Strg+O und Enter, beenden mit Strg+X. Weitere Parameter zeigt `doc/examples/telex_Example_TWI.json`.

## 7. Erster Start

    cd ~/piTelex
    python3 telex.py --noscreen -c ~/telex-twi.json --errorlog-level DEBUG

**Rot muss nach wenigen Sekunden ausgehen.** In einem zweiten Fenster (wieder `ssh pi@pitelex.local`) das Protokoll mitlesen:

    tail -f ~/piTelex/error_log/piTelex-errors.log

Darin sollten diese Zeilen stehen:

    Port of TWI-Karte opened: ...
    Firmware version of TWI-Karte: 3
    TWI-Karte ready, extension 9

`Invalid own number, ignored: 0` ist hier normal, weil noch keine i-Telex-Nummer eingetragen ist. Strg+C beendet piTelex, danach leuchtet nach 5 Sekunden wieder Rot.

## 8. Testen

Die Reihenfolge einhalten: Jeder Test setzt den vorigen voraus.

|Nr.|Test|Erwartung|
|---|---|---|
|1|Taster kurz drücken, dann noch einmal|Blau an, dann aus|
|2|Taster mindestens 0,8 s drücken|Der Fernschreiber druckt IP-Adresse, Datum, Uhrzeit und RY-Zeilen|
|3|Am Fernschreiber `9` wählen, dann `009`|Gelb; nach etwa 2 s druckt er `PITELEX-CLI`. `IP` und Wagenrücklauf eingeben zeigt die Adresse, `EXIT` beendet. Internet ist nicht nötig.|
|4|`9` wählen, dann eine i-Telex-Nummer, die erfahrungsgemäß antwortet|Verbindung wie über die Ethernetkarte. Die Nummer am Stück wählen, nach 2 s Pause wird verbunden.|
|5|Anruf vom PC mit Test 4 (siehe unten), Durchwahl leer|Grün und Rot, dann Grün. Der Fernschreiber druckt Datum, Uhrzeit und den Testtext; Kennung und getippter Text erscheinen am PC.|
|6|Wie 5, Durchwahl `44`|wie 5|
|7|Wie 5, Durchwahl einer freien Nummer|abgewiesen mit `na`|
|8|Karte mit dem Taster sperren, dann wie 5|abgewiesen mit `abs`; danach wieder freigeben|

Test 4 läuft auf dem **PC** und braucht dort nur Python und pyserial (`py -m pip install pyserial`). Im Ordner `TWI-Karte\windows-test` des heruntergeladenen Projekts:

    py test4_anruf_von_aussen.py

Gefragt wird nach der IP-Adresse des Raspberry Pi (`hostname -I` zeigt sie an), dem Port und der Durchwahl. Die Logdatei liegt danach im Unterordner `log`.

Geht etwas schief, helfen `~/piTelex/error_log/piTelex-errors.log` und die Logdatei von Test 4 bei der Fehlersuche. Beide können IP-Adressen und geschriebenen Text enthalten, also vor dem Weitergeben durchsehen.

## 9. Automatisch starten

    sudo nano /etc/systemd/system/pitelex.service

Inhalt:

```
[Unit]
Description=piTelex
Wants=network-online.target
After=network-online.target

[Service]
Type=simple
User=pi
WorkingDirectory=/home/pi/piTelex
ExecStart=/usr/bin/python3 /home/pi/piTelex/telex.py --noscreen -c /home/pi/telex-twi.json
KillSignal=SIGINT
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Einschalten (ein von Hand gestartetes piTelex vorher mit Strg+C beenden):

    sudo systemctl daemon-reload
    sudo systemctl enable --now pitelex

|Befehl|Wirkung|
|---|---|
|`systemctl status pitelex`|läuft es?|
|`sudo systemctl restart pitelex`|neu starten, z. B. nach einer Änderung der Konfiguration|
|`sudo systemctl stop pitelex`|anhalten|
|`sudo shutdown -h now`|vor dem Ausschalten des Raspberry Pi|

## 10. Aufgabe der Ethernetkarte übernehmen

Erst wenn alle Tests bestanden sind. Eine i-Telex-Nummer darf **nie gleichzeitig** von der Ethernetkarte und von piTelex angemeldet werden.

1. Aus der Ethernetkarte notieren: i-Telex-Nummer, Geheimzahl für den Teilnehmerserver, Port, Hauptanschluss und erlaubte Durchwahlen.
2. Anlage ausschalten und die Ethernetkarte herausnehmen.
3. In `~/telex-twi.json` ändern:
   - `"number": "0"`, die bisherige Nummer der Ethernetkarte
   - `main_extensions` und bei Bedarf `direct_dial_allowed`, `extensions` usw.
   - `tns_dynip_number`: eigene i-Telex-Nummer, `tns_pin`: Geheimzahl
   - `port`: der bisherige Port
4. Im Router dem Raspberry Pi eine feste IP-Adresse geben und die Portfreigabe (TCP) von der Ethernetkarte auf den Raspberry Pi umstellen.
5. Anlage einschalten und `sudo systemctl restart pitelex`.
6. Sich von einem anderen Teilnehmer anrufen lassen, einmal ohne und einmal mit Durchwahl.

Zurück geht es jederzeit: piTelex anhalten, TWI-Karte herausnehmen, Ethernetkarte einstecken, Portfreigabe zurückstellen.

## 11. Aktualisieren

    cd ~/piTelex
    git pull
    sudo systemctl restart pitelex

## 12. Wenn etwas nicht klappt

|Beobachtung|Ursache und Abhilfe|
|---|---|
|Rot bleibt an, `Cannot open port of TWI-Karte`|`portname` falsch, Adapter nicht erkannt, oder ein zweites piTelex läuft noch. Bei `Permission denied`: `sudo usermod -aG dialout pi`, dann neu anmelden.|
|Rot bleibt an, Port ist geöffnet, aber keine Firmwareversion|Kein Nullmodem-Kabel (gekreuzt), falsche Buchse oder andere Firmware auf der Karte|
|Rot blinkt kurz, `already in use on the bus`|Die Nummer ist schon vergeben: anderes `number` eintragen|
|Blau leuchtet dauernd|Die Karte ist gesperrt: Taster kurz drücken|
|`error 'Expecting property name ...'` beim Start|`python3-commentjson` fehlt|
|Anderer Fehler in der Konfigurationsdatei|Meist ein fehlendes oder überzähliges Komma in der genannten Zeile|
|`Extension 44 does not answer`|Nebenstelle nicht vorhanden oder Fernschreiber läuft nicht an|
|Lesbarer Anfang, dann falsche Zeichen, oder nur falsche Zeichen|Geschwindigkeit oder Code der Nebenstelle: `baudrate`, `coding`, `extensions`|
|Tests im Heimnetz klappen, Anrufe von außen nicht|Portfreigabe, i-Telex-Nummer oder Geheimzahl prüfen. Manche Internetanschlüsse (DS-Lite) haben keine eigene IPv4-Adresse, dort geht keine Portfreigabe.|
