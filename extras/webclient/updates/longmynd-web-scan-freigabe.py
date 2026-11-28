#!/usr/bin/env python3
"""Release Longmynd Web automation after the last browser stops polling."""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def replace(source, old, new):
    if source.count(old) != 1:
        raise ValueError("Erwartete Stelle fehlt oder ist mehrdeutig: " + old.splitlines()[0])
    return source.replace(old, new, 1)


def update_lifecycle(source):
    if "permitted = not enabled and current['owner'] == 'web'" in source:
        return source
    source = update_android_control(source)
    source = replace(source,
        "if actor != 'android' or not isinstance(expected, str) or not re.fullmatch(r'[0-9a-f]{32}', expected):",
        "if not isinstance(expected, str) or not re.fullmatch(r'[0-9a-f]{32}', expected):")
    source = replace(source, "            if enabled:\n                permitted = current['owner'] == 'manual'",
        "            if actor == 'web':\n"
        "                permitted = not enabled and current['owner'] == 'web'\n"
        "            elif enabled:\n                permitted = current['owner'] == 'manual'")
    return replace(source,
        "            if not enabled:\n                return web.json_response(self.select_scan_control('web'),",
        "            if not enabled and actor == 'android':\n                return web.json_response(self.select_scan_control('web'),")


def update_android_priority(source):
    source = update_lifecycle(source)
    if "def refresh_android_priority(self, client=''):" in source:
        return source
    source = replace(source, "        self.shared_control_used = False\n",
                     "        self.shared_control_used = False\n        self.android_control_seen = 0.0\n")
    source = replace(source,
        "        self.scan_control = dict(owner=owner, client=client, revision=secrets.token_hex(16))",
        "        self.scan_control = dict(owner=owner, client=client, revision=secrets.token_hex(16))\n"
        "        self.android_control_seen = time.monotonic() if client else 0.0")
    source = replace(source, "    async def set_scan_control(self, request):", """    def refresh_android_priority(self, client=''):
        current = self.scan_control
        if not current['client']:
            return
        now = time.monotonic()
        if now - self.android_control_seen >= 20:
            self.select_scan_control('web')
        elif client == current['client']:
            self.android_control_seen = now

    async def set_scan_control(self, request):""")
    source = replace(source, "        if 'expected_revision' in payload:",
        """        self.refresh_android_priority()
        if actor == 'web' and self.scan_control['client'] and 'expected_revision' not in payload:
            raise web.HTTPConflict(text='Android controls the receivers')
        if 'expected_revision' in payload:""")
    source = replace(source, "permitted = current['owner'] == 'manual' and current['client'] in ('', client)",
        "permitted = current['owner'] in ('manual', 'web') and current['client'] in ('', client)")
    source = replace(source, "    async def status(self,request):",
        """    async def status(self,request):
        self.refresh_android_priority(request.headers.get('X-Longmynd-Scan-Client', ''))""")
    source = replace(source, "        coordinated = request.headers.get('X-Longmynd-Manual') == '1'",
        "        self.refresh_android_priority()\n"
        "        coordinated = request.headers.get('X-Longmynd-Manual') == '1'")
    return replace(source, "        elif coordinated:\n",
        """        elif coordinated:
            if not client and self.scan_control['client']:
                raise web.HTTPConflict(text='Android controls the receivers')
""")


def update_android_control(source):
    source = add_conditional_control(source)
    handover = "            if not enabled:\n                return web.json_response(self.select_scan_control('web'), headers={'Cache-Control': 'no-store'})"
    if handover not in source:
        source = replace(source,
            "            if current['revision'] != expected or not permitted:\n"
            "                return web.json_response(current, headers={'Cache-Control': 'no-store'})",
            "            if current['revision'] != expected or not permitted:\n"
            "                return web.json_response(current, headers={'Cache-Control': 'no-store'})\n"
            + handover)
    if "expected = self.select_scan_control('manual', client)" in source:
        return source
    source = replace(source,
        """            permitted = (current['owner'] == 'manual' if enabled
                         else current['owner'] == 'android' and current['client'] == client)""",
        """            if enabled:
                permitted = current['owner'] == 'manual' and current['client'] in ('', client)
            else:
                permitted = current['owner'] in ('android', 'manual') and current['client'] == client""")
    source = replace(source,
        "        state = self.select_scan_control(actor if enabled else 'manual', client if enabled else '')",
        "        state = self.select_scan_control(actor if enabled else 'manual', client)")
    return replace(source,
        "        elif coordinated:\n            expected = self.select_scan_control('manual')",
        """        elif coordinated:
            if client and not re.fullmatch(r'[0-9a-f-]{36}', client):
                raise web.HTTPBadRequest(text='Invalid scan client')
            expected = self.select_scan_control('manual', client)""")


def add_conditional_control(source):
    if "conditional_scan_control=True" in source:
        return source
    source = replace(source, "scan_control=self.scan_control)", 
                     "scan_control=self.scan_control,conditional_scan_control=True)")
    return replace(source, "        state = self.select_scan_control(actor if enabled else 'manual', client if enabled else '')",
        """        if 'expected_revision' in payload:
            expected = payload['expected_revision']
            if actor != 'android' or not isinstance(expected, str) or not re.fullmatch(r'[0-9a-f]{32}', expected):
                raise web.HTTPBadRequest(text='Invalid conditional scan command')
            current = self.scan_control
            permitted = (current['owner'] == 'manual' if enabled
                         else current['owner'] == 'android' and current['client'] == client)
            if current['revision'] != expected or not permitted:
                return web.json_response(current, headers={'Cache-Control': 'no-store'})
        state = self.select_scan_control(actor if enabled else 'manual', client if enabled else '')""")


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("Der Webclient enthält die erwartete Stelle nicht: " + old.splitlines()[0])
    return source.replace(old, new, 1)


def update_auto_scan(source):
    source = update_spectrum_scan(source)
    if "self.last_browser_poll = float('-inf')" in source:
        return source
    source = replace_once(source, "def set_relay_scan_control(server, enabled):\n"
        "    raw = json.dumps(dict(actor='web', enabled=enabled)).encode()",
        """def set_relay_scan_control(server, enabled, expected_revision=None):
    payload = dict(actor='web', enabled=enabled)
    if expected_revision is not None:
        payload['expected_revision'] = expected_revision
    raw = json.dumps(payload).encode()""")
    source = replace_once(source, "        self.scan_source = None\n",
        "        self.scan_source = None\n        self.last_browser_poll = float('-inf')\n")
    source = replace_once(source, "        control = set_relay_scan_control(self.server, enabled)",
        "        if enabled:\n            self.last_browser_poll = time.monotonic()\n"
        "        control = set_relay_scan_control(self.server, enabled)")
    source = replace_once(source, "                if control['owner'] != 'web':",
        """                if control['owner'] == 'web' and now-self.last_browser_poll >= 15:
                    self.poller.scan_control = set_relay_scan_control(
                        self.server, False, expected_revision=control['revision'])
                    self.message = 'Web-Automatik beendet · kein Browser aktiv'
                    return
                if control['owner'] != 'web':""")
    return replace_once(source, "                if self.headers.get('X-Longmynd-Viewer') == '1':",
        "                if self.headers.get('X-Longmynd-Viewer') == '1':\n"
        "                    self.server.scanner.last_browser_poll = time.monotonic()")


def update_spectrum_scan(source):
    if 'def scan_spectrum(self):' in source:
        return source
    if 'def set_relay_scan_control(server, enabled):' not in source:
        raise ValueError("Bitte zuerst das gemeinsame Longmynd-Steuerungsupdate installieren.")
    source = replace_once(source, "    def tick(self, now):", '''    def scan_spectrum(self):
        local = self.server.rtl_spectrum.snapshot()
        if local['online']:
            return local
        return self.spectrum.snapshot()

    def tick(self, now):''')
    source = replace_once(source, "        self.scan_revision = None\n\n    def presence",
                          "        self.scan_revision = None\n        self.scan_source = None\n\n    def presence")
    source = replace_once(source, "            spectrum = self.spectrum.snapshot()",
                          "            spectrum = self.scan_spectrum()")
    source = replace_once(source, "            if not was_running:\n                self.slots",
                          '''            if spectrum['source'] != self.scan_source:
                self.records.clear()
                self.scan_source = spectrum['source']
                was_running = False
            if not was_running:
                self.slots''')
    return replace_once(source,
        "text=self.message, automatic=owner == 'web', enabled=self.enabled,",
        "text=self.message, automatic=owner == 'web' and self.enabled, enabled=self.enabled,")


def find_installed(service, pattern):
    command = subprocess.check_output(
        ["systemctl", "show", service, "-p", "ExecStart", "--value"], text=True)
    paths = {Path(value) for value in re.findall(pattern, command) if Path(value).is_file()}
    if len(paths) != 1:
        raise ValueError("Dateipfad für " + service + " bitte ausdrücklich angeben.")
    return paths.pop()


def stage(path, source):
    handle = tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8",
                                         prefix=".longmynd-control-", delete=False)
    temporary = Path(handle.name)
    try:
        with handle:
            handle.write(source)
        metadata = path.stat()
        shutil.copymode(path, temporary)
        os.chown(temporary, metadata.st_uid, metadata.st_gid)
        return temporary
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--relay", type=Path)
    parser.add_argument("--web", type=Path)
    args = parser.parse_args()
    relay = (args.relay or find_installed("longmynd-mobile.service", r"/[^\s;{}]+/relay\.py")).resolve(strict=True)
    browser = (args.web or find_installed("longmynd-web.service", r"/[^\s;{}]+/longmynd-browser-[^\s;{}]+\.py")).resolve(strict=True)
    files = [(relay, update_android_priority), (browser, update_auto_scan)]
    staged = []
    try:
        for path, update in files:
            original = path.read_text(encoding="utf-8")
            changed = update(original)
            if changed != original:
                compile(changed, str(path), "exec")
                staged.append((path, stage(path, changed)))
        for path, temporary in staged:
            os.replace(temporary, path)
            print("Aktualisiert:", path)
    finally:
        for _, temporary in staged:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
