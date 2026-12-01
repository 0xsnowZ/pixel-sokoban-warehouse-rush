#!/usr/bin/env python3
"""
Pixel Porter - Studio Sampled BGM Pipeline (FluidSynth + MIT MuseScore_General.sf3)
Builds expressive multi-track Standard MIDI arrangements and renders them through real
sampled acoustic & vintage electric instruments via FluidSynth, with seamless pre-rolled
loop boundaries and warm mastering.

Tracks generated:
1. assets/audio/bgm_lofi_shift.ogg ("Warehouse Chill" - 68 BPM Rhodes EP, Acoustic Bass,
   Nylon Guitar, Mellow Grand Piano melody, Warm Pad & Jazz Brush Kit)
2. assets/audio/bgm_industrial_pulse.ogg ("Industrial Pulse" - 64 BPM Mellow Grand Piano,
   Vibraphone, Slow Strings, Halo Pad & Fretless Bass twilight ambient chamber)
"""

import os
import math
import wave
import struct
import urllib.request
import subprocess
import numpy as np

SAMPLE_RATE = 44100
ASSETS_AUDIO_DIR = "/home/snowz/godot/assets/audio"
SF3_PATH = "/tmp/MuseScore_General.sf3"
SF3_URL = "https://ftp.osuosl.org/pub/musescore/soundfont/MuseScore_General/MuseScore_General.sf3"
PPQ = 480

os.makedirs(ASSETS_AUDIO_DIR, exist_ok=True)


def ensure_soundfont() -> str:
    if not os.path.exists(SF3_PATH) or os.path.getsize(SF3_PATH) < 10_000_000:
        print(f"Downloading MIT MuseScore_General.sf3 to {SF3_PATH}...")
        urllib.request.urlretrieve(SF3_URL, SF3_PATH)
    return SF3_PATH


# ==============================================================================
# Minimal Pure-Python Standard MIDI File (Format 1) Writer
# ==============================================================================

def _vlq(val: int) -> bytes:
    val = max(0, int(val))
    buf = [val & 0x7F]
    val >>= 7
    while val:
        buf.append((val & 0x7F) | 0x80)
        val >>= 7
    return bytes(reversed(buf))


class MidiTrackBuilder:
    def __init__(self, bpm: float):
        self.bpm = bpm
        # List of (tick, priority, raw_bytes)
        self.events: list[tuple[int, int, bytes]] = []

    def add_meta(self, tick: int, meta_type: int, payload: bytes) -> None:
        self.events.append((max(0, tick), 0, b"\xFF" + bytes([meta_type]) + _vlq(len(payload)) + payload))

    def set_tempo(self, tick: int, bpm: float) -> None:
        us_per_beat = int(round(60_000_000.0 / bpm))
        self.add_meta(tick, 0x51, struct.pack(">I", us_per_beat)[1:])

    def set_program(self, tick: int, ch: int, bank: int, program: int) -> None:
        t = max(0, tick)
        if bank >= 0:
            self.events.append((t, 1, bytes([0xB0 | ch, 0, bank & 0x7F])))
            self.events.append((t, 1, bytes([0xB0 | ch, 32, 0])))
        self.events.append((t, 2, bytes([0xC0 | ch, program & 0x7F])))

    def cc(self, tick: int, ch: int, controller: int, value: int) -> None:
        self.events.append((max(0, tick), 3, bytes([0xB0 | ch, controller & 0x7F, max(0, min(127, int(value)))])))

    def note(self, start_tick: int, dur_tick: int, ch: int, pitch: int, vel: int) -> None:
        s = max(0, int(start_tick))
        e = max(s + 10, int(start_tick + dur_tick))
        v = max(1, min(127, int(vel)))
        p = max(0, min(127, int(pitch)))
        self.events.append((s, 5, bytes([0x90 | ch, p, v])))
        self.events.append((e, 4, bytes([0x80 | ch, p, 0])))

    def to_midi_bytes(self) -> bytes:
        self.events.sort(key=lambda item: (item[0], item[1]))
        track_data = bytearray()
        last_tick = 0
        for tick, _prio, msg in self.events:
            delta = tick - last_tick
            last_tick = tick
            track_data += _vlq(delta)
            track_data += msg
        track_data += _vlq(0) + b"\xFF\x2F\x00"

        header = struct.pack(">4sIHHH", b"MThd", 6, 0, 1, PPQ)
        trk = struct.pack(">4sI", b"MTrk", len(track_data)) + bytes(track_data)
        return header + trk


def beats_to_ticks(beats: float) -> int:
    return int(round(beats * PPQ))


# ==============================================================================
# FluidSynth Rendering & Studio Tape Mastering
# ==============================================================================

def render_midi_to_stereo(midi_bytes: bytes, base_name: str, gain: float = 0.85, room_size: float = 0.72, rev_level: float = 0.45, chorus_depth: float = 1.6) -> tuple[np.ndarray, int]:
    mid_path = f"/tmp/{base_name}.mid"
    wav_path = f"/tmp/{base_name}_raw.wav"
    with open(mid_path, "wb") as f:
        f.write(midi_bytes)

    cmd = [
        "fluidsynth", "-niq", "-a", "file",
        "-F", wav_path,
        "-r", str(SAMPLE_RATE),
        "-g", f"{gain:.2f}",
        "-R", "1", "-C", "1",
        "-o", f"synth.reverb.room-size={room_size:.2f}",
        "-o", "synth.reverb.damp=0.52",
        "-o", "synth.reverb.width=0.78",
        "-o", f"synth.reverb.level={rev_level:.2f}",
        "-o", "synth.chorus.nr=3",
        "-o", f"synth.chorus.depth={chorus_depth:.2f}",
        "-o", "synth.chorus.level=0.35",
        SF3_PATH, mid_path,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    with wave.open(wav_path, "rb") as wf:
        sr = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float64).reshape(-1, 2).T / 32768.0

    for tmp_p in (mid_path, wav_path):
        if os.path.exists(tmp_p):
            os.remove(tmp_p)
    return arr, sr


def extract_preroll_seamless_loop(stereo: np.ndarray, preroll_bars: int, loop_bars: int, bar_dur_sec: float, sr: int = SAMPLE_RATE) -> np.ndarray:
    """
    Because FluidSynth rendered (preroll + loop + tail) continuously, bar 0 already contains the exact
    reverb & sustain decay coming from bar 31! Extracting [preroll : preroll + loop] plus blending
    any tail from [preroll + loop :] and smoothing a 40ms edge crossfade makes loops completely seamless.
    """
    preroll_n = int(round(preroll_bars * bar_dur_sec * sr))
    loop_n = int(round(loop_bars * bar_dur_sec * sr))

    # Extract main loop after preroll reverb settles
    end_idx = min(preroll_n + loop_n, stereo.shape[1])
    main = stereo[:, preroll_n:end_idx].copy()
    if main.shape[1] < loop_n:
        pad = np.zeros((2, loop_n - main.shape[1]), dtype=np.float64)
        main = np.hstack([main, pad])

    # Equal-power tiny 45ms loop-seam micro-crossfade across boundary (reverb is already continuous!)
    fade_n = min(int(0.045 * sr), loop_n // 16)
    alpha = np.linspace(0.0, 1.0, fade_n, endpoint=False, dtype=np.float64)
    w_in = np.sin(0.5 * math.pi * alpha) ** 2
    w_out = 1.0 - w_in
    seam_val = 0.5 * (main[:, 0:1] + main[:, -1:])
    main[:, :fade_n] = main[:, :fade_n] * w_in + seam_val * w_out
    main[:, -fade_n:] = main[:, -fade_n:] * w_out + seam_val * w_in
    return main


def master_studio_chill(stereo: np.ndarray, target_rms_db: float = -18.5, lp_cutoff: float = 7200.0, sr: int = SAMPLE_RATE) -> np.ndarray:
    """
    Warm studio mastering chain (zero-phase FFT EQ + subtle tape warmth + soft limiting):
    - Gentle lo-fi tape high shelf rolloff around 7.2kHz removes harsh brittle cymbal transients
    - Soft low warmth without boominess
    - Calibrated comfortable loudness (-18.5 dB RMS) so music shines clearly in gameplay & menus
    """
    n = stereo.shape[1]
    freqs = np.fft.rfftfreq(n, 1.0 / sr)

    hp = 1.0 / np.sqrt(1.0 + (28.0 / np.maximum(freqs, 1.0)) ** 4.0)
    hp[0] = 0.0
    lp = 1.0 / np.sqrt(1.0 + (freqs / lp_cutoff) ** 2.6)

    eq_db = np.zeros_like(freqs)
    # Warm low foundation around 90Hz (+0.8 dB), clean 235Hz boxy dip (-1.3 dB)
    eq_db += 0.8 * np.exp(-0.5 * ((np.log2(np.maximum(freqs, 10.0) / 90.0)) / 0.65) ** 2.0)
    eq_db += -1.3 * np.exp(-0.5 * ((np.log2(np.maximum(freqs, 10.0) / 235.0)) / 0.55) ** 2.0)
    # Natural warm Rhodes/piano body around 520-1200 Hz (+1.4 dB)
    eq_db += 1.4 * np.exp(-0.5 * ((np.log2(np.maximum(freqs, 10.0) / 720.0)) / 0.90) ** 2.0)

    curve = hp * lp * (10.0 ** (eq_db / 20.0))
    out = np.zeros_like(stereo)
    for ch in range(2):
        out[ch] = np.fft.irfft(np.fft.rfft(stereo[ch]) * curve, n=n)

    # Gentle analog tape harmonic glue
    out = np.tanh(out * 1.08) / 1.08

    mono = 0.5 * (out[0] + out[1])
    cur_rms = float(np.sqrt(np.mean(mono ** 2))) + 1e-12
    target_rms = 10.0 ** (target_rms_db / 20.0)
    out *= (target_rms / cur_rms)

    ceiling = 10.0 ** (-4.5 / 20.0)
    peak = float(np.max(np.abs(out)))
    if peak > ceiling:
        out = ceiling * np.tanh(out / ceiling)

    # Re-apply micro seam match after soft saturation
    fade_n = min(int(0.015 * sr), n // 32)
    edge = 0.5 * (out[:, 0:1] + out[:, -1:])
    ramp = np.linspace(0.0, 1.0, fade_n, endpoint=True, dtype=np.float64)
    out[:, :fade_n] = edge * (1.0 - ramp) + out[:, :fade_n] * ramp
    out[:, -fade_n:] = out[:, -fade_n:] * (1.0 - ramp) + edge * ramp
    return out.astype(np.float32)


def export_audio_to_ogg(stereo_data: np.ndarray, sr: int, base_filename: str) -> None:
    wav_path = f"/tmp/{base_filename}.wav"
    ogg_path = os.path.join(ASSETS_AUDIO_DIR, f"{base_filename}.ogg")

    int_data = (stereo_data * 32767.0).clip(-32768, 32767).astype(np.int16)
    interleaved = np.empty((int_data.shape[1] * 2,), dtype=np.int16)
    interleaved[0::2] = int_data[0]
    interleaved[1::2] = int_data[1]

    with wave.open(wav_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(interleaved.tobytes())

    cmd = ["ffmpeg", "-y", "-i", wav_path, "-c:a", "libvorbis", "-q:a", "6", ogg_path]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(wav_path):
        os.remove(wav_path)
    sz = os.path.getsize(ogg_path)
    print(f"Generated {ogg_path} ({sz / 1024:.1f} KB)")


# ==============================================================================
# TRACK 1: "Warehouse Chill" — Real Sampled Rhodes, Upright Bass, Guitar & Brushes
# ==============================================================================

def generate_lofi_track() -> tuple[np.ndarray, int]:
    rng = np.random.default_rng(701)
    bpm = 68.0
    beat_dur = 60.0 / bpm
    bar_dur = beat_dur * 4.0
    loop_bars = 32
    preroll_bars = 2

    m = MidiTrackBuilder(bpm)
    m.set_tempo(0, bpm)

    # Channel setup using real sampled instruments from MuseScore_General.sf3
    # Ch 0: Warm Fender Rhodes EP
    m.set_program(0, 0, 0, 4)     # Tine Electric Piano
    m.cc(0, 0, 10, 48)            # Left warm stereo balance
    m.cc(0, 0, 91, 68)            # Reverb send
    m.cc(0, 0, 93, 42)            # Gentle chorus width

    # Ch 1: Mellow Grand Piano (singing melody)
    m.set_program(0, 1, 8, 0)     # Mellow Grand Piano
    m.cc(0, 1, 10, 82)            # Right balance
    m.cc(0, 1, 91, 76)            # Lush hall send

    # Ch 2: Acoustic Upright Bass
    m.set_program(0, 2, 0, 32)    # Acoustic Bass
    m.cc(0, 2, 10, 64)            # Center mono weight
    m.cc(0, 2, 91, 18)            # Dry clean bass

    # Ch 3: Nylon String Guitar (delicate fingerpicking)
    m.set_program(0, 3, 0, 24)    # Nylon String Guitar
    m.cc(0, 3, 10, 32)            # Left acoustic pocket
    m.cc(0, 3, 91, 64)

    # Ch 4: Warm Pad (subtle cushion underneath)
    m.set_program(0, 4, 0, 89)    # Warm Pad
    m.cc(0, 4, 10, 94)            # Wide right pad halo
    m.cc(0, 4, 91, 86)

    # Ch 9: Real Sampled Jazz Brush Drum Kit
    m.set_program(0, 9, 128, 40)  # Brush Kit
    m.cc(0, 9, 91, 40)

    # 32-Bar Warm Lo-Fi Jazz Progression: (Rhodes voicing, Bass root, Bass pickup into next bar)
    chord_seq = [
        # Part A (Bars 0-7): Cozy evening arrival
        ([50, 57, 60, 64, 69], 38, 40),  # Dm9
        ([43, 53, 57, 62, 67], 43, 45),  # G9sus4
        ([48, 55, 59, 64, 67], 36, 38),  # Cmaj9
        ([45, 52, 57, 60, 64], 45, 43),  # Am7
        ([50, 57, 60, 64, 69], 38, 40),  # Dm9
        ([43, 53, 59, 64, 67], 43, 45),  # G13
        ([48, 55, 59, 64, 67], 36, 40),  # Cmaj9
        ([48, 55, 59, 62, 67], 40, 41),  # Cmaj9/E

        # Part B (Bars 8-15): Warm lift & melodic conversation
        ([53, 57, 60, 64, 69], 41, 40),  # Fmaj9
        ([52, 55, 59, 62, 67], 40, 38),  # Em7
        ([50, 57, 60, 64, 69], 38, 40),  # Dm9
        ([43, 53, 57, 62, 67], 43, 45),  # G9sus4
        ([53, 57, 60, 64, 69], 41, 41),  # Fmaj9
        ([53, 56, 60, 62, 67], 41, 43),  # Fm6/9 (nostalgic warm color)
        ([48, 55, 59, 64, 67], 36, 38),  # Cmaj9
        ([45, 52, 57, 60, 64], 45, 43),  # Am7

        # Part C (Bars 16-23): Gentle soulful bridge
        ([50, 57, 60, 64, 69], 38, 40),  # Dm9
        ([43, 53, 57, 62, 67], 43, 45),  # G9sus4
        ([48, 55, 59, 64, 67], 36, 38),  # Cmaj9
        ([45, 52, 57, 60, 64], 45, 46),  # Am7
        ([46, 53, 57, 60, 65], 46, 45),  # Bbmaj7
        ([53, 57, 60, 64, 69], 41, 43),  # Fmaj9
        ([50, 57, 60, 64, 69], 38, 40),  # Dm9
        ([43, 53, 59, 64, 67], 43, 41),  # G13

        # Part D (Bars 24-31): Floating half-time breather (brushes rest at 24-27)
        ([53, 57, 60, 64, 69], 41, 40),  # Fmaj9
        ([48, 55, 59, 64, 67], 36, 38),  # Cmaj9
        ([50, 57, 60, 64, 69], 38, 40),  # Dm9
        ([43, 53, 57, 62, 67], 43, 45),  # G9sus4
        ([53, 57, 60, 64, 69], 41, 43),  # Fmaj9
        ([43, 53, 59, 62, 67], 43, 45),  # G6
        ([48, 55, 59, 64, 67], 36, 40),  # Cmaj9
        ([45, 52, 57, 60, 64], 45, 40),  # Am7 -> leads home to Dm9
    ]

    melody_notes = [
        # Intro whisper (Bars 0-3)
        (0, 1.5, 1.5, 69, 54), (1, 0.5, 2.0, 67, 50),
        (2, 0.5, 1.3, 67, 54), (2, 2.5, 1.0, 69, 58), (3, 0.0, 2.2, 72, 62),
        # Part B main singing piano line (Bars 8-15)
        (8, 0.5, 1.3, 72, 64), (8, 2.5, 1.1, 71, 56), (9, 0.0, 2.3, 67, 60),
        (10, 0.5, 1.3, 69, 58), (10, 2.5, 1.1, 72, 64), (11, 0.0, 2.5, 71, 58),
        (12, 0.5, 1.3, 69, 60), (12, 2.5, 1.1, 72, 65), (13, 0.0, 2.2, 74, 66),
        (14, 0.5, 1.6, 72, 62), (14, 2.5, 1.1, 69, 56), (15, 0.0, 2.3, 67, 54),
        # Part C warm upper melody (Bars 16-23)
        (16, 0.5, 1.4, 76, 65), (16, 2.5, 1.1, 74, 58), (17, 0.0, 2.3, 72, 62),
        (18, 0.5, 1.3, 69, 58), (18, 2.5, 1.1, 67, 54), (19, 0.0, 2.4, 64, 52),
        (20, 0.5, 1.4, 69, 58), (20, 2.5, 1.1, 72, 64), (21, 0.0, 2.2, 74, 66),
        (22, 0.5, 1.6, 72, 62), (22, 2.5, 1.1, 69, 56), (23, 0.0, 2.4, 67, 54),
        # Part D spacious echo (Bars 25-30)
        (25, 1.5, 2.1, 72, 56), (27, 1.0, 2.4, 69, 52),
        (29, 1.0, 2.3, 67, 54), (30, 1.0, 2.6, 64, 48),
    ]

    total_render_bars = preroll_bars + loop_bars + 2
    for render_bar in range(total_render_bars):
        logical_bar = (render_bar - preroll_bars) % loop_bars
        chord, bass_root, bass_pickup = chord_seq[logical_bar]
        bar_tick = render_bar * 4 * PPQ
        is_breather = (24 <= logical_bar <= 27)
        is_intro = (logical_bar <= 1)

        # Clean sustain pedal press/lift inside Ch 0 Rhodes so harmonies breathe without clashing
        m.cc(bar_tick, 0, 64, 0)
        m.cc(bar_tick + 25, 0, 64, 110)
        m.cc(bar_tick + int(3.85 * PPQ), 0, 64, 0)

        # 1. Warm Rhodes rolled chord (human finger roll ~20ms/note)
        for ni, pitch in enumerate(chord):
            roll = beats_to_ticks(0.03 * ni) + int(rng.integers(-6, 9))
            vel = int(60 - ni * 3 + rng.integers(-4, 5))
            dur = beats_to_ticks(3.55 if not is_breather else 3.80)
            m.note(bar_tick + roll, dur, 0, pitch, vel)

        # Gentle Rhodes ghost chord touch on beat 2.5 on off-bars
        if not is_breather and (logical_bar % 2 == 1):
            sub_t = bar_tick + beats_to_ticks(2.5)
            for ni, pitch in enumerate(chord[1:4]):
                m.note(sub_t + beats_to_ticks(0.025 * ni), beats_to_ticks(1.1), 0, pitch, int(44 - ni * 3))

        # 2. Nylon Acoustic Guitar delicate fingerpicked notes (Bars 8-23 & 28-31)
        if not is_intro and not is_breather:
            arp = [(1.5, chord[1], 48), (2.25, chord[2], 42), (3.25, chord[3], 46)]
            for b_off, g_pitch, g_vel in arp:
                m.note(bar_tick + beats_to_ticks(b_off) + int(rng.integers(-8, 10)), beats_to_ticks(1.3), 3, g_pitch + 12 if g_pitch < 55 else g_pitch, g_vel + int(rng.integers(-4, 5)))

        # 3. Acoustic Upright Bass groove with gentle pickup lead-ins
        m.note(bar_tick + int(rng.integers(-5, 6)), beats_to_ticks(2.1 if not is_breather else 3.4), 2, bass_root, 70)
        if not is_breather:
            m.note(bar_tick + beats_to_ticks(2.5) + int(rng.integers(-4, 6)), beats_to_ticks(0.95), 2, bass_root + 7 if (logical_bar % 2 == 0) else bass_root, 58)
            if logical_bar % 2 == 1:
                m.note(bar_tick + beats_to_ticks(3.5) + int(rng.integers(-4, 6)), beats_to_ticks(0.45), 2, bass_pickup, 52)

        # 4. Warm Pad background cushion (bars 8-31 soft long swell)
        if logical_bar >= 4:
            for p_note in chord[1:4]:
                m.note(bar_tick + 20, beats_to_ticks(3.85), 4, p_note, 34 if is_breather else 30)

        # 5. Jazz Brush Drums (gentle brushed jazz kick + snare swish + swung closed hat)
        if not is_intro and not is_breather:
            # Soft jazz wool kick on beats 0 & 2.5
            m.note(bar_tick, beats_to_ticks(0.35), 9, 36, 52 + int(rng.integers(-4, 5)))
            m.note(bar_tick + beats_to_ticks(2.5), beats_to_ticks(0.30), 9, 36, 40 + int(rng.integers(-4, 5)))
            # Feather-soft Brush snare tap/swish on beat 1 & 3
            for sb in (1.0, 3.0):
                m.note(bar_tick + beats_to_ticks(sb) + int(rng.integers(-6, 8)), beats_to_ticks(0.28), 9, 38, 38 + int(rng.integers(-4, 4)))
            # Swung brush ride / soft closed brush tick
            for step in range(8):
                swing = 0.08 if (step % 2 == 1) else 0.0
                vel_h = 30 if (step % 2 == 0) else 20
                m.note(bar_tick + beats_to_ticks(step * 0.5 + swing) + int(rng.integers(-4, 6)), beats_to_ticks(0.22), 9, 42 if step % 4 != 0 else 51, vel_h)

        # 6. Lyrical Mellow Grand Piano Melody matching logical_bar
        for mb, mbeat, mdur, mpitch, mvel in melody_notes:
            if mb == logical_bar:
                n_tick = bar_tick + beats_to_ticks(mbeat) + int(rng.integers(-8, 10))
                m.note(n_tick, beats_to_ticks(mdur), 1, mpitch, mvel + int(rng.integers(-4, 5)))

    raw_stereo, sr = render_midi_to_stereo(m.to_midi_bytes(), "lofi_shift_fs", gain=0.88, room_size=0.78, rev_level=0.58, chorus_depth=1.9)
    looped = extract_preroll_seamless_loop(raw_stereo, preroll_bars, loop_bars, bar_dur, sr)
    return master_studio_chill(looped, target_rms_db=-18.5, lp_cutoff=7000.0, sr=sr), sr


# ==============================================================================
# TRACK 2: "Industrial Pulse" — Real Mellow Grand Piano, Vibes, Strings & Halo
# ==============================================================================

def generate_industrial_track() -> tuple[np.ndarray, int]:
    rng = np.random.default_rng(702)
    bpm = 64.0
    beat_dur = 60.0 / bpm
    bar_dur = beat_dur * 4.0
    loop_bars = 32
    preroll_bars = 2

    m = MidiTrackBuilder(bpm)
    m.set_tempo(0, bpm)

    # Ch 0: Mellow Grand Piano (protagonist felt-piano chords & arpeggios)
    m.set_program(0, 0, 8, 0)     # Mellow Grand Piano
    m.cc(0, 0, 10, 62)
    m.cc(0, 0, 91, 74)            # Spacious hall reverb

    # Ch 1: Vibraphone (delicate glowing spatial chimes)
    m.set_program(0, 1, 0, 11)    # Vibraphone
    m.cc(0, 1, 10, 78)
    m.cc(0, 1, 91, 82)
    m.cc(0, 1, 93, 35)

    # Ch 2: Slow Strings Ensemble (warm organic chamber swell)
    m.set_program(0, 2, 0, 49)    # Strings Slow
    m.cc(0, 2, 10, 46)
    m.cc(0, 2, 91, 84)

    # Ch 3: Halo Pad (subtle atmospheric sheen)
    m.set_program(0, 3, 0, 94)    # Halo Pad
    m.cc(0, 3, 10, 82)
    m.cc(0, 3, 91, 88)

    # Ch 4: Fretless Bass (warm singing bottom anchor)
    m.set_program(0, 4, 0, 35)    # Fretless Bass
    m.cc(0, 4, 10, 64)
    m.cc(0, 4, 91, 22)

    # Ch 9: Soft Brush Kit (softest muffled heartbeat kick & airy cymbal wash only)
    m.set_program(0, 9, 128, 40)
    m.cc(0, 9, 91, 55)

    # 16 Two-Bar Meditative E Dorian / Gmaj9 Sections
    ambient_chords = [
        [40, 52, 55, 59, 62, 66],  # Em9
        [36, 48, 55, 59, 62, 67],  # Cmaj9
        [43, 50, 55, 59, 62, 66],  # Gmaj7
        [47, 54, 57, 62, 66, 69],  # Bm7sus4
        [45, 52, 57, 60, 64, 67],  # Am9
        [38, 50, 57, 60, 64, 66],  # D9sus
        [43, 50, 55, 59, 62, 66],  # Gmaj7
        [47, 54, 59, 62, 66, 69],  # Bm11
        [36, 48, 55, 59, 62, 67],  # Cmaj9
        [38, 50, 57, 62, 64, 69],  # D6/9
        [40, 52, 55, 59, 62, 66],  # Em9
        [47, 54, 57, 62, 66, 69],  # Bm11
        [36, 48, 55, 59, 62, 67],  # Cmaj9
        [45, 52, 57, 60, 64, 67],  # Am9
        [38, 50, 57, 60, 64, 66],  # D9sus
        [40, 52, 55, 59, 62, 66],  # Em9
    ]

    total_render_bars = preroll_bars + loop_bars + 2
    for r_bar in range(total_render_bars):
        l_bar = (r_bar - preroll_bars) % loop_bars
        c_idx = l_bar // 2
        is_first_of_pair = (l_bar % 2 == 0)
        chord = ambient_chords[c_idx]
        bar_tick = r_bar * 4 * PPQ

        if is_first_of_pair:
            # Clean sustain pedal cycle per 2-bar chord
            m.cc(bar_tick, 0, 64, 0)
            m.cc(bar_tick + 30, 0, 64, 115)
            m.cc(bar_tick + int(7.80 * PPQ), 0, 64, 0)

            # Warm Fretless bass root anchor
            m.note(bar_tick + 15, beats_to_ticks(7.4), 4, chord[0], 62)

            # Slow Strings + Halo Pad lush swell spanning 2 bars
            for idx_n, s_pitch in enumerate(chord[1:4]):
                m.note(bar_tick + 20, beats_to_ticks(7.85), 2, s_pitch, 34 - idx_n * 2)
            if c_idx % 2 == 0:
                m.note(bar_tick + 40, beats_to_ticks(7.80), 3, chord[3] + 12, 28)

            # Broken Mellow Grand Piano opening arpeggio
            for b_i, arp_beat in enumerate([0.0, 1.0, 2.0, 3.0]):
                p_pitch = chord[1 + (b_i % (len(chord) - 1))]
                if b_i == 3 and (c_idx % 2 == 0):
                    p_pitch += 12
                m.note(bar_tick + beats_to_ticks(arp_beat) + int(rng.integers(-6, 8)), beats_to_ticks(3.5), 0, p_pitch, 58 - b_i * 3)
        else:
            # Bar 2 of each 2-bar phrase: calm Vibraphone spatial answer + piano breathe
            if l_bar not in (15, 31):
                m.note(bar_tick + beats_to_ticks(1.5), beats_to_ticks(2.4), 1, chord[-1] + 12, 48)
                m.note(bar_tick + beats_to_ticks(3.0), beats_to_ticks(2.0), 1, chord[2] + 12, 40)
            if c_idx % 2 == 1 and l_bar != 31:
                m.note(bar_tick + beats_to_ticks(2.0), beats_to_ticks(2.2), 0, chord[3], 46)

        # Gentle heartbeat kick + rare soft ride cymbal kiss across mid movement (Bars 6-25)
        if 6 <= l_bar <= 25 and l_bar not in (14, 15):
            m.note(bar_tick, beats_to_ticks(0.4), 9, 36, 40)
            m.note(bar_tick + beats_to_ticks(2.0), beats_to_ticks(0.4), 9, 36, 30)
            if l_bar % 4 == 2:
                m.note(bar_tick, beats_to_ticks(1.5), 9, 51, 26)

    raw_stereo, sr = render_midi_to_stereo(m.to_midi_bytes(), "industrial_pulse_fs", gain=0.88, room_size=0.84, rev_level=0.58, chorus_depth=2.0)
    looped = extract_preroll_seamless_loop(raw_stereo, preroll_bars, loop_bars, bar_dur, sr)
    return master_studio_chill(looped, target_rms_db=-18.8, lp_cutoff=7400.0, sr=sr), sr


if __name__ == "__main__":
    import sys
    ensure_soundfont()
    lofi_only = "--lofi-only" in sys.argv
    ind_only = "--industrial-only" in sys.argv

    if not ind_only:
        print("Rendering 'Warehouse Chill' via FluidSynth + MuseScore_General.sf3...")
        lofi_audio, sr = generate_lofi_track()
        export_audio_to_ogg(lofi_audio, sr, "bgm_lofi_shift")

    if not lofi_only:
        print("Rendering 'Industrial Pulse' via FluidSynth + MuseScore_General.sf3...")
        ind_audio, sr = generate_industrial_track()
        export_audio_to_ogg(ind_audio, sr, "bgm_industrial_pulse")
    print("All studio sampled BGM tracks rendered cleanly!")
