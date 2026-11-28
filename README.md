# Longmynd Dual für MiniTiouner Pro

Zwei unabhängig abstimmbare DATV-Empfänger für QO-100 auf einem Raspberry Pi. Der Aufbau wurde bei DL2GHM auf einem Pi 4 mit Debian 13 (64 Bit), MiniTiouner Pro, Serit FTS-4334L-V und zwei FT2232H-Modulen erprobt.

| Komponente | Stand | Anschluss |
| --- | --- | --- |
| Longmynd Dual | 0.1.0-beta.1 | TCP 8080 und 8081 |
| [OpenTuner-Bridge](extras/ot-dual) | 0.1.0-beta.4 | UDP-Basisport 9900 |
| [Mobil-Relay](extras/mobile/README-PI.md) | Beta 2 mit gemeinsamer Scan-Steuerung | HTTP 8090 |
| [RTL-Lokalspektrum](extras/lokalspektrum) | Automatischer Bakenabgleich | HTTP 8096 |
| [Webclient](extras/webclient) | V54.1 mit MPEG‑2 und Hintergrundscan | HTTP 8092 |
| [Longmynd Mobil](android) | 0.1.0-beta.51 | Verbindung zum Mobil-Relay |

Der [Einstieg aus dem GitHub-Quellcode](docs/GITHUB-START.md) führt durch Build und Installation. Die [Installationsanleitung](docs/INSTALLATION-DE.md) erklärt USB-Zuordnung und Dienste im Detail. Die [Änderungen vom 28. November 2026](docs/RELEASE-2026-11-28.md) beschreiben die Neuerungen und ihren Teststand.

## Herkunft und Lizenz

Longmynd Dual ist eine Community-Erweiterung des [Originalprojekts Longmynd von Phil Crump und den Mitwirkenden](https://github.com/philcrump/longmynd). Die [Originalbeschreibung](docs/Longmynd-Dual-Original-README.md) enthält die ursprünglichen Build- und Testdetails. Die eigenen Erweiterungen stehen unter [GPL-3.0-or-later](LICENSE). Die Lizenzhinweise der Fremdkomponenten bleiben erhalten.
