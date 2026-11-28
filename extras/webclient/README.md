# Longmynd-Webclient V54.1

Der Webclient zeigt beide DATV-Empfänger im Browser. Er verwendet das Mobil-Relay auf Port 8090 und kann das RTL-Lokalspektrum auf Port 8096 anzeigen. Für die Browserstreams benötigt er FFmpeg.

Auf dem Pi zuerst [Longmynd Dual und das Relay](../../docs/INSTALLATION-DE.md) einrichten. Für die gemeinsame Scan-Steuerung die aktuelle `extras/mobile/relay.py` verwenden. Danach als normaler Benutzer in diesem Ordner ausführen.

```sh
sudo apt install ffmpeg
python3 longmynd-browser-dual-test.py --help
python3 longmynd-browser-dual-test.py --init-admin MEIN_RUFZEICHEN
python3 longmynd-browser-dual-test.py --bind 127.0.0.1 --auto-scan
```

Der Webclient ist dann auf dem Pi unter `http://127.0.0.1:8092/` erreichbar. Für den Betrieb im LAN die gewünschte Bind-Adresse gezielt konfigurieren. Die Datenbank `longmynd-users.sqlite3` entsteht beim Einrichten des ersten Kontos neben dem Skript.

Bei einer vorhandenen Installation zeigen `systemctl cat longmynd-web.service` und `systemctl cat longmynd-mobile.service` die verwendeten Dateien und Startoptionen. Vor der Übernahme die dort eingestellten Zielpfade prüfen und die bisherigen Dateien sichern. Die aktuellen Web- und Relay-Dateien enthalten die Änderungen bereits. Die Skripte in `updates/` dienen der gezielten Aktualisierung älterer Installationen.
