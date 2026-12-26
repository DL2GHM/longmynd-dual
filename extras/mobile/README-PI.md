# Mobil-Relay für Longmynd Dual

Der Dienst liefert zwei Transportströme, Status und Abstimmung auf Port 8090. Die Software meldet weiterhin `0.1.0-beta.2`. Der Quellstand zu Web V54.4 enthält die gemeinsame Scan-Steuerung, die Stummschaltung bei automatischer Bakenwahl und die AV1-Erkennung. Der Installer baut den AV1-Helfer mit den FFmpeg-Bibliotheken des Pi und prüft ihn vor dem Dienstwechsel.

Longmynd Dual muss bereits laufen. Für eine [Neuinstallation](../../docs/GITHUB-START.md) gibt es ein gemeinsames Skript. Für das Relay allein aus dem Stammverzeichnis des Projekts ausführen.

```sh
python3 extras/mobile/install_mobile.py --dry-run
python3 extras/mobile/install_mobile.py
systemctl is-active longmynd-mobile
curl -fsS http://127.0.0.1:8090/api/status
```

Der Probelauf prüft Konfiguration und Dateisummen. Die eigentliche Installation braucht APT und sudo. Bei `--skip-deps` müssen Python 3, aiohttp, websockets, ein C-Compiler, pkg-config und die Entwicklungspakete für libavformat, libavcodec und libavutil schon installiert sein.

Die Rohstreams liegen unter `/live/0.ts` und `/live/1.ts`. Die Statusdaten enthalten pro Empfänger unter anderem `online`, `locked`, `video_codec` und `auto_beacon_mute`. Bei fehlendem Lock kann der Codec unbekannt sein. Diese Steuerschnittstelle nur im eigenen LAN oder VPN verwenden.

Die Android-Quellen im [Android-Ordner](../../android) sind maßgeblich für den App-Build. Der Unterordner `app` hier stammt aus dem älteren Relay-Paket.
