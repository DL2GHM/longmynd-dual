# Longmynd Dual für MiniTiouner Pro

Zwei unabhängig abstimmbare DATV-Empfänger für QO-100 auf einem Raspberry Pi. Der Aufbau wurde bei DL2GHM auf einem Pi 4 mit Debian 13 (64 Bit), MiniTiouner Pro, Serit FTS-4334L-V und zwei FT2232H-Modulen erprobt.

| Komponente | Stand | Anschluss |
| --- | --- | --- |
| Longmynd Dual | 0.1.0-beta.1 | TCP 8080 und 8081 |
| [OpenTuner-Bridge](extras/ot-dual) | 0.1.0-beta.4 | UDP-Basisport 9900 |
| [Mobil-Relay](extras/mobile/README-PI.md) | Beta 2 mit gemeinsamer Scan-Steuerung und AV1 | HTTP 8090 |
| [RTL-Lokalspektrum](extras/lokalspektrum) | BATC-Raster und automatischer Bakenabgleich | HTTP 8096 |
| [Webclient](extras/webclient) | V54.4 mit AV1, H.266 und Hintergrundscan | HTTP 8092 |
| [Longmynd Mobil](android) | 0.1.0-beta.58 (Quellcode) | Verbindung zum Mobil-Relay |

## Installation und Aktualisierung

**[Lokalspektrum für OpenReceiver aktualisieren](docs/UPDATE-BATC.md)** – auch auf einem separaten Raspberry Pi ohne Webclient. Bestehende Android-Installationen können ihre bisherige Adresse behalten.

Der [Schnellstart für Raspberry Pi OS](docs/GITHUB-START.md) zeigt, wie man MASTER und AUX zuordnet und die Dienste einrichtet. Für bestehende Anlagen gibt es [Hinweise zum Update auf V54.4](docs/UPDATE-54.4.md). Der [Aufbau mit OpenTuner](docs/INSTALLATION-DE.md) beschreibt die Kanal- und Portbelegung.

[Longmynd Mobil Beta 58](android/README.md) richtet die Rahmen von RX, Spektrum und Chat bündig aus. Die automatische Anzeigehöhe des lokalen Spektrums aus Beta 57 bleibt erhalten. Die Paketkennung unterscheidet sich von Beta 52.

Der Hauptzweig enthält den Quellstand vom 1. Januar 2027. Die [November-Pakete](docs/RELEASE-2026-11-28.md) bleiben als frühere Version verfügbar. Die Versionsnummern von Empfänger, Relay, Android und Webclient sind unabhängig voneinander.

Die Dienste sind für ein vertrauenswürdiges Heimnetz oder VPN vorgesehen. Insbesondere die Empfängersteuerung und das Mobil-Relay haben keine eigene Anmeldung. Keine Portfreigaben ins Internet einrichten.

## Herkunft und Lizenz

Longmynd Dual ist eine Community-Erweiterung des [Originalprojekts Longmynd von Phil Crump und den Mitwirkenden](https://github.com/philcrump/longmynd). Die [Originalbeschreibung](docs/Longmynd-Dual-Original-README.md) enthält die ursprünglichen Build- und Testdetails. Die eigenen Erweiterungen stehen unter [GPL-3.0-or-later](LICENSE). Die Lizenzhinweise der Fremdkomponenten bleiben erhalten.
