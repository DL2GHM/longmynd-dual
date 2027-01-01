# Raspberry Pi für Longmynd Dual einrichten

Ausgangspunkt ist Raspberry Pi OS Lite 64 Bit (Debian 13), ein Benutzer mit sudo-Rechten und Internetzugang für Git und APT. Der MiniTiouner Pro benötigt zwei getrennte FT2232H-Module mit eindeutigen Seriennummern. Die LNB-Versorgung muss zur Hardware passen. Das Skript schaltet sie nicht ein.

## 1. Quellen holen und USB-Module prüfen

```sh
sudo apt update
sudo apt install -y git python3
git clone --recurse-submodules https://github.com/DL2GHM/longmynd-dual.git
cd longmynd-dual
python3 packaging/setup-pi.py --list-usb
```

Der MASTER übernimmt I²C-Steuerung und einen Transportstrom. AUX liefert den zweiten Transportstrom. Die Nummer der USB-Buchse und die Bezeichnungen TS1 oder TS2 reichen zur Zuordnung nicht aus. Bei Unklarheit die Platinenunterlagen prüfen und die Seriennummer des bekannten Steuermoduls einzeln auslesen. Beide Module vor der Installation wieder anschließen.

## 2. Erstinstallation für das Heimnetz

Im folgenden Befehl die beiden Platzhalter für die Seriennummern und den Namen des Webkontos ersetzen. Als normaler Benutzer starten. Der Installer verwendet sudo für Systemänderungen.

```sh
python3 packaging/setup-pi.py --master MASTER_SERIAL --aux AUX_SERIAL --admin MEIN_RUFZEICHEN
```

Der Installer baut den Empfänger und den AV1-Helfer auf dem Pi. Er richtet Longmynd Dual, OpenTuner-Bridge, Mobil-Relay und Webclient als Dienste mit Autostart ein. Ein vorhandener Einkanal-Dienst `longmynd.service` wird beim Start von Longmynd Dual deaktiviert. Auf einem Pi mit individuell angepassten Diensten zuerst die [Update-Hinweise](UPDATE-54.4.md) lesen.

Das Programm fragt zweimal nach dem Passwort für das Webkonto (8 bis 128 Zeichen). Die Eingabe bleibt unsichtbar. Die Kontodaten liegen in `/var/lib/longmynd-web/users.sqlite3`. Der Webclient lauscht auf allen IPv4-Schnittstellen. Nur in einem vertrauenswürdigen LAN oder VPN einsetzen.

## 3. Empfang prüfen

```sh
python3 packaging/setup-pi.py --status
hostname -I
```

Im Browser `http://PI-IP:8092/` öffnen. Die App verbindet sich mit `http://PI-IP:8090/`. In OpenTuner den UDP-Basisport 9900 einstellen. Details enthält die [Portübersicht](INSTALLATION-DE.md).

Beide RX sollten online sein. Für den Empfang zusätzlich den Lock, die MER und die Dienstkennung prüfen. Bei einem Fehler helfen die letzten Protokollzeilen.

```sh
sudo journalctl -b -u longmynd-dual -u longmynd-mobile -u longmynd-web -u longmynd-ot-dual -n 40 --no-pager
```

Das [optionale lokale Spektrum](../extras/lokalspektrum) auf Port 8096 benötigt einen eigenen RTL-SDR. Das [BATC-Update](UPDATE-BATC.md) lässt sich unabhängig vom Empfänger installieren. Für den Einzelaufbau des Empfängers kann man weiterhin den bisherigen Installer erzeugen.

```sh
python3 packaging/build-release.py --output ../longmynd-installers
bash ../longmynd-installers/longmynd-dual-0.1.0-beta.1.run --list-usb
```
