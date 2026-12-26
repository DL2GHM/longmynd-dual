#!/usr/bin/env python3
"""Longmynd Dual, OpenTuner, Mobil-Relay und Webclient im Heimnetz. GPL-3.0-or-later."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.request import build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]
PY = '/usr/bin/python3'
UNIT = Path('/etc/systemd/system/longmynd-web.service')
CONFIG = Path('/etc/longmynd-dual.json')
DEST = Path('/opt/longmynd-dual/web')
WEB = 'longmynd-browser-dual-test.py'


def run(*args, capture=False):
    return subprocess.run(args, cwd=ROOT, text=True, check=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def devices():
    return json.loads(run(PY, 'install.py', '--list-usb', capture=True))


def require_modules(rows, master, aux):
    if not master or not aux or master == aux:
        raise ValueError('MASTER und AUX müssen verschieden sein.')
    for serial in [master, aux]:
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', serial):
            raise ValueError('Ungültige Seriennummer.')
        if sum(row['serial'] == serial for row in rows) != 1:
            raise ValueError('USB-Modul fehlt oder ist nicht eindeutig: ' + serial)


def install_web(user, admin, tmp):
    if UNIT.exists() or UNIT.is_symlink() or DEST.exists():
        raise ValueError('Webinstallation existiert bereits. Siehe extras/webclient/README.md.')
    source = ROOT / 'extras/webclient' / WEB
    db = tmp / 'users.sqlite3'
    run(PY, source, '--users-db', db, '--init-admin', admin)
    unit = tmp / 'web.service'
    unit.write_text(f"""[Unit]
Description=Longmynd Webclient V54.4
Wants=network-online.target longmynd-mobile.service
After=network-online.target longmynd-mobile.service

[Service]
User={user}
Group=longmynd-dual
WorkingDirectory={DEST}
ExecStart=/usr/bin/python3 -B -u {DEST}/{WEB} --bind 0.0.0.0 --port 8092 --auto-scan --users-db /var/lib/longmynd-web/users.sqlite3
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes
UMask=0077

[Install]
WantedBy=multi-user.target
""")
    state = Path('/var/lib/longmynd-web')
    if state.exists():
        raise ValueError('Vorhandene Benutzerdaten prüfen: ' + str(state))
    run('sudo', 'install', '-d', '-o', user, '-g', 'longmynd-dual', '-m', '0700', state)
    run('sudo', 'install', '-o', user, '-g', 'longmynd-dual', '-m', '0600', db, state / db.name)
    run('sudo', 'install', '-D', '-m', '0644', source, DEST / WEB)
    run('sudo', 'install', '-m', '0644', unit, UNIT)
    run('sudo', 'systemctl', 'daemon-reload')
    run('sudo', 'systemctl', 'enable', '--now', UNIT.name)


def status():
    opener = build_opener(ProxyHandler({}))
    for attempt in range(15):
        try:
            with opener.open('http://127.0.0.1:8090/api/status', timeout=2) as response:
                rx = json.load(response)['channels']
            with opener.open('http://127.0.0.1:8092/', timeout=2):
                pass
            if len(rx) == 2 and all(ch['online'] for ch in rx):
                break
        except (OSError, ValueError, KeyError) as err:
            if attempt == 14:
                raise ValueError('HTTP-Prüfung fehlgeschlagen: ' + str(err)) from err
        time.sleep(1)
    else:
        raise ValueError('Beide Kanäle müssen online sein. USB-Zuordnung und Dienste prüfen.')
    for service in ('longmynd-dual', 'longmynd-ot-dual', 'longmynd-mobile', 'longmynd-web'):
        run('systemctl', 'is-active', '--quiet', service)
    for i, ch in enumerate(rx, 1):
        print(f"RX{i}   Lock {ch['locked']}   MER {ch.get('mer_db')} dB   {ch.get('service', '')}")
    print('Browser im Heimnetz auf Port 8092 öffnen. IP-Adressen:', run('hostname', '-I', capture=True).strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master', help='Seriennummer des I²C-Moduls')
    parser.add_argument('--aux', help='Seriennummer des zweiten Transportstroms')
    parser.add_argument('--admin', help='Benutzername für die Webverwaltung')
    parser.add_argument('--list-usb', action='store_true')
    parser.add_argument('--status', action='store_true')
    args = parser.parse_args()
    if args.status:
        return status()
    rows = devices()
    if args.list_usb:
        print(json.dumps(rows, indent=2))
        return
    require_modules(rows, args.master, args.aux)
    if not args.admin or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{1,31}', args.admin):
        parser.error('Mit --admin einen Web-Benutzernamen angeben.')
    user = run('id', '-un', capture=True).strip()
    if os.getuid() == 0 or not re.fullmatch(r'[a-z_][a-z0-9_-]*', user):
        raise ValueError('Als normaler Benutzer ohne sudo starten.')
    if UNIT.exists() or UNIT.is_symlink() or DEST.exists() or Path('/var/lib/longmynd-web').exists():
        raise ValueError('Webinstallation existiert bereits. Siehe extras/webclient/README.md.')
    if CONFIG.exists():
        cfg = json.loads(CONFIG.read_text())
        if (cfg['user'], cfg['master_serial'], cfg['aux_serial']) != (user, args.master, args.aux):
            raise ValueError('Bestehende USB-Konfiguration weicht ab.')
        run('systemctl', 'is-active', '--quiet', 'longmynd-dual')
    with tempfile.TemporaryDirectory(prefix='longmynd-setup-') as name:
        tmp = Path(name)
        if not CONFIG.exists():
            run(PY, 'packaging/build-release.py', '--output', tmp)
            version = (ROOT / 'VERSION').read_text().strip()
            run('bash', tmp / f'longmynd-dual-{version}.run', '--user', user,
                '--master', args.master, '--aux', args.aux, '--start')
        run('sudo', 'apt-get', 'install', '-y', 'ffmpeg')
        run(PY, 'extras/ot-dual/install_bridge.py')
        run(PY, 'extras/mobile/install_mobile.py')
        install_web(user, args.admin, tmp)
    status()


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(f'Einrichtung unterbrochen. Bereits eingerichtete Dienste bleiben erhalten. {error}')
