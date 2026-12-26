# Bestehende Installation auf Web V54.4 aktualisieren

Stand 26. Dezember 2026. Die folgenden Schritte betreffen das Mobil-Relay und den Webclient. Der Empfänger, seine USB-Zuordnung, die OpenTuner-Bridge und das RTL-Spektrum können weiterlaufen. Das Update unterbricht die Wiedergabe kurzzeitig.

## Vorbereitung

In der vorhandenen Git-Arbeitskopie den Stand prüfen. Lokale Änderungen zuerst sichern. Bei einer Installation aus einer ZIP-Datei die neuen Quellen wie im [Schnellstart](GITHUB-START.md) in ein eigenes Verzeichnis klonen und nur die folgenden Update-Schritte anwenden.

```sh
git status --short
git pull --ff-only
git submodule update --init --recursive
systemctl cat longmynd-mobile.service longmynd-web.service
python3 extras/mobile/install_mobile.py --dry-run
```

Die Standardinstallation verwendet `/opt/longmynd-dual/mobile/current/relay.py`. Der Relay-Installer erstellt ein neues Release, sichert die vorhandene Unit und richtet den Dienst auf Port 8090 ein. Bei angepasster Unit die Einstellungen sichern und den Installer vorab prüfen. Wer ein eigenes Startskript verwendet, muss auch das Python-Modul `longmynd_av1.py` und das ausführbare Programm `longmynd-av1-remux` neben `relay.py` installieren.

## Standarddienste aktualisieren

Vorher die Datenbank, beide Dienstdateien und die bisherige Webdatei sichern. Den tatsächlichen Webpfad aus `ExecStart` ablesen. Der Beispielpfad gilt für die neue Standardinstallation und kann bei früheren Installationen abweichen. Den Wert von `WEB` gegebenenfalls anpassen. Bei Fehlern den nächsten Schritt erst nach Klärung ausführen.

```sh
WEB=/opt/longmynd-dual/web/longmynd-browser-dual-test.py
sudo test -f "$WEB" && sudo cp -a "$WEB" "$WEB.bak-$(date +%Y%m%d-%H%M%S)"
sudo apt install -y ffmpeg
python3 extras/mobile/install_mobile.py
sudo test -f "$WEB" && sudo install -m 0644 extras/webclient/longmynd-browser-dual-test.py "$WEB"
sudo systemctl restart longmynd-web.service
python3 packaging/setup-pi.py --status
```

Bei einer individuell installierten Webdatei deren Eigentümer und Berechtigungen beibehalten. Die bestehenden Konten werden weiterverwendet. Den Browser neu laden und beide Empfänger prüfen. Bei Problemen die gesicherte Webdatei und die bisherige Relay-Version samt Unit wiederherstellen.

## Änderungen und Testumfang

- Die Bakenautomatik schaltet beim Rücksprung nur den betreffenden RX stumm. Nach dem Verlust einer Station bleiben die letzten Empfangsbereiche kurz reserviert.
- Der Webclient zeigt den Videocodec an. H.266 und MPEG-2 können über FFmpeg nach H.264 gewandelt werden. Verfügbarkeit und Geschwindigkeit hängen von der installierten FFmpeg-Version und der CPU ab.
- Für AV1 mit und ohne Kennung bereitet das Relay einen MP4-Stream auf. Das Endgerät braucht einen passenden Decoder.
- Der Android-Quellstand Beta 52 ergänzt die Scan- und Tonlogik. Eine neue Android-APK ist nicht Teil dieser Quellaktualisierung.

Geprüft wurden die Python-Syntax, die Codec-Auswahl anhand von Testdaten und die Android-Scanlogik. Der gemeinsame Installer ist noch nicht auf einem frisch eingerichteten Pi mit zwei Empfangskanälen getestet.
