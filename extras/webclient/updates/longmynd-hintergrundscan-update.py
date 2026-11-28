#!/usr/bin/env python3
"""Longmynd-Automatik auf dem Pi auch ohne Zuschauer weiterlaufen lassen."""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def replace(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Unbekannter Longmynd-Quellstand bei {old.splitlines()[0]!r}.")
    return source.replace(old, new, 1)


def update_relay(source):
    marker = "# The unattended Pi scanner may claim only unowned manual control."
    if marker in source:
        return source
    if "def refresh_android_priority(" not in source:
        raise ValueError("Bitte zuerst das Pi-Update zur Android-Priorität aus Beta 51 installieren.")
    return replace(source,
        "                permitted = not enabled and current['owner'] == 'web'",
        f"""                {marker}
                permitted = (enabled and current['owner'] == 'manual' and not current['client']) or (
                    not enabled and current['owner'] == 'web')""")


def update_browser(source):
    marker = "# Resume server-side scan when nobody is steering from the web."
    if marker in source:
        return source
    if "def set_relay_scan_control(server, enabled, expected_revision=None):" not in source:
        raise ValueError("Bitte zuerst das Pi-Update zur Android-Priorität aus Beta 51 installieren.")
    source = replace(source, "        if enabled:\n            self.last_browser_poll = time.monotonic()\n",
                     "        self.last_browser_poll = time.monotonic()\n")
    source = replace(source,
        """                if control['owner'] == 'web' and now-self.last_browser_poll >= 15:
                    self.poller.scan_control = set_relay_scan_control(
                        self.server, False, expected_revision=control['revision'])
                    self.message = 'Web-Automatik beendet · kein Browser aktiv'
                    return
""",
        f"""                {marker}
                if (control['owner'] == 'manual' and not control['client']
                        and now-self.last_browser_poll >= 15):
                    control = set_relay_scan_control(self.server, True, expected_revision=control['revision'])
                    self.poller.scan_control = control
""")
    source = replace(source, "            if now-self.last_viewer >= 90:\n",
                     "            if control is None and now-self.last_viewer >= 90:\n")
    source = replace(source, "                    self.server.scanner.last_browser_poll = time.monotonic()\n",
                     "                    if user is not None:\n"
                     "                        self.server.scanner.last_browser_poll = time.monotonic()\n")
    return replace(source,
        "            tune_receiver(self.server, channel, frequency, rate)\n",
        "            self.server.scanner.last_browser_poll = time.monotonic()\n"
        "            tune_receiver(self.server, channel, frequency, rate)\n")


def installed_file(service, pattern):
    command = subprocess.check_output(
        ["systemctl", "show", service, "-p", "ExecStart", "--value"], text=True)
    paths = {Path(path).resolve() for path in re.findall(pattern, command) if Path(path).is_file()}
    if len(paths) != 1:
        raise ValueError(f"Python-Datei von {service} konnte nicht eindeutig gefunden werden.")
    return paths.pop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--relay", type=Path)
    parser.add_argument("--web", type=Path)
    args = parser.parse_args()
    staged = []
    try:
        relay = args.relay or installed_file("longmynd-mobile.service", r"/[^\s;{}]+/relay\.py")
        browser = args.web or installed_file("longmynd-web.service", r"/[^\s;{}]+/longmynd-browser-[^\s;{}]+\.py")
        for path, update in ((relay, update_relay), (browser, update_browser)):
            path = path.resolve(strict=True)
            original = path.read_text(encoding="utf-8")
            changed = update(original)
            if original == changed:
                continue
            compile(changed, str(path), "exec")
            info = path.stat()
            with tempfile.NamedTemporaryFile(dir=path.parent, encoding="utf-8", mode="w",
                                             prefix=".longmynd-hintergrundscan-", delete=False) as handle:
                temporary = Path(handle.name)
                staged.append((path, temporary))
                handle.write(changed)
            os.chown(temporary, info.st_uid, info.st_gid)
            shutil.copymode(path, temporary)
        for path, temporary in staged:
            os.replace(temporary, path)
            print("Aktualisiert:", path)
        if not staged:
            print("Hintergrundscan ist bereits installiert.")
    except (OSError, ValueError, SyntaxError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Hintergrundscan-Update abgebrochen: {error}\n")
    finally:
        for _, temporary in staged:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
