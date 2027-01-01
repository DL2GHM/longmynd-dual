# Longmynd Mobil · Android Beta 58 (Quellstand)

Longmynd Mobil empfängt zwei DATV-Kanäle vom [Mobil-Relay](../extras/mobile/README-PI.md) auf dem Raspberry Pi. Die Android-Version 0.1.0-beta.58 verwendet libVLC 4.0.0-eap29. Sie zeigt den Codec pro Kanal an, darunter AV1 und H.266. Ob das Gerät ein Bild liefert, hängt auch von Decoder und Rechenleistung ab.

## Rahmen und Abstände

Die Videorahmen umfassen in Beta 58 den gesamten RX-Bereich. Auch bei schwarzen Balken bleiben die Außenkanten von Video, Spektrum, Chat und Eingabe bündig. Der seitliche Rand beträgt 4 dp, der Abstand zwischen den Karten 7 dp. Die Videos behalten ihr Seitenverhältnis. Im Vollbild entfallen Rahmen und Außenabstand. Am Raspberry Pi ist dafür keine Änderung nötig.

## Lokales Spektrum

Seit Beta 57 nutzt die App die Höhe des Diagramms besser aus. Die Skala lässt 0,5 dB über der stärksten Spitze frei und umfasst mindestens 6 dB oberhalb des Rauschbodens. Die Rohwerte, die Abstimmung und das externe BATC-Spektrum bleiben unverändert. Der Anzeigetest im Spektrummodell läuft ohne Android-Gerät. Die [Quellen der signierten Beta 56](https://github.com/DL2GHM/longmynd-dual/tree/df5dbac3e50b2299387bb3a62c5ac296d8ded66a/android) bleiben verfügbar.

## Installation und Ton

Die App läuft ab Android 8 (API 26) auf ARM-Geräten mit 32 oder 64 Bit. Beim ersten Start die eigene Pi-Adresse eingeben, etwa `http://hampi.local:8090`. Das optionale RTL-Spektrum nutzt Port 8096.

Die Paketkennung lautet `de.dl2ghm.longmyndmobil.codectest`. Für ein Update über eine vorhandene Installation müssen Paketkennung und Signatur übereinstimmen. Beta 52 hat eine andere Kennung. Beide Apps können deshalb unter demselben Anzeigenamen nebeneinander erscheinen.

AudioTrack ist voreingestellt. Beim Wiedergabestart und beim Auswählen einer Tonspur wendet die App die Lautstärke des jeweiligen Empfängers erneut an. Reagiert nur die Prozentanzeige, lässt sich in den Einstellungen **Alternative Tonausgabe (OpenSL ES)** ausprobieren.

Die automatische Stummschaltung beim Rücksprung zur Bake ist enthalten. Die zusätzliche Zehn-Sekunden-Sperre für Signalreste im Android-Scanner aus [Beta 52](https://github.com/DL2GHM/longmynd-dual/tree/1a8d141302871eb3fba2ff666a9d82547abaf6c8/android) fehlt in den ausgelieferten Beta-56-Quellen. Der Filter im Webclient bleibt davon unabhängig.

## Herkunft der Beta-56-Basis

Die signierte Original-APK der Beta 56 vom 13. Dezember 2026 enthält unter `assets/` die Lizenz, die Build-Hinweise und einen vollständigen Patch über fünf Dateien. Er wurde auf den darin genannten [Basisstand](https://github.com/DL2GHM/longmynd-dual/tree/dac43ec1a1f6ff0393fcb6e00faa3c1dd22fa086) angewandt. Die App-Quellen hier enthalten die Änderungen bereits. Der Patch unter `app/mobile/src/main/assets/` gehört zur Originalversion und wird bei späteren eigenen Änderungen nicht automatisch neu erzeugt.

[BUILD-INFO.json](BUILD-INFO.json) enthält Version, Paketkennung und den Fingerabdruck des öffentlichen Signaturzertifikats der Vorgängerversion. Die Prüfsummen gelten für die jeweils signierte Original-APK von [Beta 58](SHA256SUMS-Beta58.txt) und [Beta 56](SHA256SUMS-Beta56.txt). Ein lokaler Neubau kann eine andere Prüfsumme und Signatur haben.

## Bauen

Benötigt werden JDK 17, Gradle 8.11.1, Android SDK 36 und Build Tools 36.0.0. Die Ziel-API ist 35. Gradle bezieht die libVLC-Abhängigkeit über Maven Central. Aus dem Projektstamm lässt sich eine unsignierte Release-APK bauen.

```sh
cd android/app
gradle :mobile:assembleRelease
```

Die Datei liegt anschließend unter `mobile/build/outputs/apk/release/mobile-release-unsigned.apk`. Für einen eigenen signierten Build gibt es alternativ folgenden Aufruf aus dem Projektstamm. Der private Schlüssel bleibt außerhalb des Projekts. Das Passwort kommt aus `LONGMYND_KEYSTORE_PASSWORD`, ein abweichendes Schlüsselpasswort aus `LONGMYND_KEY_PASSWORD`.

```sh
python3 android/build_apk.py --sdk "$ANDROID_HOME" --jdk "$JAVA_HOME" \
  --keystore "$KEYSTORE" --alias "$KEY_ALIAS" --output Longmynd-Mobil.apk
```

Ohne `--keystore` und `--alias` bleibt der Build unsigniert. Der alte manuelle Workflow für Beta 39 verwendet andere Abhängigkeiten und ist für diesen Build ungeeignet.

## Tests und Lizenz

Die Java-Tests für AutoScanController, ChatLayoutModel, SpectrumModel, SpectrumTapModel und VideoLayoutModel lassen sich ohne Empfänger ausführen. Für Beta 58 wurden die Methode `MainActivity.updateCardFrames` und die Klasse `PanelFrame` mit JDK 17, Android API 35 und D8 35.0.0 neu kompiliert und in die Beta 57 übernommen. Der Test für `VideoLayoutModel` und 120 Layout-Modellfälle bestanden. Die Rahmen wurden auf einem Samsung Galaxy optisch geprüft. Ein vollständiger Gradle-Neubau steht noch aus.

Die eigenen Quellen stehen unter [GPL-3.0-or-later](LICENSE). Hinweise zu libVLC, den zugehörigen Quelltexten und der LGPL stehen in [Longmynd-Sources.txt](app/mobile/src/main/assets/Longmynd-Sources.txt). Die ältere Dokumentation bleibt im [Projektverlauf](https://github.com/DL2GHM/longmynd-dual/blob/1a8d141302871eb3fba2ff666a9d82547abaf6c8/android/README.md) verfügbar.
