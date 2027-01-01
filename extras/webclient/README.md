# Longmynd-Webclient V54.4

Der Webclient zeigt zwei DATV-Empfänger im Browser. Er verwendet das [Mobil-Relay](../mobile/README-PI.md) auf Port 8090 und optional das [RTL-Lokalspektrum](../lokalspektrum) auf Port 8096. Für H.266 werden ein VVC-Decoder und ein H.264-Encoder in FFmpeg benötigt. Das Relay bereitet AV1 für die Wiedergabe als fragmentiertes MP4 auf.

## Lokaler Probelauf

Nach der Installation des Empfängers und des Relays in diesem Ordner als normaler Benutzer ausführen. Für das erste Konto einen eigenen Benutzernamen verwenden.

```sh
sudo apt install ffmpeg
python3 longmynd-browser-dual-test.py --init-admin MEIN_RUFZEICHEN
python3 longmynd-browser-dual-test.py --bind 127.0.0.1 --auto-scan
```

Die lokale Seite ist unter `http://127.0.0.1:8092/` erreichbar. Der [Pi-Schnellstart](../../docs/GITHUB-START.md) richtet den LAN-Betrieb mit Anmeldung für die Steuerung ein. Das optionale Argument `--home-chef-net` gibt dem angegebenen privaten Netzwerk Administratorrechte ohne Passwort. Es ist standardmäßig ausgeschaltet. Mit `--home-admin` lässt sich dafür ein eigenes vorhandenes Administratorkonto angeben.

Bei einem [Update](../../docs/UPDATE-54.4.md) den bisherigen Datenbankpfad und die Startoptionen beibehalten. Die älteren Einzelpatches im Ordner `updates/` sind für diesen Quellstand bereits berücksichtigt.

## Lokales Spektrum

Der Webclient fragt beim RTL-Dienst `?scale=batc` ab. Er rechnet nur Antworten mit der Kennung `batc-v1` für die bisherige Anzeige um. Ältere Spektrumdienste und die externe BATC-Quelle bleiben nutzbar. [Update und Live-Test](../../docs/UPDATE-BATC.md).

Die lokale Kurve nutzt einen oberen Rand von 7 Pixeln und eine Reserve von 0,5 dB über dem Spitzenwert. Der Bereich oberhalb des Rauschbodens umfasst mindestens 6 dB. Die Trennlinie für RX1 und RX2 bleibt in der Mitte. Nach dem Update die Seite neu laden.
