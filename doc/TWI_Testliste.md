# TWI Pi-Telex: Testliste

Was an echter Hardware noch zu prüfen ist, das Wichtigste zuerst. Ergebnis eintragen: Datum und "ok" oder was anders war. Beispielnummern: TWI-Karte 9, Fernschreiber 44.

## Schon geprüft

An einer echten Anlage mit i-Telex-Karte, Firmware 3, USB-RS232-Adapter und 50 Baud, am 28. und 29.12.2026:

- Testscripts 1 bis 3: Rufe in beide Richtungen, vollständiger Zeichensatz, LEDs, Taster, vergebene Nummer, gezogene Nebenstellenkarte
- mit piTelex: die acht Tests der [Inbetriebnahme](TWI_Inbetriebnahme.md#8-testen), also Sperren, Testseite, Befehlszeile `009`, Ruf nach außen, Anruf vom PC mit und ohne Durchwahl, Abweisung mit `na` und `abs`

## Vorbereitung

Der aktuelle Stand liegt im Zweig `twi-pi-telex`. Auf dem Raspberry Pi:

    cd ~/piTelex
    git fetch
    git switch twi-pi-telex
    git pull
    sudo systemctl restart pitelex

Bei allen Tests das Protokoll mitlesen: `tail -f ~/piTelex/error_log/piTelex-errors.log`

## 1. Betrieb mit piTelex

Ethernetkarte bleibt auf 0, ein Fernschreiber genügt.

|Nr.|Test|Erwartung|Ergebnis|
|---|---|---|---|
|1.1|piTelex nach dem Update starten|Protokoll: `Firmware version of TWI-Karte: 3`, `TWI-Karte ready`; Rot geht aus| |
|1.2|Raspberry Pi aus- und einschalten|piTelex startet von selbst, Rot geht aus| |
|1.3|Nach außen rufen, in beide Richtungen schreiben, "Wer da?" senden|Text vollständig, Kennung der Gegenstelle erscheint| |
|1.4|Gegenstelle fragt "Wer da?"|eigene Kennung kommt dort an| |
|1.5|Langen Text empfangen und senden (mehr als 1000 Zeichen)|kein Zeichen fehlt, Blau bzw. Grün flackert| |
|1.6|Eigene Schlusstaste während der Verbindung|beide Seiten trennen, LEDs aus| |
|1.7|Gegenstelle trennt, während noch gedruckt wird|Rest wird gedruckt, dann schaltet der Fernschreiber ab| |
|1.8|Nummer wählen, die besetzt ist oder nicht antwortet|Meldung wird gedruckt, danach wird getrennt| |
|1.9|Unbekannte Nummer wählen|wie 1.8, Karte danach wieder bereit| |
|1.10|Nach `9` nichts wählen, oder während der Wahl Schluss drücken|Verbindung endet, LEDs aus, neuer Ruf möglich| |
|1.11|Lange Nummer langsam wählen|bei Pausen unter 2 s vollständig; sonst `dial_timeout` erhöhen| |
|1.12|Bei bestehender Verbindung mit Test 4 anrufen|abgewiesen mit `occ` oder "Verbindung verloren", bestehende Verbindung ungestört| |
|1.13|Test 4, während der Fernschreiber 44 mit einer anderen Nummer verbunden ist|`occ`| |
|1.14|Taster während einer Verbindung kurz und lang drücken|keine Wirkung| |
|1.15|Testseite mit der Schlusstaste abbrechen|Druck endet, Karte wieder bereit| |

## 2. Störungen

|Nr.|Test|Erwartung|Ergebnis|
|---|---|---|---|
|2.1|`sudo systemctl stop pitelex` während einer Verbindung|nach etwa 5 s getrennt, Rot; Fernschreiber intern weiter benutzbar| |
|2.2|Wieder starten|Rot aus, Rufe möglich| |
|2.3|USB-Adapter abziehen, 10 s warten, wieder einstecken|Rot, danach von selbst bereit. Mit `/dev/ttyUSB0` kann sich der Name ändern, daher `/dev/serial/by-id/` verwenden| |
|2.4|WLAN ausschalten, dann nach außen rufen|Meldung statt Verbindung, danach bereit; Betrieb nach Rückkehr des WLAN| |
|2.5|Anlage aus- und einschalten, Raspberry Pi läuft weiter|Karte wird von selbst wieder bereit| |
|2.6|Nebenstellenkarte während einer piTelex-Verbindung kurz ziehen|Verbindung endet, Nebenstelle danach wieder erreichbar| |

## 3. Ersatz der Ethernetkarte

Schritt 10 der [Inbetriebnahme](TWI_Inbetriebnahme.md#10-aufgabe-der-ethernetkarte-übernehmen). Erst wenn Teil 1 und 2 bestanden sind. Die i-Telex-Nummer nie gleichzeitig an Ethernetkarte und piTelex betreiben.

|Nr.|Test|Erwartung|Ergebnis|
|---|---|---|---|
|3.1|Mit eigener Nummer und Geheimzahl starten, `--errorlog-level DEBUG`|Protokoll: `TNS update successful` und `connection test successful`. Schlägt nur der Verbindungstest fehl, unterstützt der Router womöglich keine Anrufe an die eigene Adresse; dann zählt 3.2| |
|3.2|Anruf eines anderen Teilnehmers ohne Durchwahl|Hauptanschluss läuft an, Datum und Text vollständig| |
|3.3|Anruf mit Durchwahl 44|richtiger Fernschreiber| |
|3.4|Anruf mit nicht erlaubter Durchwahl (`direct_dial_allowed`)|`na`| |
|3.5|`direct_dial_map` und `direct_dial_fallback` einstellen, anrufen|Umsetzung wirkt; besetzte Durchwahl landet am Hauptanschluss| |
|3.6|Mehrere `main_extensions`, `rotate` und `first`|reihum bzw. immer der erste freie| |
|3.7|Andere Leitungskarte der Anlage benutzen|unverändert erreichbar| |
|3.8|`"send_time": true`|Uhrzeit der anderen Karten stimmt. Erst ohne Ethernetkarte testen, sie sendet selbst die Zeit| |
|3.9|Neue öffentliche IP-Adresse (Router neu verbinden)|spätestens nach etwa einer Stunde wieder erreichbar| |
|3.10|Eine Woche Dauerbetrieb|keine Fehler im Protokoll, keine hängende Nebenstelle| |

## 4. Arduino Nano

Aufbau und Schaltplan: [TWI-Karte_Nano.md](TWI-Karte_Nano.md). Reihenfolge einhalten.

|Nr.|Test|Erwartung|Ergebnis|
|---|---|---|---|
|4.1|Vor dem Anstecken messen: +5-V-Leitung gegen GND|5 V, nicht 12 V| |
|4.2|Firmware über USB aufspielen, notieren ob mit 115200 oder 57600 Baud|`flash verified`, Lampentest, dann Rot| |
|4.3|LEDs im Lampentest|Rot, Gelb, Grün, Blau in dieser Reihenfolge, etwa gleich hell| |
|4.4|Nur USB verbunden, Anlage **aus**, Nano am Bus: +5 V der Anlage messen|nahe 0 V, die Diode sperrt| |
|4.5|Anlage an, USB abgezogen|Rot am Nano, interne Rufe zwischen anderen Nebenstellen ungestört| |
|4.6|Spannung am Anschluss `5V` des Nano, nur vom Bus versorgt|mindestens 4,5 V| |
|4.7|Testscripts 1 bis 3 unter Windows|wie bei der i-Telex-Karte| |
|4.8|Mit piTelex: Teil 1 und 2 dieser Liste|gleich; Lampentest bei jedem Start von piTelex| |
|4.9|Mehrere Tage Dauerbetrieb|keine Fehler im Protokoll| |

## 5. Mehrere Verbindungen gleichzeitig

Braucht drei bis vier Fernschreiber.

|Nr.|Test|Erwartung|Ergebnis|
|---|---|---|---|
|5.1|11 mit 12 verbinden, gleichzeitig 44 über die TWI-Karte nach außen|beide Texte fehlerfrei| |
|5.2|Zwei Nebenstellen wählen die TWI-Karte kurz nacheinander|zweite erhält "besetzt"| |
|5.3|Nebenstelle wählt die TWI-Karte im selben Moment wie ein Anruf von außen|eine Verbindung kommt zustande, nichts hängt| |
|5.4|Zwei TWI-Karten mit je einem piTelex|beide unabhängig nutzbar| |

## 6. Andere Ausstattungen

Nur nötig, wenn die Hardware vorhanden ist. Bisher nur simuliert.

|Nr.|Test|Erwartung|Ergebnis|
|---|---|---|---|
|6.1|Anschluss über GPIO; **vorher** am Spannungsteiler messen|höchstens 3,3 V, danach Betrieb wie über USB| |
|6.2|Nebenstelle mit 45,45, 75 oder 100 Baud über `extensions`|Text fehlerfrei, 50-Baud-Nebenstellen unverändert| |
|6.3|US-Code (`"coding": 1`), kyrillisch (`"coding": 2`)|Sonderzeichen richtig| |
|6.4|Hellschreiber oder langsam anlaufende Maschine als Ziel|läuft innerhalb von `printer_start_timeout` an| |
|6.5|`"new_handshake": true`, alle Karten mit passender Firmware|Rufe in beide Richtungen| |
|6.6|Weitere Kartentypen: TW39, V.21, SeriellUndSpeicher|Rufe in beide Richtungen| |

## Wenn ein Test fehlschlägt

Uhrzeit und Testnummer notieren und sichern: `error_log/piTelex-errors.log`, die Logdatei des Testscripts und, wenn möglich, eine [Aufzeichnung des Busses](iTelex_TWI_Bus.md#bus-aufzeichnen). Darin können IP-Adressen und geschriebener Text stehen, vor dem Weitergeben durchsehen.
