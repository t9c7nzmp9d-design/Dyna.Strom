# Dyna.Strom

Strompreise für heute und morgen in 15-Minuten-Auflösung, als Endpreis für Haushalte: Börsenpreis plus Netzentgelt, Konzessionsabgabe, Umlagen, Stromsteuer, Aufschlag des Anbieters und Mehrwertsteuer.

Voreingestellt sind Tibber Smart Dynamic und EAM Netz (Dautphetal). Andere Werte lassen sich in der Web-App eintragen.

## So funktioniert es

| Teil | Aufgabe |
|---|---|
| `.github/workflows/strompreis.yml` | Holt mittags mehrmals die Preise, speichert sie und veröffentlicht die Webseite |
| `scripts/strompreis.py` | Preisabruf, Prüfung, Berechnung und Chart als PNG |
| `web/` | Web-App (reines HTML und JavaScript, kein Build) |
| `web/data/prices.json` | Aktuelle Börsenpreise |
| `web/data/tarife.json` | Tarife und Abgaben mit Gültigkeitszeitraum |

Die Börsenpreise für den Folgetag erscheinen meist zwischen 13 und 14 Uhr. GitHub startet geplante Läufe manchmal verspätet oder gar nicht. Fehlt ein Tag, lädt die Web-App ihn deshalb direkt bei Energy-Charts nach.

## Einrichtung

Unter **Settings → Pages → Build and deployment** als Source **GitHub Actions** wählen. Danach unter **Actions** den Workflow einmal mit **Run workflow** starten.

## Berechnung

```
Endpreis = (Börse + Netzentgelt + Konzessionsabgabe + Umlagen + Stromsteuer) × 1,19 + Aufschlag (brutto)
```

| ct/kWh netto | 2026 | 2027 | Quelle |
|---|---:|---:|---|
| Netzentgelt EAM Netz | 5,48 | 5,45 | [Preisblätter EAM Netz](https://www.eam-netz.de/ueber-uns/netzinformationen/netzentgelte/netzentgelte-strom/) |
| Konzessionsabgabe Dautphetal | 1,32 | 1,32 | [EAM Netz, Stand 2025](https://www.eam-netz.de/fileadmin/user_upload/Ueber_Uns/Netzinformation/Netzentgelte/strom/2024-11-26_KA-Saetze_je_Kommune_EAM_Netz_2025.pdf) |
| KWKG-Umlage | 0,446 | 0,451 | [IHK Schwaben](https://www.ihk.de/schwaben/produktmarken/energie/aktuelles-zum-thema-energie/strompreise-2027-steuern-abgaben-und-umlage-7221974) |
| Offshore-Netzumlage | 0,941 | 1,143 | wie oben |
| Aufschlag für besondere Netznutzung | 1,559 | 2,027 | wie oben |
| Stromsteuer | 2,05 | 0,10 | [Bundesregierung](https://www.bundesregierung.de/breg-de/aktuelles/stromsteuer-spritpreisdeckel-2461514) |
| **Fester Anteil brutto, mit 2,15 ct Aufschlag** | **16,19** | **14,63** | |

Der Aufschlag von [Tibber](https://support.tibber.com/hc/de/articles/48145998610321-Tibber-Grund-und-Arbeitspreis-erkl%C3%A4rt) (2,15 ct/kWh) ist als Bruttowert angesetzt. Monatliche Grundpreise sind nicht enthalten.

**Einmal im Jahr:** Im Dezember in `web/data/tarife.json` einen Zeitraum für das neue Jahr ergänzen. Fehlt er, zeigt die App eine Meldung statt falscher Preise.

## Lokal ausführen

```bash
python scripts/strompreis.py abruf
python -m http.server -d web        # http://localhost:8000
pip install matplotlib && python scripts/strompreis.py chart -o strompreis.png
python -m unittest discover -s tests
```

## Daten

Bundesnetzagentur | SMARD.de über [Energy-Charts](https://www.energy-charts.info) (Fraunhofer ISE), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.de). Endpreise selbst berechnet, alle Angaben ohne Gewähr.
