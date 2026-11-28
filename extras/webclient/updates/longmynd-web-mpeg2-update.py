#!/usr/bin/env python3
"""MPEG-2-Video für die beiden Empfänger im Longmynd-Webdienst aktivieren."""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


SERVICE = "longmynd-web.service"
MARKER = "# Automatic MPEG-2 video conversion for browser HLS"


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Unbekannter Webdienst-Quellstand bei {old.splitlines()[0]!r}.")
    return source.replace(old, new, 1)


def update_web(source):
    if MARKER in source:
        return source

    start = source.index("def stream_command(")
    end = source.index("\n\nclass StatusPoller", start)
    command = source[start:end]
    command, count = re.subn(r"(def stream_command\([^)]*)(\):)", r"\1, mpeg2=False\2", command)
    if count != 1:
        raise ValueError("FFmpeg-Aufruf konnte nicht eindeutig angepasst werden.")
    command, count = re.subn(r"(def relay_ffmpeg_log\([^)]*)(\):)", r"\1, input_video\2", command)
    if count != 1:
        raise ValueError("FFmpeg-Protokoll konnte nicht eindeutig angepasst werden.")
    if "    if fallback_field is not None:" in command:
        command = replace_once(command, "    if fallback_field is not None:",
                               "    if fallback_field is not None and not mpeg2:")
    command = replace_once(command, " transcode or bake_hd:", " transcode or bake_hd or mpeg2:")
    command = replace_once(command, "        video_options = [\n            '-vf',video_filter,",
        """        if mpeg2:
            video_filter = 'bwdif=mode=send_frame:deint=interlaced,' + video_filter
        video_options = [
            '-vf',video_filter,""")
    command = replace_once(command, "        for line in pipe:\n", r"""        for line in pipe:
            if 'Output #0, hls,' in line:
                reading_output = True
            if not reading_output and not input_video:
                video = re.search(r'\sStream #0:\d+.*?: Video:\s+(\w+)', line)
                if video:
                    input_video.append(video[1])
""")
    source = source[:start] + MARKER + "\n" + command + source[end:]

    start = source.index("class Channel:")
    end = source.index("\n\ndef main():", start)
    channel = source[start:end]
    channel = replace_once(channel, "        self.transcode = transcode\n",
                           "        self.transcode = transcode\n        self.mpeg2 = False\n")
    channel = replace_once(channel, "            self.restart_at=now+0.7;",
                           "            self.mpeg2 = False\n            self.restart_at=now+0.7;")
    channel = replace_once(channel, "            if now-self.lost_since>=1.5:\n",
                           "            if now-self.lost_since>=1.5:\n                self.mpeg2 = False\n")
    channel = replace_once(channel, "        bake_hd = self.bake_hd(self.signature)\n",
                           "        self.input_video = []\n        bake_hd = self.bake_hd(self.signature)\n")
    channel, count = re.subn(r"(transcode=self.transcode, bake_hd=bake_hd[^\n)]*)\),",
                             r"\1, mpeg2=self.mpeg2),", channel)
    if count != 1:
        raise ValueError("Aufruf für den RX-Stream konnte nicht eindeutig angepasst werden.")
    channel, count = re.subn(r"(args=\(self.process.stderr, self.missing_size, self.vvc_output[^\n)]*)\),",
                             r"\1, self.input_video),", channel)
    if count != 1:
        raise ValueError("Log-Auswertung für den RX-Stream konnte nicht eindeutig angepasst werden.")

    channel = replace_once(channel, "                if detected is not None:\n",
        """                if detected is not None:
                    if detected[0][0] == 'mpeg2video' and not self.mpeg2:
                        self.input_video.append('mpeg2video')
""")
    channel = replace_once(channel, "            self.check_media_format(now)\n",
        """            self.check_media_format(now)
            if (self.input_video and not self.transcode and not self.bake_hd(self.signature)
                    and self.lost_since is None):
                mpeg2 = self.input_video[-1] == 'mpeg2video'
                if mpeg2 != self.mpeg2:
                    self.mpeg2 = mpeg2
                    self.retire(now)
                    self.restart_at = None
                    self.start_stream(now)
                    if mpeg2:
                        self.reason = 'MPEG-2-Video wird für den Browser umgewandelt …'
                        print(f'Kanal {self.index+1}: MPEG-2-Video → H.264.', flush=True)
                    return
""")
    return source[:start] + channel + source[end:]


def installed_web():
    command = subprocess.check_output(
        ["systemctl", "show", SERVICE, "-p", "ExecStart", "--value"], text=True)
    paths = {Path(value).resolve() for value in
             re.findall(r"/[^\s;{}]+/longmynd-browser-[^\s;{}]+\.py", command)
             if Path(value).is_file()}
    if len(paths) != 1:
        raise ValueError(f"Python-Datei von {SERVICE} nicht eindeutig gefunden. Pfad mit --web angeben.")
    return paths.pop()


def install(path, source):
    metadata = path.stat()
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8",
                                     prefix=".longmynd-mpeg2-", delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(source)
            handle.close()
            os.chown(temporary, metadata.st_uid, metadata.st_gid)
            shutil.copymode(path, temporary)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, help="Python-Datei des Webdienstes")
    args = parser.parse_args()
    try:
        path = (args.web or installed_web()).resolve(strict=True)
        original = path.read_text(encoding="utf-8")
        updated = update_web(original)
        if updated == original:
            print("MPEG-2-Erweiterung ist bereits installiert.")
            return
        compile(updated, str(path), "exec")
        encoders = subprocess.check_output(["ffmpeg", "-hide_banner", "-encoders"], text=True)
        if not re.search(r"^\s*V\S*\s+libx264\s", encoders, re.MULTILINE):
            raise ValueError("Diese FFmpeg-Installation bietet keinen H.264-Encoder libx264.")
        install(path, updated)
        print("Aktualisiert:", path)
    except (OSError, ValueError, SyntaxError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"MPEG-2-Update abgebrochen: {error}\n")


if __name__ == "__main__":
    main()
