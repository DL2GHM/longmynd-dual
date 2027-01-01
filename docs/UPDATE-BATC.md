# QO-100-Lokalspektrum mit OpenReceiver verwenden

Stand 1. Januar 2027. Das Update passt Pegelskala und Frequenzraster des lokalen WebSockets an die BATC-Darstellung von OpenReceiver an. Die Messwerte stammen weiterhin vom eigenen RTL-SDR. Antenne, Empfangslage und Verstärkung können zu anderen Pegeln als beim BATC führen.

## Welche Installation läuft auf dem Pi?

- **Ein eigener RTL-SDR nur für das Spektrum** braucht lediglich das [Update-Skript](../extras/lokalspektrum/QO100-BATC.py). Longmynd und der Webclient sind dafür optional.
- **Spektrum und Longmynd-Webclient auf demselben Pi** lassen sich gemeinsam aktualisieren. Der Standard-Webclient erwartet das Lokalspektrum auf Port 8096.
- **Bei einer Neuinstallation** enthält der [Spektrumdienst](../extras/lokalspektrum/README.md) die Änderungen bereits. Nach der Installation direkt mit der OR-Einrichtung fortfahren.

## Bestehenden Dienst aktualisieren

Die Datei [QO100-BATC.py](https://raw.githubusercontent.com/DL2GHM/longmynd-dual/main/extras/lokalspektrum/QO100-BATC.py) herunterladen und z. B. mit WinSCP ins eigene Home-Verzeichnis auf dem Pi kopieren. Die folgenden Befehle gelten für einen laufenden `qo100-lokalspektrum.service`. Die Vorprüfung liest die Dateien und meldet geplante Änderungen. Bei einem Abbruch zuerst die Meldung prüfen. Unbekannte Quellstände werden nicht überschrieben.

**Nur Spektrum**, auch für einen Pi ohne Webclient

```sh
python3 ~/QO100-BATC.py --spectrum-only --check
sudo python3 ~/QO100-BATC.py --spectrum-only
```

Bei einem abweichenden HTTP-Port beiden Aufrufen z. B. `--port 8123` hinzufügen. Dies setzt den Port für die Prüfung und lässt die Dienstkonfiguration unverändert.

**Alternativ Spektrum und Webclient** mit laufendem `longmynd-web.service`

```sh
python3 ~/QO100-BATC.py --check
sudo python3 ~/QO100-BATC.py
```

Der zweite Aufruf sichert die betroffenen Python-Dateien unter `/var/backups/qo100-batc/` und startet nur die geänderten Dienste neu. Dabei wird die Anzeige kurz unterbrochen. Der Live-Test nach dem Neustart des Spektrumdienstes prüft aktuelle Messdaten, beide JSON-Formate und einen WebSocket-Frame. Bei einem Fehler stellt das Skript die vorherigen Dateien wieder her. Ein unveränderter Stand erfordert keinen Neustart.

## OpenReceiver einrichten

1. Im Browser `http://PI-IP:8096/api/status` öffnen. Die eigene Adresse und ggf. den angepassten Port einsetzen. Bei laufendem Empfang stehen dort `"live": true`, `"fft_scale": "batc-v1"` und `"fft_grid": "1024:51-972"`. Der Bakenabgleich braucht mehrere vollständige Scans.
2. Unter **Main → BATC Spectrum Settings** die **RPi bridge (URL)** aktivieren und `ws://PI-IP:8096/wb/fft` eintragen. Für den lokalen Start dieselbe Quelle unter **Spectrum at start** wählen.
3. **Same frequency raster as the BATC server** einschalten. Für einen direkten Vergleich bei **BATC** und **RPi bridge** jeweils **Fixed height** und denselben Bereich wählen. 12 dB lassen bei einer Bake um 10 dB noch Platz über dem Signal.
4. **Save** drücken und den Dialog erneut öffnen. In OpenReceiver R02.00 kann der Raster-Haken beim Speichern verloren gehen. In diesem Fall OR schließen, die Datei `settings/spectrumSettings.json` der verwendeten Instanz sichern und dort ausschließlich `"bridgeBatcRaster": false` auf `"bridgeBatcRaster": true` ändern. Bei mehreren Instanzen auf den passenden Dateinamen achten. OR starten und den Haken kontrollieren.

Longmynd Mobil kann die bisherige Adresse und das bisherige Datenformat weiterverwenden. Für die höhere Kurve auf Android ist ein Build ab Beta 57 erforderlich. Der Webclient verarbeitet beide Skalen. Die Seite mit den beiden Videos nach dem Update neu laden. Die separate Browseransicht auf Port 8096 behält ihre eigene Skala. Die Frequenzzuordnung beim Antippen bleibt erhalten.

## Letzte Änderung zurücknehmen

Für die letzte mit diesem Skript gesicherte Installation im Home-Verzeichnis ausführen.

```sh
sudo python3 ~/QO100-BATC.py --undo
```

Danach die vorherigen OR-Einstellungen wiederherstellen. Wurden die Pi-Dateien inzwischen anderweitig verändert, bricht die Wiederherstellung zum Schutz dieser Änderungen ab.
