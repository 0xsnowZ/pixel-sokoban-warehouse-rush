#!/usr/bin/env python3
"""Master verified CC0 1.0 background tracks into seamlessly looping OGG Vorbis assets.

Provenance (both CC0 1.0 Universal / Public Domain, btahir/open-lofi v1.0.0):
  - Track 0 ("Warehouse Chill" -> assets/audio/bgm_lofi_shift.ogg):
      candlelit-at-70-bpm.mp3 (category: jazzhop)
  - Track 1 ("Industrial Pulse" -> assets/audio/bgm_industrial_pulse.ogg):
      almost-floating.mp3 (category: ambient-lofi)
"""

from __future__ import annotations

import io
import os
import subprocess
import urllib.request
import wave
import zipfile
from dataclasses import dataclass
import numpy as np

OPENLOFI_ZIP_URL = "https://github.com/btahir/open-lofi/releases/download/v1.0.0/openlofi.zip"
SAMPLE_RATE = 44100


@dataclass(frozen=True)
class TrackSpec:
    source_filename: str
    output_path: str
    t0_bounds: tuple[float, float]
    t1_bounds: tuple[float, float]
    xfade_sec: float
    target_rms_db: float = -17.5


TRACK_SPECS = [
    TrackSpec(
        source_filename="candlelit-at-70-bpm.mp3",
        output_path="assets/audio/bgm_lofi_shift.ogg",
        t0_bounds=(3.6, 6.2),
        t1_bounds=(106.5, 110.2),
        xfade_sec=3.385,
    ),
    TrackSpec(
        source_filename="almost-floating.mp3",
        output_path="assets/audio/bgm_industrial_pulse.ogg",
        t0_bounds=(7.2, 11.5),
        t1_bounds=(188.0, 194.5),
        xfade_sec=3.750,
    ),
]


class _HttpRangeFile(io.RawIOBase):
    """Seekable HTTP Range reader so only needed zip entries are fetched."""

    def __init__(self, url: str, total_size: int) -> None:
        self._url = url
        self._size = total_size
        self._pos = 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence == io.SEEK_SET:
            self._pos = offset
        elif whence == io.SEEK_CUR:
            self._pos += offset
        elif whence == io.SEEK_END:
            self._pos = self._size + offset
        return self._pos

    def tell(self) -> int:
        return self._pos

    def readinto(self, buffer: bytearray) -> int:
        if self._pos >= self._size:
            return 0
        end = min(self._size - 1, self._pos + len(buffer) - 1)
        req = urllib.request.Request(
            self._url,
            headers={"Range": f"bytes={self._pos}-{end}", "User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            chunk = resp.read()
        buffer[: len(chunk)] = chunk
        self._pos += len(chunk)
        return len(chunk)


def fetch_openlofi_sources(cache_dir: str, needed: set[str]) -> dict[str, str]:
    """Download missing CC0 source MP3 files via HTTP Range without storing full zip."""
    os.makedirs(cache_dir, exist_ok=True)
    paths = {name: os.path.join(cache_dir, name) for name in needed}
    missing = {name for name, path in paths.items() if not os.path.exists(path)}
    if not missing:
        return paths

    head = urllib.request.Request(OPENLOFI_ZIP_URL, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(head, timeout=20) as resp:
        final_url = resp.geturl()
        total_size = int(resp.headers["Content-Length"])

    reader = io.BufferedReader(_HttpRangeFile(final_url, total_size), buffer_size=256 * 1024)
    with zipfile.ZipFile(reader, "r") as zf:
        for entry in zf.namelist():
            base = os.path.basename(entry)
            if base in missing:
                with open(paths[base], "wb") as out_f:
                    out_f.write(zf.read(entry))
    return paths


def find_seamless_loop_bounds(raw: np.ndarray, spec: TrackSpec) -> tuple[int, int]:
    """Locate correlated end-tail -> pre-head beat windows for glitch-free wrapping."""
    mono = 0.5 * (raw[:, 0] + raw[:, 1])
    hop = SAMPLE_RATE // 100
    n_frames = len(mono) // hop
    env = np.sqrt(np.mean(mono[: n_frames * hop].reshape(n_frames, hop) ** 2, axis=1) + 1e-12)
    win = int(spec.xfade_sec * 100)

    best_score = -1e9
    best_t0, best_t1 = spec.t0_bounds[0], spec.t1_bounds[1]
    for t0 in np.arange(spec.t0_bounds[0], spec.t0_bounds[1], 0.02):
        i0 = int(round((t0 - spec.xfade_sec) * 100))
        if i0 < 50:
            continue
        e0 = env[i0 : i0 + win]
        e0n = (e0 - np.mean(e0)) / (np.std(e0) + 1e-9)
        for t1 in np.arange(spec.t1_bounds[0], spec.t1_bounds[1], 0.02):
            i1 = int(round((t1 - spec.xfade_sec) * 100))
            if i1 + win >= len(env):
                break
            e1 = env[i1 : i1 + win]
            e1n = (e1 - np.mean(e1)) / (np.std(e1) + 1e-9)
            corr = float(np.dot(e0n, e1n) / win)
            db_diff = abs(20.0 * np.log10((np.mean(e1) + 1e-9) / (np.mean(e0) + 1e-9)))
            score = corr - 0.04 * db_diff
            if score > best_score:
                best_score, best_t0, best_t1 = score, float(t0), float(t1)

    return int(round(best_t0 * SAMPLE_RATE)), int(round(best_t1 * SAMPLE_RATE))


def master_track(src_path: str, spec: TrackSpec, repo_root: str) -> None:
    """Decode, crossfade tail into pre-head, RMS-normalize, soft-limit, and encode OGG."""
    cmd = ["ffmpeg", "-v", "error", "-i", src_path, "-ac", "2", "-ar", str(SAMPLE_RATE), "-f", "f32le", "-"]
    raw = np.frombuffer(subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout, dtype=np.float32).reshape(-1, 2)

    s0, s1 = find_seamless_loop_bounds(raw, spec)
    xf_n = int(round(spec.xfade_sec * SAMPLE_RATE))
    pre_head = raw[s0 - xf_n : s0].copy()
    body = raw[s0:s1].copy()

    theta = np.linspace(0.0, np.pi * 0.5, xf_n, endpoint=False)[:, None]
    body[-xf_n:] = body[-xf_n:] * np.cos(theta) + pre_head * np.sin(theta)

    mono = 0.5 * (body[:, 0] + body[:, 1])
    cur_rms_db = 20.0 * np.log10(float(np.sqrt(np.mean(mono**2) + 1e-12)))
    mastered = body * (10.0 ** ((spec.target_rms_db - cur_rms_db) / 20.0))

    ceiling = 10.0 ** (-1.5 / 20.0)
    if float(np.max(np.abs(mastered))) > ceiling:
        thresh = 0.78
        over = np.abs(mastered) > thresh
        head = ceiling - thresh
        excess = np.maximum(0.0, np.abs(mastered) - thresh)
        mastered = np.where(over, np.sign(mastered) * (thresh + head * np.tanh(excess / head)), mastered)

    dst_ogg = os.path.join(repo_root, spec.output_path)
    tmp_wav = dst_ogg + ".tmp.wav"
    pcm16 = np.clip(np.round(mastered * 32767.0), -32768, 32767).astype(np.int16)
    with wave.open(tmp_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm16.tobytes())

    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", tmp_wav, "-af", "highpass=f=25", "-c:a", "libvorbis", "-q:a", "6", dst_ogg],
        check=True,
    )
    os.remove(tmp_wav)
    print(f"Mastered {spec.output_path} ({len(mastered) / SAMPLE_RATE:.2f}s)")


def main() -> None:
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sources = fetch_openlofi_sources("/tmp/bgm_candidates/openlofi", {s.source_filename for s in TRACK_SPECS})
    for spec in TRACK_SPECS:
        master_track(sources[spec.source_filename], spec, repo_root)


if __name__ == "__main__":
    main()
