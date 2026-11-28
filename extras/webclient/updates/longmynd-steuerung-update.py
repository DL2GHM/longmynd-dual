#!/usr/bin/env python3
"""Install shared last-command control in the Longmynd relay and web client."""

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


def relay_update(source):
    if "async def set_scan_control(self, request):" in source:
        return source
    source = replace(source, "import logging\n", "import logging\nimport re\nimport secrets\n")
    source = replace(source, "        self.native_streams = set()\n", """        self.native_streams = set()
        self.scan_control = dict(owner='manual', client='', revision=secrets.token_hex(16))
        self.shared_control_used = False

    def select_scan_control(self, owner, client=''):
        self.shared_control_used = True
        self.scan_control = dict(owner=owner, client=client, revision=secrets.token_hex(16))
        return self.scan_control

    async def set_scan_control(self, request):
        if request.headers.get('Origin'):
            raise web.HTTPForbidden(text='Native app or local scanner only')
        if request.content_type != 'application/json':
            raise web.HTTPUnsupportedMediaType()
        try:
            payload = await request.json()
            actor, enabled = payload['actor'], payload['enabled']
            client = payload.get('client', '')
            if type(enabled) is not bool or actor not in ('web', 'android'):
                raise ValueError()
            if actor == 'web':
                if self.external_client(request):
                    raise web.HTTPForbidden(text='Local web scanner only')
                client = ''
            elif not isinstance(client, str) or not re.fullmatch(r'[0-9a-f-]{36}', client):
                raise ValueError()
        except (KeyError, TypeError, ValueError):
            raise web.HTTPBadRequest(text='Invalid scan control command')
        state = self.select_scan_control(actor if enabled else 'manual', client if enabled else '')
        return web.json_response(state, headers={'Cache-Control': 'no-store'})
""")
    source = replace(source, "channels=channels,native_active=self.native_active())",
                     "channels=channels,native_active=self.native_active(),scan_control=self.scan_control)")
    source = replace(source, """        automatic = request.headers.get('X-Longmynd-Auto-Scan') == '1'
        if automatic and self.external_client(request):
            raise web.HTTPForbidden(text='Local scanner only')""", """        web_auto = request.headers.get('X-Longmynd-Auto-Scan') == '1'
        if web_auto and self.external_client(request):
            raise web.HTTPForbidden(text='Local scanner only')""")
    source = replace(source, """        try:
            async with self.control_locks[ch]:
                if automatic and self.native_active():
                    raise web.HTTPConflict(text='Native client active')
                async with connect(f'ws://127.0.0.1:{self.channels[ch]["web_port"]}/',
                        subprotocols=['control'],open_timeout=5,close_timeout=1) as ws:
                    await ws.send(f'C{freq},{sr}')""", """        revision = request.headers.get('X-Longmynd-Scan-Revision')
        client = request.headers.get('X-Longmynd-Scan-Client', '')
        coordinated = request.headers.get('X-Longmynd-Manual') == '1'
        if revision is not None:
            owner = 'web' if web_auto else 'android'
            expected = dict(owner=owner, client=client, revision=revision)
        elif web_auto:
            # An old web client may still run until the first coordinated command.
            if self.shared_control_used or self.native_active():
                raise web.HTTPConflict(text='Automatic control changed')
            expected = self.scan_control
        elif coordinated:
            expected = self.select_scan_control('manual')
        else:
            # Old Android versions send background and manual tunes identically.
            if self.shared_control_used:
                raise web.HTTPConflict(text='Client must support shared control')
            expected = self.scan_control
        try:
            async with self.control_locks[ch]:
                if expected != self.scan_control:
                    raise web.HTTPConflict(text='Control changed')
                async with connect(f'ws://127.0.0.1:{self.channels[ch]["web_port"]}/',
                        subprotocols=['control'],open_timeout=5,close_timeout=1) as ws:
                    if expected != self.scan_control:
                        raise web.HTTPConflict(text='Control changed')
                    await ws.send(f'C{freq},{sr}')""")
    return replace(source, "    app.router.add_get('/api/status',relay.status)",
                   "    app.router.add_get('/api/status',relay.status)\n"
                   "    app.router.add_post('/api/scan-control',relay.set_scan_control)")


def browser_update(source):
    if "def set_relay_scan_control(server, enabled):" in source:
        return source
    if "def tune_receiver(" not in source:
        # The earlier presence update replaced the block next to OnlineViewers.
        source = replace(source, "\n\nclass AutoScan(threading.Thread):", """

def tune_receiver(server, channel, frequency, rate, automatic=False):
    raw = json.dumps(dict(frequency_khz=frequency, symbolrate_ksps=rate)).encode()
    headers = {'Content-Type': 'application/json'}
    if automatic:
        headers['X-Longmynd-Auto-Scan'] = '1'
    request = urllib.request.Request(server.relay+'/api/tune/'+str(channel), data=raw, headers=headers)
    with server.control_opener.open(request, timeout=4) as response:
        result = response.read(4097)
    if len(result) > 4096 or json.loads(result).get('accepted') is not True:
        raise ValueError('Receiver did not accept command')


class AutoScan(threading.Thread):""")
    source = replace(source, "def tune_receiver(server, channel, frequency, rate, automatic=False):",
                     """def set_relay_scan_control(server, enabled):
    raw = json.dumps(dict(actor='web', enabled=enabled)).encode()
    request = urllib.request.Request(server.relay+'/api/scan-control', data=raw,
                                     headers={'Content-Type': 'application/json'})
    with server.control_opener.open(request, timeout=4) as response:
        return json.load(response)


def tune_receiver(server, channel, frequency, rate, automatic=False, revision=None):""")
    source = replace(source, "        headers['X-Longmynd-Auto-Scan'] = '1'",
                     """        headers['X-Longmynd-Auto-Scan'] = '1'
        if revision is not None:
            headers['X-Longmynd-Scan-Revision'] = revision
    else:
        headers['X-Longmynd-Manual'] = '1'""")
    source = replace(source, "        self.was_running = False\n\n    def presence",
                     "        self.was_running = False\n        self.scan_revision = None\n\n    def presence")
    source = replace(source, """    def set_auto(self, identity, enabled):
        with self.lock:
            self.presence(identity)
            self.auto_with_users = enabled""", """    def set_auto(self, identity, enabled):
        if enabled and not self.enabled:
            raise ValueError('Web-Automatik ist auf dem Pi ausgeschaltet.')
        control = set_relay_scan_control(self.server, enabled)
        self.poller.scan_control = control""")
    source = replace(source, "            return dict(active=self.message.startswith('Scan läuft'), text=self.message,",
                     """            control = self.poller.scan_control
            if control is not None:
                owner = control['owner']
                return dict(active=owner == 'web' and self.message.startswith('Scan läuft'),
                            text=self.message, automatic=owner == 'web', enabled=self.enabled,
                            mode='M' if owner == 'manual' else 'A', owner=owner)
            return dict(active=self.message.startswith('Scan läuft'), text=self.message,""")
    source = replace(source, """            if self.poller.native_active:
                self.message = 'Scan pausiert · Android / externer Client verbunden'
                return
            if self.controllers and not self.auto_with_users:
                self.message = 'Scan pausiert · angemeldeter Bediener'
                return""", """            control = self.poller.scan_control
            if control is not None:
                if control['owner'] != 'web':
                    self.message = ('Android-Automatik übernimmt' if control['owner'] == 'android'
                                    else 'Manuelle Steuerung')
                    return
                if self.scan_revision != control['revision']:
                    was_running = False
                    self.scan_revision = control['revision']
            else:
                self.scan_revision = None
                if self.poller.native_active:
                    self.message = 'Scan pausiert · Android / externer Client verbunden'
                    return
                if self.controllers and not self.auto_with_users:
                    self.message = 'Scan pausiert · angemeldeter Bediener'
                    return""")
    source = replace(source,
                     "tune_receiver(self.server, index, signal['frequency_khz'], signal['symbolrate_ksps'], automatic=True)",
                     "tune_receiver(self.server, index, signal['frequency_khz'], signal['symbolrate_ksps'],\n"
                     "                               automatic=True, revision=self.scan_revision)")
    source = replace(source, "        self.native_active = None\n", "        self.native_active = None\n        self.scan_control = None\n")
    source = replace(source, "                self.latest=(time.monotonic(),data)\n",
                     """                control = payload.get('scan_control')
                if (isinstance(control, dict) and control.get('owner') in ('manual', 'web', 'android')
                        and isinstance(control.get('revision'), str)):
                    self.scan_control = control
                else:
                    self.scan_control = None
                self.latest=(time.monotonic(),data)
""")
    # A queued Web auto request must not prevent a newer explicit manual tune.
    source = replace(source, "        if not lock.acquire(blocking=False):self.json_response(409,dict(error='Dieser Kanal wird gerade abgestimmt'));return\n", "")
    source = replace(source, """        channel=int(match.group(1));lock=self.server.tune_locks[channel]
        self.server.scanner.presence(self.scan_identity(user), manual=True)
""", "        channel=int(match.group(1))\n")
    source = replace(source, "        finally:lock.release()\n\n    def do_HEAD", "\n    def do_HEAD")
    if "function receiverModeLabel(scan){" in source:
        source = replace(source, "function receiverModeLabel(scan){\n",
                         "function receiverModeLabel(scan){\n if(scan?.owner)return scan.mode;\n")
    return source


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
    files = [(relay, relay_update), (browser, browser_update)]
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
