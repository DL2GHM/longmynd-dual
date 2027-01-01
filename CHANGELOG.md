# Changelog

## 1. Januar 2027 · Longmynd Mobil Beta 58

- Die Rahmen von RX1 und RX2 folgen dem gesamten Empfangsbereich. Dadurch bleiben ihre Außenkanten auch bei unterschiedlichen Videoformaten mit Spektrum, Chat und Eingabe bündig.
- Die Karten haben 4 dp seitlichen Außenabstand und 7 dp Abstand zueinander. Videos behalten ihr Seitenverhältnis. Im Vollbild verschwinden Rahmen und Außenabstand.
- Die Darstellung wurde auf einem Samsung Galaxy bestätigt. Für diese Änderung genügt das Android-Update.

## 1. Januar 2027 · BATC-kompatibles Lokalspektrum

- Der RTL-WebSocket liefert 922 Werte mit BATC-Pegelskala und dem Frequenzraster von OpenReceiver. Der automatische Bakenabgleich bleibt aktiv.
- Der Webclient versteht die neue Pegelskala und ältere RTL-Dienste. Longmynd Mobil kann den bisherigen JSON-Endpunkt weiterverwenden.
- Im Longmynd-Webclient und in den Android-Quellen für Beta 57 folgt die lokale Skala dem stärksten Messwert mit 0,5 dB Reserve. Die Anzeige auf Port 8096 bleibt unverändert. Für Android ist ein neuer Build erforderlich.
- [Update mit Sicherung, Live-Test und Rückweg](docs/UPDATE-BATC.md) für Einzelbetrieb oder gemeinsamen Betrieb mit dem Webclient.

## 26. Dezember 2026 · Longmynd Mobil Beta 56

- Android-Quellen aus dem mit der signierten APK ausgelieferten Patch wiederhergestellt. Der Pi und der Webclient bleiben unverändert.
- Player auf libVLC 4.0.0-eap29 umgestellt. Die App zeigt den Videocodec und stellt die Lautstärke für jeden Empfänger beim Start und beim Wechsel der Tonspur erneut ein.
- AudioTrack ist die Standardausgabe. OpenSL ES lässt sich in den Einstellungen auswählen.
- Die Android-Paketkennung lautet `de.dl2ghm.longmyndmobil.codectest`. [Hinweise zu Installation, Quellen und Unterschieden zu Beta 52](android/README.md).

## 26. Dezember 2026 · Web V54.4 und Android-Quellen Beta 52

- Webclient und Relay erkennen AV1 mit und ohne Kennung. H.266 kann über FFmpeg als H.264 für den Browser bereitgestellt werden.
- Der automatische Rücksprung zur Bake schaltet den betroffenen Kanal stumm. Der Scanner ignoriert Signalreste im zuletzt belegten Frequenzbereich.
- Das Mobil-Relay baut den AV1-Helfer aus dem C-Quellcode. Die Prüfsummen und der Paketbau berücksichtigen die neuen Dateien.
- Android Beta 52 enthält die Änderungen für Bake und Scan sowie eine leere Serveradresse bei der Ersteinrichtung.
- [Installation](docs/GITHUB-START.md) und [Aktualisierung](docs/UPDATE-54.4.md) beschreiben den Ablauf und den Teststand.

## 0.1.0-beta.1 — 2026-11-01

- Ein Prozess mit zwei unabhaengigen Demodulator-/Tuner-Konfigurationen.
- Gemeinsamer I2C-Besitzer; pro Kanal eigener USB-Leser, MPEG-Parser und UDP/WS-Ausgang.
- Auswahl von MASTER/AUX ueber USB-Seriennummer, unabhaengig von Bus-/Geraetenummern.
- Vollstaendige Dual-Registerinitialisierung nach OpenTuner; im Hardwaretest
  wurden damit die zuvor gespiegelten Datenstroeme getrennt.
- Kein regelmaessiges Warten des USB-Lesers auf die Status-Sperre. Damit
  laufen im Hardwaretest beide Bake-Streams ohne CC-Spruenge.
- Integer-JSON-Felder fuer OpenTuner, getrennte Parserzustaende und sichere JSON-Lebensdauer.
- Korrektur der P1-Symbolraten-Bytefolge und des STV6120-CTRL17-Schattens.
- Web-Kontext-Aufbau serialisiert; libwebsockets mit SMP-Unterstuetzung gebaut.
- Installationsdatei mit komplettem Quellcode, Pruefsummen und eigenem systemd-Dienst.

Die Version ist ein Community-Beta-Stand. Langzeitbetrieb und Paket-Kaltstart
muessen auf der Zielhardware noch erprobt werden.
