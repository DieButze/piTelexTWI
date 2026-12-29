# TWI-Karte: LEDs und Taster

Kurzanleitung für die TWI-Karte mit Firmware 3. Einbau und Konfiguration: [txDevTWI.md](txDevTWI.md)

## LEDs

Die Anzeige entspricht den Karten TW39 und ED1000.

|Anzeige|Bedeutung|
|---|---|
|alle aus|bereit|
|**gelb**|Nebenstelle ruft nach außen, von der Wahl bis zum Schluss|
|**grün und rot**|Nebenstelle wird gerufen, ihr Fernschreiber läuft an|
|**grün**|ankommende Verbindung besteht|
|**blau** flackert|Text zum Fernschreiber|
|**grün** flackert bei gelb, **gelb** flackert bei grün|Text vom Fernschreiber|
|**blau** dauernd|gesperrt, durch den Taster oder ein anderes Gerät an piTelex|
|**rot** dauernd|keine Verbindung zu piTelex|
|**rot** blinkt kurz, alle 1,4 s|Nummer ist auf dem Bus schon vergeben|
|rot, gelb, grün, blau nacheinander|Lampentest nach dem Einschalten, 1 s|

Der Lampentest geht in rot dauernd über, bis piTelex die Karte eingerichtet hat.

## Taster

|Druck|Karte ist bereit|Karte ist gesperrt|während einer Verbindung|
|---|---|---|---|
|**kurz**|sperren|freigeben|keine Wirkung|
|**lang** (ab 0,8 s)|Testseite drucken|keine Wirkung|keine Wirkung|

- **Gesperrt** heißt: Die Karte ist für Nebenstellen besetzt, und Anrufe von außen werden abgewiesen (`abs`). Die Sperre gilt, bis der Taster wieder gedrückt oder piTelex neu gestartet wird.
- **Testseite:** IP-Adresse, Datum, Uhrzeit und fünf RY-Zeilen, gedruckt am ersten freien Hauptanschluss (`main_extensions`). Abbrechen lässt sie sich mit der Schlusstaste am Fernschreiber.
- Ohne Verbindung zu piTelex (rot) hat der Taster keine Wirkung.

Andere Funktionen lassen sich in der `telex.json` einstellen:

|Parameter|Standard|
|---|---|
|`button_short`|`"lock"`|
|`button_long`|`"testpage"`|

|Wert|Funktion|
|---|---|
|`"lock"`|sperren und freigeben|
|`"testpage"`|Testseite drucken|
|`"ST"`|Verbindung trennen; bei ankommenden Verbindungen wird der Resttext noch gedruckt|
|`""`|keine Funktion|

Jeder andere Wert wird als piTelex-Befehl gesendet. `"AT"` und `"1T"` sind nicht geeignet, sie sind für direkt angeschlossene Fernschreiber gedacht.
