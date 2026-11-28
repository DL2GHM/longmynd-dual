#!/usr/bin/env python3
"""Serve the local QO-100 wideband spectrum from one RTL-SDR."""

import argparse
import asyncio
import ctypes as C
import logging
import math
import struct
import threading
import time
from collections import deque
from contextlib import suppress
from statistics import median

import numpy as np
from aiohttp import WSMsgType, web

BINS = 922
BAND_START = 10_490_500_000
BAND_WIDTH = 9_000_000
PROTOCOLS = ("fft", "fft_m0dtslivetune", "fft_fast",
             "fft_ea7kirsatcontroller")


SAMPLE_RATE = 2_560_000
FFT_SIZE = 512
DISCARD_SAMPLES = 16_384
CAPTURE_SAMPLES = 65_536
IF_HZ = np.linspace(740_500_000, 749_500_000, 922)
# Keep extra bins at both ends for calibration and corrected display.
SCAN_IF_HZ = IF_HZ[0] + np.arange(-65, len(IF_HZ) + 65) * (IF_HZ[1] - IF_HZ[0])
CENTERS_HZ = [739_000_000 + round(index * 2_000_000 / 3) for index in range(2, 18)]
FFT_OFFSETS = np.fft.fftshift(np.fft.fftfreq(FFT_SIZE, 1 / SAMPLE_RATE))
WINDOW = np.hanning(FFT_SIZE).astype(np.float32)
WINDOW_POWER = np.sum(WINDOW**2)


class RtlStick:
    def __init__(self, index, gain_db):
        self.lib = C.CDLL("librtlsdr.so.0")
        signatures = {
            "open": [C.POINTER(C.c_void_p), C.c_uint32],
            "close": [C.c_void_p],
            "set_sample_rate": [C.c_void_p, C.c_uint32],
            "set_center_freq": [C.c_void_p, C.c_uint32],
            "set_tuner_gain_mode": [C.c_void_p, C.c_int],
            "get_tuner_gains": [C.c_void_p, C.POINTER(C.c_int)],
            "set_tuner_gain": [C.c_void_p, C.c_int],
            "reset_buffer": [C.c_void_p],
            "read_sync": [C.c_void_p, C.c_void_p, C.c_int, C.POINTER(C.c_int)],
        }
        for name, parameters in signatures.items():
            function = getattr(self.lib, "rtlsdr_" + name)
            function.argtypes = parameters
            function.restype = C.c_int

        self.device = C.c_void_p()
        self.discard = (C.c_uint8 * (2 * DISCARD_SAMPLES))()
        self.samples = (C.c_uint8 * (2 * CAPTURE_SAMPLES))()
        self.check("open", C.byref(self.device), index)
        try:
            self.check("set_sample_rate", self.device, SAMPLE_RATE)
            self.check("set_tuner_gain_mode", self.device, 1)
            count = self.lib.rtlsdr_get_tuner_gains(self.device, None)
            if count <= 0:
                raise OSError("Der Tuner meldet keine verfügbaren Verstärkungsstufen.")
            gains = (C.c_int * count)()
            if self.lib.rtlsdr_get_tuner_gains(self.device, gains) != count:
                raise OSError("Verstärkungsstufen konnten nicht gelesen werden.")
            gain = min(gains, key=lambda value: abs(value / 10 - gain_db))
            self.check("set_tuner_gain", self.device, gain)
            self.gain_db = gain / 10
        except BaseException:
            self.close()
            raise

    def check(self, name, *args):
        code = getattr(self.lib, "rtlsdr_" + name)(*args)
        if code:
            raise OSError(f"rtlsdr_{name}: Fehler {code}")

    def read(self, buffer):
        actual = C.c_int()
        self.check("read_sync", self.device, buffer, len(buffer), C.byref(actual))
        if actual.value != len(buffer):
            raise OSError(f"Unvollständige USB-Messung ({actual.value}/{len(buffer)} Bytes).")

    def spectrum(self, center):
        self.check("set_center_freq", self.device, center)
        self.check("reset_buffer", self.device)
        self.read(self.discard)
        self.read(self.samples)
        iq = np.ctypeslib.as_array(self.samples).astype(np.float32).reshape(-1, 2)
        iq = (iq - 127.5) / 128
        iq = (iq[:, 0] + 1j * iq[:, 1]).reshape(-1, FFT_SIZE)
        fft = np.fft.fft(iq * WINDOW, axis=1)
        power = np.mean(fft.real**2 + fft.imag**2, axis=0) / WINDOW_POWER
        return np.fft.fftshift(power)

    def close(self):
        self.lib.rtlsdr_close(self.device)


class Monitor:
    def __init__(self, index, gain_db):
        self.index = index
        self.gain_db = gain_db
        self.stop = threading.Event()
        self.snapshot = {"message": "Starte RTL-SDR …"}
        self.calibration_sample = None
        self.tiles = []
        self.weight_sum = np.zeros_like(SCAN_IF_HZ)
        for center in CENTERS_HZ:
            offset = SCAN_IF_HZ - center
            from_center = abs(offset)
            from_edge = 1_000_000 - from_center
            weight = np.clip((from_edge - 80_000) / 210_000, 0, 1)
            weight *= np.clip((from_center - 25_000) / 55_000, 0, 1)
            mask = weight > 0
            self.tiles.append((mask, offset[mask], weight[mask]))
            self.weight_sum += weight
        if not np.all(self.weight_sum > 0):
            raise ValueError("Die Teilbänder decken das Spektrum nicht vollständig ab.")

    def run(self):
        while not self.stop.is_set():
            stick = None
            try:
                stick = RtlStick(self.index, self.gain_db)
                self.scan(stick)
            except OSError as error:
                message = f"RTL-SDR: {error}"
                self.snapshot = {"message": message}
                logging.warning(message)
            finally:
                if stick is not None:
                    stick.close()
            self.stop.wait(2)

    def scan(self, stick):
        self.calibration_sample = None
        levels = [np.zeros(len(tile[1])) for tile in self.tiles]
        frame = 0
        round_ms = None
        while not self.stop.is_set():
            started = time.monotonic()
            for index, center in enumerate(CENTERS_HZ):
                if self.stop.is_set():
                    return
                mask, offset, weight = self.tiles[index]
                power = stick.spectrum(center)
                levels[index] = np.interp(offset, FFT_OFFSETS, power) * weight

                if index == len(CENTERS_HZ) - 1:
                    round_ms = round((time.monotonic() - started) * 1000)
                if round_ms is None:
                    self.snapshot = {"message": f"Erster Scan · {index + 1}/{len(self.tiles)} Teilbänder"}
                    continue

                # Combine the most recent measurement from each tile in linear power.
                merged = np.zeros_like(SCAN_IF_HZ)
                for (tile_mask, _, _), level in zip(self.tiles, levels):
                    merged[tile_mask] += level
                db = 10 * np.log10(np.maximum(merged / self.weight_sum, 1e-15))
                floor = float(np.percentile(db, 25))
                frame += 1
                self.snapshot = {
                    "frame": frame,
                    "round_ms": round_ms,
                    "updated_at": time.monotonic(),
                    "gain_db": stick.gain_db,
                    "levels": np.round(db - floor, 2).tolist(),
                }
                if index == len(CENTERS_HZ) - 1:
                    self.calibration_sample = self.snapshot



class RtlDisplay:
    """Apply the receiver's measured floor profile and suppress its known spur."""

    def __init__(self, downlink_hz):
        mhz = downlink_hz / 1e6
        self.floor = np.interp(
            mhz, [10496.0, 10496.8, 10497.35, 10498.1, 10499.0, 10499.5],
            [0, 0.7, 1.2, 2.0, 2.7, 1.8],
        )
        step = mhz[1] - mhz[0]
        spur_bin = round((10498.802 - mhz[0]) / step)
        masked_bins = int(0.015 / step)
        self.left = spur_bin - masked_bins - 1
        self.right = spur_bin + masked_bins + 1
        self.previous = None
        self.updated_at = None

    def reset(self):
        self.previous = None
        self.updated_at = None

    def update(self, samples, now):
        values = np.array(samples, dtype=float)
        values[self.left:self.right + 1] = np.linspace(
            values[self.left], values[self.right], self.right - self.left + 1
        )
        values -= self.floor
        padded = np.pad(values, 1, mode="edge")
        filtered = 0.8 * values + 0.1 * (padded[:-2] + padded[2:])
        if self.previous is not None:
            weight = -np.expm1(-(now - self.updated_at) / 0.65)
            filtered = self.previous + weight * (filtered - self.previous)
        self.previous = filtered
        self.updated_at = now
        return filtered


BEACON_HZ = 10_491_500_000
MAX_OFFSET_HZ = 450_000


class BeaconCalibration:
    def __init__(self, frequencies):
        self.frequencies = frequencies
        self.search = [i for i, f in enumerate(frequencies)
                       if abs(f - BEACON_HZ) <= 1_530_000]
        self.candidates = deque(maxlen=5)
        self.offset_hz = None
        self.status = "Suche Bake"

    def measure(self, levels):
        # Take the median of adjacent bins to reduce noise while retaining the beacon edges.
        indices = self.search
        smooth = [median(levels[i - 2:i + 3]) for i in indices]
        ordered = sorted(smooth)
        floor = ordered[len(ordered) // 10]
        plateau = ordered[3 * len(ordered) // 4]
        if plateau - floor < 6:
            return None
        threshold = (floor + plateau) / 2
        edges = []
        for j, (left, right) in enumerate(zip(smooth, smooth[1:])):
            if (left >= threshold) != (right >= threshold):
                f = self.frequencies[indices[j]]
                step = self.frequencies[indices[j + 1]] - f
                edges.append((f + step * (threshold - left) / (right - left), right >= threshold))
        candidates = []
        for (left, rising), (right, next_rising) in zip(edges, edges[1:]):
            center = (left + right) / 2
            if (rising and not next_rising and 1_250_000 <= right - left <= 1_950_000
                    and abs(center - BEACON_HZ) <= MAX_OFFSET_HZ):
                candidates.append(float(center - BEACON_HZ))
        return candidates[0] if len(candidates) == 1 else None

    def update(self, levels):
        measured = self.measure(levels)
        if measured is None:
            self.candidates.clear()
            self.status = "Bake fehlt" if self.offset_hz is None else "Bake fehlt · letzter Wert gehalten"
            return
        self.candidates.append(measured)
        if len(self.candidates) < self.candidates.maxlen or max(self.candidates) - min(self.candidates) > 30_000:
            self.status = "Bake wird eingemessen"
            return
        stable = median(self.candidates)
        if self.offset_hz is None or abs(stable - self.offset_hz) > 60_000:
            self.offset_hz = stable
        else:
            self.offset_hz += 0.15 * (stable - self.offset_hz)
        self.status = "Bake abgeglichen"


def estimate_signals(bins):
    """Estimate DATV widths using the Longmynd Mobil spectrum detector."""
    count = len(bins)
    noise = sorted(value for value in bins if value > 0)
    if not noise:
        return []
    floor = noise[len(noise) // 5]
    threshold = floor + 2500
    span_khz = BAND_WIDTH // 1000
    start_khz = BAND_START // 1000
    rates = ((22, 0), (65, 33), (86, 66), (195, 125), (277, 250),
             (388, 333), (700, 500), (1200, 1000), (1600, 1500), (2200, 2000))
    smooth = [(bins[max(0, i - 1)] + value + bins[min(count - 1, i + 1)]) / 3
              for i, value in enumerate(bins)]
    signals = []
    start = None
    for i, level in enumerate((*smooth, 0)):
        if level > threshold:
            if start is None:
                start = i
            continue
        if start is None:
            continue
        left, right = start, i - 1
        start = None
        if right - left < 2:
            continue
        middle = smooth[left + (right - left) // 3:left + max(1, 4 * (right - left) // 5)]
        peak = sum(middle) / len(middle)
        shoulder = floor + .75 * (peak - floor)
        while left < right and smooth[left] < shoulder:
            left += 1
        while left < right and smooth[right] < shoulder:
            right -= 1
        width = (right - left) * span_khz / count
        rate = next((rate for bound, rate in rates if width < bound), round(width / 200) * 200)
        if rate:
            signals.append({
                "frequency_khz": round(start_khz + ((left + right) / 2 + 1) * span_khz / count),
                "symbolrate_ksps": rate,
                "start_khz": round(start_khz + left * span_khz / count),
                "end_khz": round(start_khz + (right + 1) * span_khz / count),
            })
    return signals


class Spectrum:
    def __init__(self, args):
        self.monitor = Monitor(args.rtl_device, args.rtl_gain)
        self.published = None
        self.latest_bins = []
        self.display_status = {}
        self.error = "Warte auf RTL-SDR …"
        self.clients = set()
        self.websockets = set()

    def publish(self, bins, now):
        frame = struct.pack(f"<{BINS}H", *bins)
        self.latest_bins = bins
        self.published = now
        for queue in self.clients:
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(frame)

    def status(self):
        live = self.published is not None and time.monotonic() - self.published < 3
        return {
            "source": "RTL-SDR",
            "input_live": live,
            "live": live,
            "center_mhz": 745,
            "span_mhz": BAND_WIDTH / 1e6,
            "message": None if live else self.error or "Warte auf neue RTL-Messwerte …",
            "start_hz": BAND_START,
            "stop_hz": BAND_START + BAND_WIDTH,
            **(self.display_status if live else {}),
        }

    async def read_rtl(self):
        # Keep the browser on the validated scan grid. Resample the wire data
        # to the bin positions used by Longmynd Mobil and the BATC clients.
        downlink = IF_HZ + 9_750_000_000
        raw_freq = SCAN_IF_HZ + 9_750_000_000
        calibration = BeaconCalibration(raw_freq)
        wire_freq = BAND_START + np.arange(1, BINS + 1) * BAND_WIDTH / BINS
        display = RtlDisplay(raw_freq)
        worker = asyncio.create_task(asyncio.to_thread(self.monitor.run))
        previous = None
        previous_calibration_sample = None
        try:
            while not worker.done():
                sample = self.monitor.snapshot
                now = time.monotonic()
                if "levels" not in sample or now - sample["updated_at"] >= 3:
                    self.published = None
                    self.display_status = {}
                    self.error = sample.get("message", "Warte auf neue RTL-Messwerte …")
                    display.reset()
                    calibration.candidates.clear()
                elif sample is not previous:
                    complete = self.monitor.calibration_sample
                    if (complete is not None and complete is not previous_calibration_sample
                            and now - complete["updated_at"] < 3):
                        calibration.update(complete["levels"])
                        previous_calibration_sample = complete
                    corrected_axis = raw_freq - (calibration.offset_hz or 0)
                    levels = display.update(sample["levels"], sample["updated_at"])
                    self.display_status = {
                        "levels": np.round(np.interp(downlink, corrected_axis, levels), 2).tolist(),
                        "calibration_status": calibration.status,
                        "correction_khz": (None if calibration.offset_hz is None
                                           else round(-calibration.offset_hz / 1000)),
                        "round_ms": sample["round_ms"],
                        "gain_db": sample["gain_db"],
                    }
                    wire_levels = np.interp(wire_freq, corrected_axis, levels)
                    bins = np.clip(np.rint(9000 + 1250 * wire_levels), 0, 65535)
                    self.error = None
                    self.publish(bins.astype(int).tolist(), sample["updated_at"])
                previous = sample
                await asyncio.sleep(0.2)
            await worker
        finally:
            self.monitor.stop.set()
            await worker

    async def websocket(self, request):
        ws = web.WebSocketResponse(protocols=PROTOCOLS, heartbeat=20, max_msg_size=4096)
        if not ws.can_prepare(request).ok:
            raise web.HTTPBadRequest(text="WebSocket erwartet")
        await ws.prepare(request)
        queue = asyncio.Queue(maxsize=1)
        self.clients.add(queue)
        self.websockets.add(ws)

        async def send_frames():
            while not ws.closed:
                frame = await queue.get()
                await asyncio.wait_for(ws.send_bytes(frame), timeout=5)

        sender = asyncio.create_task(send_frames())
        try:
            # aiohttp requires receives to stay in the request handler.
            while not ws.closed and not sender.done():
                try:
                    message = await ws.receive(timeout=1)
                except asyncio.TimeoutError:
                    continue
                if message.type in {WSMsgType.CLOSE, WSMsgType.CLOSED, WSMsgType.ERROR}:
                    break
        finally:
            self.clients.discard(queue)
            self.websockets.discard(ws)
            sender.cancel()
            with suppress(asyncio.CancelledError, asyncio.TimeoutError, ConnectionError):
                await sender
            await ws.close()
        return ws


def make_app(args):
    spectrum = Spectrum(args)
    app = web.Application()

    async def start_reader(app):
        reader = asyncio.create_task(spectrum.read_rtl())
        try:
            yield
        finally:
            reader.cancel()
            with suppress(asyncio.CancelledError):
                await reader

    async def close_websockets(app):
        await asyncio.gather(*(ws.close() for ws in tuple(spectrum.websockets)))

    async def index(request):
        return web.Response(text=INDEX_HTML, content_type="text/html",
                            headers={"Cache-Control": "no-cache"})

    async def status(request):
        return web.json_response(spectrum.status(), headers={"Cache-Control": "no-store"})

    async def android_spectrum(request):
        status = spectrum.status()
        bins = spectrum.latest_bins if status["live"] else []
        return web.json_response({
            "source": status["source"],
            "online": status["live"],
            "detail": status["message"] or "",
            "start_khz": BAND_START // 1000,
            "span_khz": BAND_WIDTH // 1000,
            "bins": bins,
            "signals": estimate_signals(bins),
        }, headers={"Cache-Control": "no-store"})

    app.cleanup_ctx.append(start_reader)
    app.on_shutdown.append(close_websockets)
    app.router.add_get("/", index)
    app.router.add_get("/api/status", status)
    app.router.add_get("/api/spectrum", android_spectrum)
    app.router.add_get("/wb/fft", spectrum.websocket)
    return app


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rtl-device", type=int, default=0)
    parser.add_argument("--rtl-gain", type=float, default=20)
    parser.add_argument("--listen", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8096)
    args = parser.parse_args()
    if args.rtl_device < 0 or not math.isfinite(args.rtl_gain):
        parser.error("Ungültiger RTL-Geräteindex oder Gain")
    return args


INDEX_HTML = r'''<!doctype html>
<html lang="de">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>QO-100 Lokalspektrum</title>
<style>
  :root { color-scheme: dark; font: 16px system-ui, sans-serif; background: #101713; color: #e3efe7; }
  body { margin: 0; }
  main { max-width: 1080px; margin: 0 auto; padding: clamp(16px, 4vw, 42px); }
  h1 { margin: 0 0 8px; font-size: clamp(22px, 4vw, 32px); }
  p { margin: 0 0 18px; color: #b2c9ba; }
  canvas { width: 100%; height: clamp(230px, 52vh, 480px); display: block;
    background: #0d1610; border: 1px solid #345044; border-radius: 12px; }
</style>
<main>
  <h1>QO-100 Lokalspektrum</h1>
  <p id="status" role="status">Verbinde …</p>
  <canvas id="spectrum" role="img" aria-label="QO-100-DATV-Spektrum von 10.490,5 bis 10.499,5 MHz"></canvas>
</main>
<script>
"use strict";
const canvas = document.querySelector("#spectrum");
const statusLine = document.querySelector("#status");
const ctx = canvas.getContext("2d");
const number = new Intl.NumberFormat("de-DE", {maximumFractionDigits: 1});
const frequency = new Intl.NumberFormat("de-DE", {maximumFractionDigits: 1, useGrouping: true});
const negativeRangeDb = 6;
const spaceBelowZero = 0.08;
const startMHz = 10490.5;
const stopMHz = 10499.5;
const minimumUpperDb = 15;
let levels = [];

function draw() {
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(w * ratio);
  canvas.height = Math.round(h * ratio);
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  const left = 38, right = w - 16, top = 18, bottom = h - 42;
  const limit = Math.max(minimumUpperDb, 3 * Math.ceil((Math.max(...levels) + 1) / 3));
  const px = fraction => left + fraction * (right - left);
  const py = level => {
    const position = level < 0
      ? spaceBelowZero * (1 + Math.max(-negativeRangeDb, level) / negativeRangeDb)
      : spaceBelowZero + (1 - spaceBelowZero) * level / limit;
    return bottom - position * (bottom - top);
  };
  ctx.font = "12px system-ui";
  ctx.strokeStyle = "#293e32";
  ctx.fillStyle = "#b2c9ba";
  ctx.textAlign = "right";
  for (let db = 0; db <= limit; db += 3) {
    const y = py(db);
    ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(right, y); ctx.stroke();
    ctx.fillText(db, left - 7, y + 4);
  }
  const ticks = w < 540 ? [0, 4.5, 9] : [0, 1.5, 3, 4.5, 6, 7.5, 9];
  for (const mhz of ticks) {
    const x = px(mhz / 9);
    ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, bottom); ctx.stroke();
    ctx.textAlign = mhz === 0 ? "left" : mhz === 9 ? "right" : "center";
    ctx.fillText(frequency.format(startMHz + mhz), x, bottom + 17);
  }
  ctx.textAlign = "center";
  ctx.fillText("Downlink (MHz)", px(.5), bottom + 34);
  ctx.textAlign = "left";
  ctx.fillText("dB über Rauschboden", left + 5, top + 14);
  if (!levels.length) return;
  const trace = new Path2D();
  levels.forEach((value, i) => {
    const x = px(i / (levels.length - 1)), y = py(value);
    if (i === 0) trace.moveTo(x, y); else trace.lineTo(x, y);
  });
  const area = new Path2D(trace);
  area.lineTo(right, bottom); area.lineTo(left, bottom); area.closePath();
  ctx.fillStyle = "#287e5060";
  ctx.fill(area);
  ctx.strokeStyle = "#87e1ab";
  ctx.lineWidth = 1.4;
  ctx.stroke(trace);
}

async function refresh() {
  try {
    const response = await fetch("/api/status", {cache: "no-store"});
    if (!response.ok) throw new Error("HTTP " + response.status);
    const data = await response.json();
    levels = data.levels ?? [];
    if (data.live && levels.length) {
      statusLine.textContent = "Live · RTL-SDR · Vollscan " + number.format(data.round_ms / 1000)
        + " s · Gain " + number.format(data.gain_db) + " dB"
        + " · " + data.calibration_status
        + (data.correction_khz == null ? "" : " · "
           + (data.correction_khz > 0 ? "+" : "") + number.format(data.correction_khz) + " kHz");
    } else {
      statusLine.textContent = data.message;
    }
  } catch (error) {
    levels = [];
    statusLine.textContent = "Verbindung zum Pi unterbrochen.";
  }
  draw();
  setTimeout(refresh, 200);
}

new ResizeObserver(draw).observe(canvas);
refresh();
</script>
'''


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    config = arguments()
    web.run_app(make_app(config), host=config.listen, port=config.port)
