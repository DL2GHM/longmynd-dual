"""Shared AV1 transport stream route for Longmynd Mobil. GPL-3.0-or-later."""
import asyncio
import logging
import time
from pathlib import Path


LOG = logging.getLogger("longmynd-mobile")
REMUX = Path(__file__).with_name("longmynd-av1-remux")

VIDEO_CODECS = {0x01: "mpeg1video", 0x02: "mpeg2video", 0x10: "mpeg4",
                0x1b: "h264", 0x24: "hevc", 0x33: "vvc"}


def receiver_codec(ts, av1):
    if av1:
        return "av1"
    for entry in ts.get("PIDs") or ():
        if isinstance(entry, list) and len(entry) >= 2 and type(entry[1]) is int:
            codec = VIDEO_CODECS.get(entry[1])
            if codec:
                return codec
    return None


def valid_crc(data):
    crc = 0xffffffff
    for byte in data:
        crc ^= byte << 24
        for _ in range(8):
            crc = ((crc << 1) ^ (0x04c11db7 if crc & 0x80000000 else 0)) & 0xffffffff
    return crc == 0


class Sections:
    """Collect a repeated PSI section across TS packets."""
    def __init__(self):
        self.counter = None
        self.buffer = bytearray()

    def feed(self, payload, start, counter):
        if self.counter == counter:
            return []
        if self.counter is not None and counter != ((self.counter + 1) & 15):
            self.buffer.clear()
        self.counter = counter
        if start:
            if not payload or payload[0] >= len(payload):
                self.buffer.clear()
                return []
            head = 1 + payload[0]
            complete = self.consume(payload[1:head]) if self.buffer else []
            self.buffer.clear()
            return complete + self.consume(payload[head:])
        return self.consume(payload) if self.buffer else []

    def consume(self, payload):
        self.buffer.extend(payload)
        sections = []
        while len(self.buffer) >= 3 and self.buffer[0] != 255:
            size = 3 + ((self.buffer[1] & 15) << 8) + self.buffer[2]
            if not 8 <= size <= 1024:
                self.buffer.clear()
                break
            if len(self.buffer) < size:
                break
            section = bytes(self.buffer[:size])
            del self.buffer[:size]
            if section[5] & 1 and valid_crc(section):
                sections.append(section)
        if self.buffer and self.buffer[0] == 255:
            self.buffer.clear()
        return sections


class Av1Probe:
    def __init__(self):
        self.pat = Sections()
        self.pmts = {}
        self.programs = {}
        self.tables = {}
        self.av1 = None
        self.private = {}
        self.seen = {}
        self.streams = {}
        self.video_codec = None

    @staticmethod
    def packets(pid, section, counter):
        data = b"\0" + section
        parts = [data[i:i + 184] for i in range(0, len(data), 184)]
        return b"".join(bytes((0x47, (0x40 if index == 0 else 0) | (pid >> 8),
                               pid & 255, 0x10 | ((counter - len(parts) + index + 1) & 15)))
                        + payload.ljust(184, b"\xff")
                        for index, payload in enumerate(parts))

    def header(self, pmt):
        # A new demuxer can join between PAT and PMT repetitions. Seed the
        # tables so it knows this PID before attempting to guess its codec.
        return self.tables[0] + self.tables[pmt]

    def feed(self, data):
        for start in range(0, len(data) - 187, 188):
            if data[start] != 0x47 or data[start + 1] & 0x80:
                continue
            pid = ((data[start + 1] & 31) << 8) | data[start + 2]
            reader = self.pat if pid == 0 else self.pmts.get(pid)
            control = data[start + 3] >> 4
            if control not in (1, 3) or (reader is None and pid not in self.private):
                continue
            offset = start + (5 + data[start + 4] if control & 2 else 4)
            if offset >= start + 188:
                continue
            if reader is None:
                if not self.av1 and not self.video_codec and data[start+1] & 64:
                    payload = data[offset:start+188]
                    if len(payload) >= 4 and payload[:3] == b"\0\0\1":
                        stream_id = payload[3]
                        if stream_id == 0xbd or 0xe0 <= stream_id <= 0xef:
                            self.seen[pid] = stream_id
                continue
            for section in reader.feed(data[offset:start + 188],
                                       bool(data[start + 1] & 64), data[start + 3] & 15):
                if pid == 0 and section[0] == 0 and len(section) >= 12:
                    self.tables[0] = self.packets(0, section, reader.counter)
                    pids = {((section[i + 2] & 31) << 8) | section[i + 3]
                            for i in range(8, len(section) - 7, 4)
                            if section[i] or section[i + 1]}
                    self.pmts = {p: self.pmts.get(p, Sections()) for p in sorted(pids)[:16]}
                    self.programs = {p: item for p, item in self.programs.items() if p in self.pmts}
                    self.tables = {p: data for p, data in self.tables.items() if p == 0 or p in self.pmts}
                    self.streams = {p:v for p,v in self.streams.items() if p in self.pmts}
                    self.select()
                elif section[0] == 2 and len(section) >= 16:
                    self.tables[pid] = self.packets(pid, section, reader.counter)
                    if self.programs.get(pid) != section:
                        self.programs[pid] = section
                        self.streams[pid] = list(self.entries(section))
                        self.select()
        return self.av1

    def select(self):
        private = {}
        declared = []
        self.video_codec = None
        for pmt, entries in self.streams.items():
            section = self.programs[pmt]
            for pid, kind, registration in entries:
                if kind in VIDEO_CODECS:
                    self.video_codec = self.video_codec or VIDEO_CODECS[kind]
                identity = (pmt,section[3:5],pid)
                if registration == b"AV01":
                    declared.append(identity)
                elif kind in (6, 0x46, 0x80, 0xd1) and registration is None:
                    private[pid] = identity + (section,)
        self.seen = {pid:sid for pid,sid in self.seen.items() if private.get(pid) == self.private.get(pid)}
        self.private = private
        self.av1 = min(declared) if declared else None

    @staticmethod
    def entries(section):
        pos = 12 + ((section[10] & 15) << 8) + section[11]
        end = len(section) - 4
        while pos + 5 <= end:
            kind = section[pos]
            pid = ((section[pos + 1] & 31) << 8) | section[pos + 2]
            desc = pos + 5
            size = ((section[pos + 3] & 15) << 8) + section[pos + 4]
            pos = desc + size
            if pos > end:
                return
            registration = None
            while desc + 2 <= pos:
                length = section[desc + 1]
                next_desc = desc + 2 + length
                if next_desc > pos:
                    break
                if section[desc] == 5 and length >= 4:
                    registration = section[desc+2:desc+6]
                desc = next_desc
            yield pid, kind, registration


async def read_box(reader):
    header = await reader.readexactly(8)
    size = int.from_bytes(header[:4], "big")
    if not 8 <= size <= 16 * 1024 * 1024:
        raise ValueError(f"MP4 box size {size} outside streaming limit")
    return header[4:], header + await reader.readexactly(size - 8)


class Av1Stream:
    def __init__(self, number, clients, publish):
        self.number = number
        self.clients = clients
        self.publish = publish
        self.probe = Av1Probe()
        self.signature = None
        self.task = None
        self.tasks = set()
        self.input = None
        self.init = None
        self.fragment = None
        self.trial = None
        self.confirmed = None
        self.retry = {}
        self.last_packet = None

    def reset(self):
        if self.signature is not None:
            self.drop_clients()
        self.stop()
        self.probe = Av1Probe()
        self.signature = self.confirmed = None
        self.retry.clear()
        self.last_packet = None

    def status(self):
        return dict(av1_mode=("detected" if self.confirmed else "declared" if self.signature
                              else "testing" if self.trial else "ts"),
                    av1_fragment=self.fragment is not None,
                    stream_types=[f"{pid}:0x{kind:02x}" for entries in self.probe.streams.values()
                                  for pid,kind,_ in entries][:16])

    def drop_clients(self):
        for queue in self.clients:
            while not queue.empty():
                queue.get_nowait()
            queue.put_nowait(None)
        self.clients.clear()

    def stop(self):
        if self.task is not None:
            self.task.cancel()
            self.task = None
        self.input = self.init = self.fragment = self.trial = None

    def seed(self, queue):
        if self.init is not None:
            queue.put_nowait(self.init)
        if self.fragment is not None:
            queue.put_nowait(self.fragment)

    async def close(self):
        self.stop()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    def feed(self, data):
        now = time.monotonic()
        if self.last_packet is not None and now - self.last_packet > 2.5:
            self.reset()
        self.last_packet = now
        declared = self.probe.feed(data)
        private = self.probe.private
        if declared or self.probe.video_codec:
            self.confirmed = None
            if self.trial:
                self.stop()
        if self.confirmed and self.confirmed != private.get(self.confirmed[2]):
            self.confirmed = None
        if self.trial and self.trial != private.get(self.trial[2]):
            self.stop()
        signature = declared or (self.confirmed[:3] if self.confirmed else None)
        if signature != self.signature:
            self.signature = signature
            self.stop()
            self.drop_clients()
            LOG.info("Kanal %d: %s", self.number, "AV1 → MP4" if signature else "MPEG-TS")
        if signature is None:
            self.publish(data)
            if self.probe.video_codec or not self.probe.seen:
                return
            if self.task is None:
                self.retry = {k:v for k,v in self.retry.items() if k == private.get(k[2]) and v > now}
                # Try only one unidentified private PES at a time, preferring video PES.
                order = sorted(self.probe.seen, key=lambda p:self.probe.seen[p] == 0xbd)
                self.trial = next((private[p] for p in order if private[p] not in self.retry),None)
                if self.trial is None:
                    return
                LOG.info("Kanal %d: teste AV1 auf PID %d", self.number, self.trial[2])
        elif not self.clients and self.task is None:
            return
        if self.task is None:
            identity = signature or self.trial
            self.input = asyncio.Queue(maxsize=256)
            self.input.put_nowait(self.probe.header(identity[0]))
            self.task = asyncio.create_task(self.run(self.input, identity[2]))
            self.tasks.add(self.task)
            self.task.add_done_callback(self.tasks.discard)
        if self.input.full():
            if self.trial:
                self.retry[self.trial] = now + 30
            else:
                self.drop_clients()
            self.stop()
            LOG.warning("AV1-RX %d: Eingangspuffer voll", self.number)
        else:
            self.input.put_nowait(data)

    @staticmethod
    async def pump(writer, queue):
        try:
            while True:
                writer.write(await queue.get())
                await writer.drain()
        except (BrokenPipeError, ConnectionResetError):
            return

    def stop_idle(self, task):
        if self.task is task and not self.clients:
            self.stop()

    async def run(self, queue, pid):
        process = None
        writer = None
        current = asyncio.current_task()
        spawn = asyncio.create_task(asyncio.create_subprocess_exec(
            str(REMUX), str(pid), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE))
        try:
            try:
                process = await asyncio.shield(spawn)
            except asyncio.CancelledError:
                process = await spawn
                raise
            writer = asyncio.create_task(self.pump(process.stdin, queue))
            filetype = moof = None
            while True:
                kind, box = await asyncio.wait_for(read_box(process.stdout), timeout=24)
                if self.task is not current:
                    return
                if kind == b"ftyp":
                    filetype = box
                elif kind == b"moov" and filetype:
                    self.init = filetype + box
                    if not self.trial:
                        self.publish(self.init)
                elif kind == b"moof":
                    moof = box
                elif kind == b"mdat" and moof and self.init:
                    self.fragment = moof + box
                    moof = None
                    if self.trial:
                        # Commit only once the AV1 parser accepted the sequence
                        # and keyframe, and the muxer produced a full fragment.
                        self.confirmed = self.trial
                        self.signature = self.trial[:3]
                        self.trial = None
                        self.drop_clients()
                        LOG.info("Kanal %d: AV1 ohne Kennung bestätigt, PID %d", self.number, pid)
                        if not self.clients:
                            asyncio.get_running_loop().call_later(12, self.stop_idle, current)
                    else:
                        self.publish(self.fragment)
        except (asyncio.IncompleteReadError, asyncio.TimeoutError, OSError, ValueError) as error:
            LOG.warning("AV1-RX %d: %s", self.number, error)
        finally:
            if writer is not None:
                writer.cancel()
                await asyncio.gather(writer, return_exceptions=True)
            if process is not None:
                if process.returncode is None:
                    try:
                        process.kill()
                    except ProcessLookupError:
                        pass
                await process.communicate()
            if self.task is current:
                self.task = self.input = self.init = self.fragment = None
                if self.trial:
                    self.retry[self.trial] = time.monotonic() + 30
                    self.trial = None
                else:
                    if self.confirmed:
                        self.confirmed = self.signature = None
                    self.drop_clients()
