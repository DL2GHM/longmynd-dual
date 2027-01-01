#!/usr/bin/env python3
"""DL2GHM – Lokalspektrum für OpenReceiver und Longmynd, GPL-3.0-or-later.

Pi: sudo python3 QO100-BATC.py [--spectrum-only] [--port 8096] [--check]
Rollback: sudo python3 QO100-BATC.py --undo
Quellen: python3 QO100-BATC.py --source VERZEICHNIS
"""
import argparse
import ast
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time

MARK = "DL2GHM-BATC-1"
RTL = "qo100-lokalspektrum.service"
WEB = "longmynd-web.service"
ROOT = Path("/var/backups/qo100-batc")


def once(src, old, new):
    if src.count(old) != 1:
        raise ValueError("Unbekannter Quellstand bei " + old.strip()[:65])
    return src.replace(old, new, 1)


CONVERSION = '''# DL2GHM-BATC-1
BATC_ZERO = 11000
BATC_PER_DB = 65536 * 0.052778
# BATC server grid: FFT bins 51..972 (10 MS/s, 1024, centre 10495 MHz).
BATC_HZ = 10_495_000_000 + (np.arange(51, 973) - 512) * (10_000_000 / 1024)


def batc_bins(db):
    # 0 is reserved for an unobserved part of the band in OpenReceiver.
    raw = np.rint(BATC_ZERO + BATC_PER_DB * np.asarray(db))
    return np.where(np.isfinite(raw), np.clip(raw, 1, 65535), 0).astype(int).tolist()


def spectrum_arrays(axis, levels, app_hz):
    # Both curves come from the same corrected scan. JSON clients have always
    # used (index+1)*9000/922 kHz. Keep tuning, labels and taps on their grid.
    server = batc_bins(np.interp(BATC_HZ, axis, levels))
    db = np.interp(app_hz, axis, levels)
    app = batc_bins(db)
    # Preserve the previous Android display even for peaks over +15.76 dB.
    legacy = np.clip(np.rint(9000 + 1250 * db), 0, 65535).astype(int).tolist()
    return server, app, legacy


'''


def patch_rtl(s):
    if MARK in s:
        if not all(t in s for t in ("BATC_PER_DB =", "self.legacy_bins", "spectrum_arrays(", '"/wb/fft"')):
            raise ValueError("Unvollständige Spektrumänderung")
        return s
    if 'BINS = 922' not in s or '"/wb/fft"' not in s:
        raise ValueError("Unbekanntes Spektrumformat")
    s = once(s, "def estimate_signals(bins):", CONVERSION + "def estimate_signals(bins):")
    s = once(s, "threshold = floor + 2500", "threshold = floor + 2.0 * BATC_PER_DB")
    s = once(s, "self.latest_bins = []", "self.latest_bins = []\n        self.legacy_bins = []")
    s = once(s, "def publish(self, bins, now):", "def publish(self, bins, app, legacy, now):")
    s = once(s, "self.latest_bins = bins", "self.latest_bins = app\n        self.legacy_bins = legacy")
    s = once(s, '''wire_levels = np.interp(wire_freq, corrected_axis, levels)
                    bins = np.clip(np.rint(9000 + 1250 * wire_levels), 0, 65535)
                    self.error = None
                    self.publish(bins.astype(int).tolist(), sample["updated_at"])''',
             '''server, app, legacy = spectrum_arrays(corrected_axis, levels, wire_freq)
                    self.error = None
                    self.publish(server, app, legacy, sample["updated_at"])''')
    s = once(s, 'bins = spectrum.latest_bins if status["live"] else []',
             '''modern = request.query.get("scale") == "batc"
        measured = spectrum.latest_bins if status["live"] else []
        bins = measured if modern else (spectrum.legacy_bins if status["live"] else [])''')
    s = once(s, '"signals": estimate_signals(bins),',
             '''"scale": "batc-v1" if modern else "rtl-v1",
            "zero": BATC_ZERO if modern else 9000,
            "units_per_db": BATC_PER_DB if modern else 1250,
            "signals": estimate_signals(measured),''')
    s = once(s, '"input_live": live,', '''"input_live": live,
            "fft_scale": "batc-v1", "fft_grid": "1024:51-972",''')
    return s


def patch_display(s):
    if "DL2GHM-RTL-HEIGHT-1" in s:
        if "const rtlTop=Math.max(6," not in s or "top=localRtl?7:25" not in s:
            raise ValueError("Unvollständige Änderung der Anzeigehöhe")
        return s
    # SPECTRUM_JS is stored as a single string literal with escaped newlines.
    s = once(s, "const pad=9,top=25,bottom=h-25,middle=(top+bottom)/2,height=bottom-top,",
             "const localRtl=data?.source==='RTL-SDR'; /* DL2GHM-RTL-HEIGHT-1 */ "
             "const pad=9,top=localRtl?7:25,bottom=h-25,middle=h/2,height=bottom-top,")
    s = once(s, "const rtlTop=Math.max(15,3*Math.ceil(((sorted[sorted.length-1]-9000)/1250+1)/3));",
             "const rtlTop=Math.max(6,(sorted[sorted.length-1]-9000)/1250+0.5);")
    s = once(s, "const localDisplayGain = 1.32;", "/* Leave 0.5 dB above the highest local peak. */")
    s = once(s, "ctx.fillText(text,Math.max(pad,Math.min(w-pad-width,x(center)-width/2)),16);",
             "const tx=Math.max(pad,Math.min(w-pad-width,x(center)-width/2));"
             "if(rtl){ctx.save();ctx.lineWidth=3;ctx.strokeStyle='#0a1610';ctx.strokeText(text,tx,16);ctx.restore();}"
             "ctx.fillText(text,tx,16);")
    return once(s, "Math.min(.94,.08+.92*db/rtlTop*localDisplayGain)", "Math.min(1,.08+.92*db/rtlTop)")


def patch_web(s):
    # Normalise at the poller. Existing open tabs and their footprint math
    # continue using the same plot coordinates. Never transform remote BATC.
    if MARK in s:
        if "?scale=batc" not in s or "batc-v1" not in s:
            raise ValueError("Unvollständige Webänderung")
        return patch_display(s)
    head, sep, body = s.partition("class SpectrumPoller(")
    if not sep or "RTL-SDR" not in s or "1250" not in s:
        raise ValueError("Unbekannte Webversion")
    body = once(body, "self.endpoint=relay.rstrip('/')+'/api/spectrum';self.latest=(0,None)",
                """self.endpoint=relay.rstrip('/')+'/api/spectrum';self.latest=(0,None)
        if source=='RTL-SDR': self.endpoint+='?scale=batc'  # DL2GHM-BATC-1""")
    old = "                    if not isinstance(signals,list) or len(signals)>256:raise ValueError('Invalid signals')"
    body = once(body, old, """                    if self.source=='RTL-SDR' and data.get('scale')=='batc-v1':
                        bins=[max(0, min(65535, round(9000+(v-11000)*(1250/3458.859008)))) if v else 0 for v in bins]
""" + old)
    return patch_display(head + sep + body)


def installed(unit, pattern):
    line = subprocess.check_output(
        ["systemctl", "show", unit, "-p", "ExecStart", "--value"], text=True)
    paths = {Path(p).resolve() for p in re.findall(r"/[^\s;{}]+/" + pattern, line)
             if Path(p).is_file()}
    if len(paths) != 1:
        raise ValueError(f"{unit}: Python-Datei nicht eindeutig gefunden.")
    return paths.pop()


def replace_file(path, content):
    info = path.stat()
    fd, name = tempfile.mkstemp(prefix=".qo100-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as target:
            target.write(content)
            target.flush()
            os.fsync(target.fileno())
        shutil.copystat(path, name)
        if hasattr(os, "chown"):
            os.chown(name, info.st_uid, info.st_gid)
        os.utime(name, None)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def transform(path, original):
    name = path.name
    change = patch_rtl if name == "qo100_spectrum.py" else patch_web
    source = original.decode("utf-8-sig")
    eol = "\r\n" if "\r\n" in source else "\n"
    result = change(source.replace("\r\n", "\n"))
    if name.endswith(".py"):
        ast.parse(result, filename=str(path))
        compile(result, str(path), "exec")
    return (b"\xef\xbb\xbf" if original.startswith(b"\xef\xbb\xbf") else b"") + result.replace("\n", eol).encode()


def source_update(root, check):
    root = root.resolve(strict=True)
    paths = []
    for folder in (root, root/"extras", root/"extras"/"lokalspektrum", root/"lokalspektrum",
                   root/"extras"/"webclient", root/"webclient"):
        for name in ("qo100_spectrum.py", "longmynd-browser-dual-test.py"):
            if (folder/name).is_file():
                paths.append(folder/name)
    if not paths or any(p.is_symlink() or root not in p.resolve().parents for p in paths):
        raise ValueError("Keine eindeutigen Projektpfade gefunden.")
    changes = {}
    for path in paths:
        old = path.read_bytes()
        new = transform(path, old)
        if old != new:
            if path.with_name(path.name+".pre-batc").exists():
                raise ValueError("Vorhandene Sicherung bei " + str(path))
            changes[path] = new
    print("Geänderte Quelldateien:", len(changes))
    if check:
        return
    for path in changes:
        shutil.copy2(path, path.with_name(path.name+".pre-batc"))
    for path, data in changes.items():
        replace_file(path, data)
        print(path)


async def verify_feed(port):
    import aiohttp
    base = f"http://127.0.0.1:{port}"
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=6)) as client:
        async def get(route):
            async with client.get(base + route, allow_redirects=False) as r:
                r.raise_for_status()
                return await r.json()
        status = await get("/api/status")
        if status.get("fft_scale") != "batc-v1" or not status.get("live"):
            raise RuntimeError("Noch keine aktuelle RTL-Messung.")
        for suffix, scale in (("?scale=batc", "batc-v1"), ("", "rtl-v1")):
            data = await get("/api/spectrum"+suffix)
            if not (data.get("online") and data.get("scale") == scale and
                    len(data["bins"]) == 922 and isinstance(data["signals"], list) and
                    all(type(v) is int and 0 <= v <= 65535 for v in data["bins"])):
                raise RuntimeError("Fehler in der JSON-Ausgabe " + scale)
        async with client.ws_connect(base+"/wb/fft", protocols=("fft",)) as ws:
            raw = await ws.receive_bytes(timeout=5)
            frame = struct.unpack("<922H", raw)
            if len(set(frame)) < 3 or not 1 < sorted(frame)[184] < 65535:
                raise RuntimeError("Keine verwertbaren FFT-Daten.")
            print("Live-Test OK. WebSocket 922 × 16 Bit, beide JSON-Formate geprüft.")


def restart(units, verify, port=8096):
    if not units:
        return
    subprocess.run(["systemctl", "restart", *units], check=True, timeout=100)
    if verify and RTL in units:
        for attempt in range(20):
            try:
                asyncio.run(asyncio.wait_for(verify_feed(port), timeout=10))
                break
            except Exception:
                if attempt == 19:
                    raise
                time.sleep(1)
    time.sleep(2)
    for unit in units:
        subprocess.run(["systemctl", "is-active", "--quiet", unit], check=True)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def install(check, undo, spectrum_only=False, port=8096):
    if sys.platform != "linux" or (not check and os.geteuid() != 0):
        raise ValueError("Auf dem Pi mit sudo python3 QO100-BATC.py starten.")
    from importlib.util import find_spec
    if not undo and not all(find_spec(m) for m in ("aiohttp", "numpy")):
        raise ValueError("Bitte den Systeminterpreter /usr/bin/python3 mit aiohttp und numpy verwenden.")
    pointer = ROOT/"last"
    patterns = {RTL: r"qo100_spectrum\.py", WEB: r"longmynd-browser-[^\s;{}]+\.py"}
    if undo:
        folder = ROOT/pointer.read_text().strip()
        metadata = json.loads((folder/"info.json").read_text())
        units = list(metadata)
    else:
        units = [RTL] if spectrum_only else [RTL, WEB]
    services = {unit: installed(unit, patterns[unit]) for unit in units}
    current = {u: p.read_bytes() for u, p in services.items()}
    if undo:
        desired = {}
        for u, meta in metadata.items():
            orig = (folder/u).read_bytes()
            if (str(services[u]) != meta["path"] or digest(orig) != meta["before"] or
                    digest(current[u]) not in (meta["before"], meta["after"])):
                raise ValueError("Andere Version seit dem Update. Abbruch bei " + u)
            desired[u] = orig
    else:
        desired = {u: transform(p, current[u]) for u, p in services.items()}
    changes = {u: b for u, b in desired.items() if b != current[u]}
    for u, p in services.items():
        print(u, p, "Änderung" if u in changes else "unverändert")
    if check or not changes:
        return
    for u in changes:
        subprocess.run(["systemctl", "is-active", "--quiet", u], check=True)
    if not undo:
        ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=ROOT))
        metadata = {}
        for u in changes:
            (folder/u).write_bytes(current[u])
            metadata[u] = {"path":str(services[u]), "before":digest(current[u]), "after":digest(changes[u])}
        (folder/"info.json").write_text(json.dumps(metadata, indent=2))
        pointer.write_text(folder.name)
        print("Sicherung:", folder, flush=True)
    written = []
    try:
        for u, b in changes.items():
            if services[u].read_bytes() != current[u]:
                raise ValueError("Datei inzwischen geändert: " + u)
            replace_file(services[u], b)
            written.append(u)
        restart(written, not undo, port)
    except BaseException:
        print("Fehler – vorherigen Stand wiederherstellen.", file=sys.stderr)
        for u in written:
            replace_file(services[u], current[u])
        restart(written, False)
        raise
    if undo:
        print("Sicherung wiederhergestellt. OR auf die vorherigen Einstellungen zurückstellen.")
    else:
        print("Fertig. OR: RPi bridge, BATC-Raster ein, feste Höhe 12 dB für BATC und RPi. URL bleibt gleich.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Nur Kompatibilität prüfen")
    parser.add_argument("--undo", action="store_true", help="Letzte Pi-Änderung zurücknehmen")
    parser.add_argument("--spectrum-only", action="store_true", help="Nur den RTL-Dienst aktualisieren")
    parser.add_argument("--port", type=int, default=8096, help="Lokaler Port für den Live-Test (Standard 8096)")
    parser.add_argument("--source", type=Path, help="Quellen einer Projektkopie anpassen, keine Dienste starten")
    args = parser.parse_args()
    if args.undo and (args.source or args.check or args.spectrum_only or args.port != 8096):
        parser.error("--undo einzeln verwenden")
    if not 1 <= args.port <= 65535:
        parser.error("Port muss zwischen 1 und 65535 liegen")
    if args.source and (args.spectrum_only or args.port != 8096):
        parser.error("--source nur einzeln oder mit --check verwenden")
    if args.source:
        source_update(args.source, args.check)
    else:
        install(args.check, args.undo, args.spectrum_only, args.port)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        sys.exit("Abbruch: " + str(error))
