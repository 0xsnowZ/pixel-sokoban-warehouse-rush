#!/usr/bin/env python3
"""
Pixel Porter - Studio-Grade Procedural Ambient & Lo-Fi BGM Generator
Generates 2 deeply calm, chilling, non-fatiguing, seamlessly looping pieces:
1. assets/audio/bgm_lofi_shift.ogg ("Warehouse Chill" - 68 BPM Lo-Fi Rhodes, felt bell motifs, warm analog pad, brushed percussion & velvet hall reverb)
2. assets/audio/bgm_industrial_pulse.ogg ("Industrial Pulse" - 72 BPM Deep Ambient Warehouse twilight with drifting glass pads, ping-pong marimba/kalimba echoes & spacious shimmer reverb)
"""

import os
import math
import wave
import subprocess
import numpy as np

SAMPLE_RATE = 44100
ASSETS_AUDIO_DIR = "/home/snowz/godot/assets/audio"
os.makedirs(ASSETS_AUDIO_DIR, exist_ok=True)


def midi_to_freq(m: float) -> float:
    return 440.0 * (2.0 ** ((m - 69.0) / 12.0))


def next_pow2(n: int) -> int:
    return 1 << (n - 1).bit_length()


def fft_band_filter(sig: np.ndarray, sr: int, hp_hz: float = 0.0, lp_hz: float = 20000.0, slope: float = 2.0) -> np.ndarray:
    """Zero-phase smooth frequency-domain filter for warm organic sculpting."""
    n = len(sig)
    spec = np.fft.rfft(sig)
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    gain = np.ones_like(freqs)
    if hp_hz > 0.0:
        # Smooth Butterworth-like high-pass magnitude curve
        ratio_hp = np.maximum(freqs, 1e-6) / hp_hz
        gain *= 1.0 / np.sqrt(1.0 + (1.0 / ratio_hp) ** (2.0 * slope))
        gain[0] = 0.0
    if lp_hz < sr * 0.49:
        ratio_lp = freqs / lp_hz
        gain *= 1.0 / np.sqrt(1.0 + ratio_lp ** (2.0 * slope))
    return np.fft.irfft(spec * gain, n=n).astype(np.float32)


def pink_noise(length: int, rng: np.random.Generator, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Generates warm 1/f pink noise via spectral weighting (zero harsh white-noise hiss)."""
    white = rng.standard_normal(length).astype(np.float32)
    spec = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(length, 1.0 / sr)
    scale = 1.0 / np.maximum(freqs, 20.0) ** 0.55
    scale[0] = 0.0
    pink = np.fft.irfft(spec * scale, n=length).astype(np.float32)
    std = float(np.std(pink)) + 1e-9
    return (pink / std).astype(np.float32)


def generate_velvet_ir(decay_sec: float = 2.5, damp_hz: float = 1950.0, sr: int = SAMPLE_RATE, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    """Synthesizes a lush, smooth, dark-damped stereo algorithmic hall impulse response."""
    rng = np.random.default_rng(seed)
    ir_len = int((decay_sec * 1.35) * sr)
    t = np.linspace(0.0, ir_len / sr, ir_len, endpoint=False, dtype=np.float32)

    # Gradual diffusion density swell + exponential RT60 decay
    env = (1.0 - np.exp(-t / 0.035)) * np.exp(-t * (6.9 / max(decay_sec, 0.2)))

    noise_l = rng.standard_normal(ir_len).astype(np.float32)
    noise_r = rng.standard_normal(ir_len).astype(np.float32)

    # Smooth early diffuse taps blended into lush uncorrelated late tail
    ir_l = noise_l * env
    ir_r = noise_r * env

    # Early reflections spread across stereo space
    early_l = [(0.017, 0.42), (0.029, 0.30), (0.043, 0.22), (0.061, 0.16)]
    early_r = [(0.021, 0.42), (0.034, 0.30), (0.051, 0.22), (0.068, 0.16)]
    for dt, g in early_l:
        idx = int(dt * sr)
        if idx < ir_len:
            ir_l[idx] += g
    for dt, g in early_r:
        idx = int(dt * sr)
        if idx < ir_len:
            ir_r[idx] += g

    # Dark velvet damping removes metallic high-frequency fizz
    ir_l = fft_band_filter(ir_l, sr, hp_hz=95.0, lp_hz=damp_hz, slope=1.8)
    ir_r = fft_band_filter(ir_r, sr, hp_hz=95.0, lp_hz=damp_hz, slope=1.8)

    # Normalize IR energy so wet level stays predictable
    rms = float(np.sqrt(0.5 * (np.sum(ir_l ** 2) + np.sum(ir_r ** 2)))) + 1e-9
    return (ir_l / rms).astype(np.float32), (ir_r / rms).astype(np.float32)


def apply_lush_stereo_reverb(left: np.ndarray, right: np.ndarray, wet_mix: float = 0.28, decay_sec: float = 2.6, damp_hz: float = 1950.0, sr: int = SAMPLE_RATE, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    """Convolves stereo signal with decorrelated warm velvet hall impulse response via FFT."""
    ir_l, ir_r = generate_velvet_ir(decay_sec=decay_sec, damp_hz=damp_hz, sr=sr, seed=seed)
    n_sig = len(left)
    n_ir = len(ir_l)
    n_fft = next_pow2(n_sig + n_ir - 1)

    spec_l = np.fft.rfft(left, n=n_fft)
    spec_r = np.fft.rfft(right, n=n_fft)
    spec_irl = np.fft.rfft(ir_l, n=n_fft)
    spec_irr = np.fft.rfft(ir_r, n=n_fft)

    # Subtle cross-blend feeds 26% opposite stereo channel into reverb for wide yet mono-safe depth
    wet_l = np.fft.irfft((spec_l * 0.74 + spec_r * 0.26) * spec_irl, n=n_fft)[:n_sig].astype(np.float32)
    wet_r = np.fft.irfft((spec_r * 0.74 + spec_l * 0.26) * spec_irr, n=n_fft)[:n_sig].astype(np.float32)

    dry_mix = 1.0 - wet_mix * 0.30
    return (left * dry_mix + wet_l * wet_mix).astype(np.float32), (right * dry_mix + wet_r * wet_mix).astype(np.float32)


def apply_stereo_ping_pong_delay(left: np.ndarray, right: np.ndarray, delay_sec: float, feedback: float = 0.38, wet: float = 0.32, damp_hz: float = 1750.0, sr: int = SAMPLE_RATE) -> tuple[np.ndarray, np.ndarray]:
    """Warm tape ping-pong delay with high-cut damping across echoes."""
    d_samples = int(delay_sec * sr)
    n = len(left)
    out_l = np.zeros(n, dtype=np.float32)
    out_r = np.zeros(n, dtype=np.float32)

    cur_l = fft_band_filter(left, sr, hp_hz=180.0, lp_hz=damp_hz, slope=1.5)
    cur_r = fft_band_filter(right, sr, hp_hz=180.0, lp_hz=damp_hz, slope=1.5)

    gain = wet
    for tap_idx in range(1, 7):
        shift = tap_idx * d_samples
        if shift >= n:
            break
        if tap_idx % 2 == 1:
            out_r[shift:] += cur_l[:-shift] * gain
        else:
            out_l[shift:] += cur_r[:-shift] * gain
        gain *= feedback
        cur_l = fft_band_filter(cur_l, sr, hp_hz=200.0, lp_hz=damp_hz * (0.86 ** tap_idx), slope=1.3)
        cur_r = fft_band_filter(cur_r, sr, hp_hz=200.0, lp_hz=damp_hz * (0.86 ** tap_idx), slope=1.3)

    return out_l, out_r


def make_seamless_loop(audio_stereo: np.ndarray, loop_samples: int, tail_samples: int) -> np.ndarray:
    """Wraps trailing reverb/notes circularly and symmetrically smooths the seam boundary."""
    main = audio_stereo[:, :loop_samples].copy()
    tail = audio_stereo[:, loop_samples:loop_samples + tail_samples]
    wrap_len = min(tail.shape[1], main.shape[1])
    main[:, :wrap_len] += tail[:, :wrap_len]

    # Symmetric overlap micro-blend across boundary for click-free Vorbis looping
    fade_len = min(int(0.030 * SAMPLE_RATE), loop_samples // 16)
    alpha = np.linspace(0.0, 1.0, fade_len, endpoint=False, dtype=np.float32)
    w_in = np.sin(0.5 * math.pi * alpha) ** 2
    w_out = 1.0 - w_in
    end_seg = main[:, -fade_len:].copy()
    start_seg = main[:, :fade_len].copy()
    seam_val = 0.5 * (start_seg[:, :1] + end_seg[:, -1:])
    main[:, :fade_len] = start_seg * w_in + seam_val * w_out
    main[:, -fade_len:] = end_seg * w_out + seam_val * w_in
    return main


def master_chill_stereo(stereo: np.ndarray, target_rms_db: float = -19.5, lp_cutoff: float = 5600.0, sr: int = SAMPLE_RATE) -> np.ndarray:
    """
    Circular zero-phase mastering chain:
    - Balances warm sub-bass (60-115Hz ~18-24%) with lush Rhodes/pad midrange and gentle airy top
    - Preserves sparkle above 2kHz so Godot's adaptive 650Hz->20.5kHz puzzle LPF blooms clearly
    - Keeps stereo width lush on headphones while remaining clean on mono speakers
    """
    n = stereo.shape[1]
    freqs = np.fft.rfftfreq(n, 1.0 / sr)

    # 1. Clean subsonic high-pass @ 30 Hz
    hp = 1.0 / np.sqrt(1.0 + (30.0 / np.maximum(freqs, 1.0)) ** 4.0)
    hp[0] = 0.0

    # 2. Silky analog tape head roll-off @ lp_cutoff
    lp = 1.0 / np.sqrt(1.0 + (freqs / lp_cutoff) ** 3.0)

    # 3. Musical tonal sculpting EQ (warm cushion sub + balanced mid + airy upper chime glow)
    eq_db = np.zeros_like(freqs)
    # Gentle cushion shelf around 75 Hz (-1.2 dB prevents sub bloat while preserving warmth)
    eq_db += -1.2 * (1.0 / (1.0 + (freqs / 75.0) ** 3.0))
    # Clean boxiness dip around 220 Hz (-1.4 dB)
    eq_db += -1.4 * np.exp(-0.5 * ((np.log2(np.maximum(freqs, 10.0) / 220.0)) / 0.50) ** 2.0)
    # Warm Rhodes & pad body around 460 Hz (+1.4 dB)
    eq_db += 1.4 * np.exp(-0.5 * ((np.log2(np.maximum(freqs, 10.0) / 460.0)) / 0.85) ** 2.0)
    # Airy harmonic chime brilliance around 2400 Hz (+2.2 dB -> rewards solving crates via Godot LPF!)
    eq_db += 2.2 * np.exp(-0.5 * ((np.log2(np.maximum(freqs, 10.0) / 2400.0)) / 0.75) ** 2.0)

    master_curve = (hp * lp * (10.0 ** (eq_db / 20.0))).astype(np.float32)

    out = np.zeros_like(stereo)
    for ch in range(2):
        spec = np.fft.rfft(stereo[ch])
        out[ch] = np.fft.irfft(spec * master_curve, n=n).astype(np.float32)

    # Gentle stereo glue (keep correlation naturally mono-safe ~0.42-0.55)
    mid = 0.5 * (out[0] + out[1])
    side = 0.5 * (out[0] - out[1])
    out[0] = mid + side * 0.78
    out[1] = mid - side * 0.78

    # Subtle warm tape saturation
    out = np.tanh(out * 1.12) / 1.12

    # Loudness matching to calm target RMS (-19.5 dB)
    mono = 0.5 * (out[0] + out[1])
    cur_rms = float(np.sqrt(np.mean(mono ** 2))) + 1e-12
    target_rms = 10.0 ** (target_rms_db / 20.0)
    out *= (target_rms / cur_rms)

    # Soft transparent brickwall limiter ceiling @ -3.5 dB
    ceiling = 10.0 ** (-3.5 / 20.0)
    peak = float(np.max(np.abs(out)))
    if peak > ceiling:
        out = ceiling * np.tanh(out / ceiling)

    # Guarantee smooth matching endpoint continuity
    fade_n = min(int(0.012 * sr), n // 32)
    edge = 0.5 * (out[:, 0:1] + out[:, -1:])
    ramp = np.linspace(0.0, 1.0, fade_n, endpoint=True, dtype=np.float32)
    out[:, :fade_n] = edge * (1.0 - ramp) + out[:, :fade_n] * ramp
    out[:, -fade_n:] = out[:, -fade_n:] * (1.0 - ramp) + edge * ramp
    return out.astype(np.float32)


# ==============================================================================
# TRACK 1: "Warehouse Chill" (68 BPM Deep Lo-Fi Rhodes & Felt Piano Soundscape)
# ==============================================================================

def synth_warm_rhodes_chord(chord_midi: list[int], duration_sec: float, sr: int = SAMPLE_RATE, rng: np.random.Generator | None = None, strum_ms: float = 28.0) -> tuple[np.ndarray, np.ndarray]:
    """Expressive vintage Rhodes chord with rolled finger strum, tape wow, warm tines & stereo tremolo."""
    n_samples = int(duration_sec * sr)
    t = np.linspace(0.0, duration_sec, n_samples, endpoint=False, dtype=np.float32)
    chord_l = np.zeros(n_samples, dtype=np.float32)
    chord_r = np.zeros(n_samples, dtype=np.float32)

    # Subtle tape wow pitch drift (~0.24 Hz)
    wow_lfo = 1.0 + 0.0012 * np.sin(2.0 * math.pi * 0.24 * t + (0.4 if rng is None else float(rng.uniform(0, 6.28))))

    # Slow hypnotic stereo tremolo (2.8 Hz gentle sway)
    trem_l = 1.0 + 0.08 * np.sin(2.0 * math.pi * 2.8 * t)
    trem_r = 1.0 + 0.08 * np.sin(2.0 * math.pi * 2.8 * t + 0.55 * math.pi)

    # Smooth tail fade-out on chord end so notes never click
    fade_out = np.minimum(1.0, (duration_sec - t) / 0.14)

    for i, midi_val in enumerate(chord_midi):
        delay_sec = i * (strum_ms / 1000.0)
        if rng is not None:
            delay_sec += float(rng.uniform(0.0, 0.008))
        start_idx = int(delay_sec * sr)
        if start_idx >= n_samples:
            continue

        t_note = t[:n_samples - start_idx]
        freq = midi_to_freq(midi_val)
        phase = 2.0 * math.pi * np.cumsum(freq * wow_lfo[:len(t_note)]) / sr

        attack = np.minimum(1.0, t_note / 0.022)
        env1 = np.exp(-t_note / 2.9) * attack
        env2 = np.exp(-t_note / 1.4) * attack
        env3 = np.exp(-t_note / 0.65) * attack
        env_tine = np.exp(-t_note / 0.045) * np.minimum(1.0, t_note / 0.008)

        # Warm electric piano spectrum: rich fundamental + warm 2nd + soft 3rd + delicate felt tine kiss
        h1 = np.sin(phase) * env1
        h2 = 0.38 * np.sin(2.0 * phase) * env2
        h3 = 0.12 * np.sin(3.0 * phase) * env3
        tine = 0.035 * np.sin(5.92 * phase) * env_tine

        # Velocity softens slightly across higher extensions for velvet voicing
        vel = 1.0 - 0.06 * i
        note_wave = (h1 + h2 + h3 + tine) * vel * fade_out[start_idx:]

        pan = 0.5 + 0.24 * math.sin(i * 1.45)
        chord_l[start_idx:] += note_wave * (1.0 - pan)
        chord_r[start_idx:] += note_wave * pan

    chord_l = np.tanh(chord_l * 0.62) * trem_l
    chord_r = np.tanh(chord_r * 0.62) * trem_r
    return chord_l.astype(np.float32), chord_r.astype(np.float32)


def synth_warm_pad_chord(chord_midi: list[int], duration_sec: float, sr: int = SAMPLE_RATE) -> tuple[np.ndarray, np.ndarray]:
    """Lush, low-profile warm analog pad gliding softly behind the Rhodes."""
    n_samples = int(duration_sec * sr)
    t = np.linspace(0.0, duration_sec, n_samples, endpoint=False, dtype=np.float32)
    env = np.minimum(1.0, t / 1.1) * np.minimum(1.0, (duration_sec - t) / 1.2)
    pad_l = np.zeros(n_samples, dtype=np.float32)
    pad_r = np.zeros(n_samples, dtype=np.float32)

    for i, midi_val in enumerate(chord_midi[1:4]):  # Warm mid-voicing notes (excludes deep root)
        freq = midi_to_freq(midi_val)
        w1 = np.sin(2.0 * math.pi * freq * 0.9985 * t)
        w2 = np.sin(2.0 * math.pi * freq * 1.0015 * t + 0.7)
        w3 = 0.22 * np.sin(2.0 * math.pi * freq * 2.0 * t)
        note = 0.5 * (w1 + w2) + w3
        pan = 0.5 + 0.30 * math.cos(i * 1.9)
        pad_l += note * (1.0 - pan)
        pad_r += note * pan

    return (pad_l * env * 0.14).astype(np.float32), (pad_r * env * 0.14).astype(np.float32)


def synth_round_upright_bass(midi_val: float, duration_sec: float, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Warm damped upright/finger bass that sits gently under chords without overpowering."""
    n_samples = int(duration_sec * sr)
    t = np.linspace(0.0, duration_sec, n_samples, endpoint=False, dtype=np.float32)
    freq = midi_to_freq(midi_val)
    attack = np.minimum(1.0, t / 0.032)
    release = np.minimum(1.0, (duration_sec - t) / 0.12)
    env = attack * release * np.exp(-t / 2.2)

    # Warm wood fundamental + rich 2nd harmonic (makes bass audible on small mobile speakers too!)
    w1 = 0.72 * np.sin(2.0 * math.pi * freq * t)
    w2 = 0.38 * np.sin(2.0 * math.pi * 2.0 * freq * t) * np.exp(-t / 1.1)
    w3 = 0.10 * np.sin(2.0 * math.pi * 3.0 * freq * t) * np.exp(-t / 0.45)
    return (np.tanh((w1 + w2 + w3) * 1.1) * env * 0.15).astype(np.float32)


def synth_felt_bell_note(midi_val: float, duration_sec: float, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Warm felt-mallet bell / celesta note with soft acoustic warmth and zero harsh click."""
    n_samples = int(duration_sec * sr)
    t = np.linspace(0.0, duration_sec, n_samples, endpoint=False, dtype=np.float32)
    freq = midi_to_freq(midi_val)
    attack = np.minimum(1.0, t / 0.025)
    release = np.minimum(1.0, (duration_sec - t) / 0.15)
    env = attack * release * np.exp(-t / 1.45)
    w = (
        np.sin(2.0 * math.pi * freq * t)
        + 0.28 * np.sin(2.0 * math.pi * 2.0 * freq * t) * np.exp(-t / 0.75)
        + 0.06 * np.sin(2.0 * math.pi * 3.0 * freq * t) * np.exp(-t / 0.25)
    )
    return (w * env * 0.065).astype(np.float32)


def generate_lofi_track() -> tuple[np.ndarray, int]:
    rng = np.random.default_rng(101)
    bpm = 68.0  # Deep relaxed groove (slower & calmer than 74 BPM)
    sr = SAMPLE_RATE
    beat_dur = 60.0 / bpm
    bar_dur = beat_dur * 4.0
    total_bars = 32
    loop_samples = int(total_bars * bar_dur * sr)
    tail_samples = int(4.5 * sr)
    total_samples = loop_samples + tail_samples

    left = np.zeros(total_samples, dtype=np.float32)
    right = np.zeros(total_samples, dtype=np.float32)
    lead_l = np.zeros(total_samples, dtype=np.float32)
    lead_r = np.zeros(total_samples, dtype=np.float32)

    # 32-Bar Peaceful Nocturnal Lo-Fi Progression (with warm sub-octave upright bass roots 36-46!)
    chord_seq = [
        # Part A (Bars 0-7): Quiet dusk in the warehouse
        ([50, 57, 60, 64, 69], 38),  # Dm9
        ([43, 55, 60, 62, 67], 43),  # G9sus4
        ([48, 55, 59, 62, 67], 36),  # Cmaj9
        ([45, 55, 60, 64, 67], 45),  # Am11
        ([50, 57, 60, 64, 69], 38),  # Dm9
        ([43, 55, 59, 62, 67], 43),  # G13sus4/G6
        ([48, 55, 59, 62, 67], 36),  # Cmaj9
        ([40, 52, 55, 59, 64], 40),  # Em7

        # Part B (Bars 8-15): Warm lift & mellow chime dialogue
        ([53, 57, 60, 64, 69], 41),  # Fmaj9
        ([52, 55, 59, 62, 67], 40),  # Em9
        ([50, 57, 60, 64, 69], 38),  # Dm9
        ([43, 55, 60, 62, 67], 43),  # G9sus4
        ([53, 57, 60, 64, 69], 41),  # Fmaj9
        ([53, 56, 60, 63, 67], 41),  # Fm9 (nostalgic warm color)
        ([48, 55, 59, 62, 67], 36),  # Cmaj9
        ([45, 52, 57, 60, 64], 45),  # Am7

        # Part C (Bars 16-23): Lush mid-session flow
        ([50, 57, 60, 64, 69], 38),  # Dm9
        ([43, 55, 60, 62, 67], 43),  # G9sus4
        ([48, 55, 59, 62, 67], 36),  # Cmaj9
        ([45, 55, 60, 64, 67], 45),  # Am11
        ([46, 53, 57, 60, 65], 46),  # Bbmaj7
        ([53, 57, 60, 64, 67], 41),  # Fmaj9/G
        ([50, 57, 60, 64, 69], 38),  # Dm9
        ([43, 55, 59, 62, 67], 43),  # G6/9

        # Part D (Bars 24-31): Deep floating chill breather
        ([53, 57, 60, 64, 69], 41),  # Fmaj9
        ([48, 55, 59, 62, 67], 36),  # Cmaj9
        ([50, 57, 60, 64, 69], 38),  # Dm9
        ([46, 53, 57, 60, 65], 46),  # Bbmaj7
        ([53, 57, 60, 64, 69], 41),  # Fmaj9
        ([43, 55, 60, 62, 67], 43),  # G9sus4
        ([48, 55, 59, 62, 67], 36),  # Cmaj9
        ([45, 52, 57, 60, 64], 45),  # Am9 -> resolves smoothly to Dm9
    ]

    for bar_idx, (chord, bass_note) in enumerate(chord_seq):
        start_t = bar_idx * bar_dur
        start_idx = int(start_t * sr)
        is_breather = (24 <= bar_idx <= 30) or (bar_idx <= 1)

        # Warm Rhodes voicing + soft underlying pad swell
        dur = bar_dur * (1.16 if is_breather else 1.04)
        cl, cr = synth_warm_rhodes_chord(chord, dur, sr, rng=rng, strum_ms=30.0)
        pl, pr = synth_warm_pad_chord(chord, dur, sr)

        c_gain = 0.24 if is_breather else 0.28
        p_gain = 0.20 if (24 <= bar_idx <= 31) else 0.14
        e_cl = min(start_idx + len(cl), total_samples)
        e_pl = min(start_idx + len(pl), total_samples)
        left[start_idx:e_cl] += cl[:e_cl - start_idx] * c_gain
        right[start_idx:e_cl] += cr[:e_cl - start_idx] * c_gain
        left[start_idx:e_pl] += pl[:e_pl - start_idx] * p_gain
        right[start_idx:e_pl] += pr[:e_pl - start_idx] * p_gain

        # Occasional gentle chord re-touch on beat 2.5 in Parts B/C for subtle groove
        if not is_breather and (8 <= bar_idx <= 23) and (bar_idx % 2 == 1):
            t2_idx = int((start_t + 2.5 * beat_dur) * sr)
            cl2, cr2 = synth_warm_rhodes_chord(chord[1:], beat_dur * 1.6, sr, rng=rng, strum_ms=18.0)
            e2 = min(t2_idx + len(cl2), total_samples)
            left[t2_idx:e2] += cl2[:e2 - t2_idx] * 0.10
            right[t2_idx:e2] += cr2[:e2 - t2_idx] * 0.10

        # Warm rounded bass (restrained level, focused in audible 65-160 Hz range)
        bass_hits = [(0.0, 2.8)] if is_breather else [(0.0, 1.85), (2.5, 1.35)]
        for boff, bdur_b in bass_hits:
            bt_start = int((start_t + boff * beat_dur) * sr)
            b_wave = synth_round_upright_bass(bass_note, beat_dur * bdur_b, sr)
            bend = min(bt_start + len(b_wave), total_samples)
            att_b = 0.72 if boff == 0.0 else 0.48
            left[bt_start:bend] += b_wave[:bend - bt_start] * att_b
            right[bt_start:bend] += b_wave[:bend - bt_start] * att_b

    # Ultra-soft damped felt percussion (Bars 2-23 only; intro 0-1 & breather 24-31 float beatlessly)
    # Pre-build filtered pink brush textures so hi-hats/rims never sound like raw white-noise hiss
    brush_rim_noise = fft_band_filter(pink_noise(int(0.18 * sr), rng, sr), sr, hp_hz=450.0, lp_hz=1750.0, slope=2.0)
    brush_hat_noise = fft_band_filter(pink_noise(int(0.06 * sr), rng, sr), sr, hp_hz=1900.0, lp_hz=4400.0, slope=2.2)

    for bar_idx in range(2, 24):
        bar_start = bar_idx * bar_dur

        # Felt-damped soft kick (muted low wool, zero boxy thud)
        for k_beat, k_vel in [(0.0, 1.0), (2.5, 0.72)]:
            kt = bar_start + k_beat * beat_dur + float(rng.uniform(-0.004, 0.005))
            k_idx = int(kt * sr)
            k_dur = 0.24
            k_len = int(k_dur * sr)
            t_k = np.linspace(0.0, k_dur, k_len, endpoint=False, dtype=np.float32)
            pitch = 62.0 * np.exp(-20.0 * t_k) + 42.0
            phase = 2.0 * math.pi * np.cumsum(pitch) / sr
            kwave = np.sin(phase) * np.minimum(1.0, t_k / 0.010) * np.exp(-12.5 * t_k) * 0.11 * k_vel
            e_k = min(k_idx + k_len, total_samples)
            left[k_idx:e_k] += kwave[:e_k - k_idx]
            right[k_idx:e_k] += kwave[:e_k - k_idx]

        # Soft brushed wood snare/rim (beats 1 & 3)
        for s_beat in [1.0, 3.0]:
            st = bar_start + s_beat * beat_dur + float(rng.uniform(-0.003, 0.006))
            s_idx = int(st * sr)
            s_len = len(brush_rim_noise)
            t_s = np.linspace(0.0, s_len / sr, s_len, endpoint=False, dtype=np.float32)
            wood = np.sin(2.0 * math.pi * 290.0 * t_s) * np.minimum(1.0, t_s / 0.005) * np.exp(-38.0 * t_s) * 0.032
            brush = brush_rim_noise * np.minimum(1.0, t_s / 0.012) * np.exp(-22.0 * t_s) * 0.022
            swave = wood + brush
            e_s = min(s_idx + s_len, total_samples)
            left[s_idx:e_s] += swave[:e_s - s_idx] * 0.48
            right[s_idx:e_s] += swave[:e_s - s_idx] * 0.52

        # Swung subtle ghost hats (quarter + swung 8th pockets, gently whispered)
        for h_step in range(8):
            swing = 0.045 if (h_step % 2 == 1) else 0.0
            ht = bar_start + (h_step * 0.5 + swing) * beat_dur + float(rng.uniform(-0.002, 0.004))
            h_idx = int(ht * sr)
            h_len = len(brush_hat_noise)
            t_h = np.linspace(0.0, h_len / sr, h_len, endpoint=False, dtype=np.float32)
            vol = 0.014 if (h_step % 2 == 0) else 0.008
            hwave = brush_hat_noise * np.minimum(1.0, t_h / 0.006) * np.exp(-62.0 * t_h) * vol
            e_h = min(h_idx + h_len, total_samples)
            left[h_idx:e_h] += hwave[:e_h - h_idx] * 0.42
            right[h_idx:e_h] += hwave[:e_h - h_idx] * 0.58

    # Melodic Felt Bell Phrase with stereo dotted-8th tape echo
    melody_notes = [
        # Part A tail whisper
        (6, 1.5, 1.8, 72), (6, 3.5, 1.5, 71), (7, 1.0, 2.5, 67),
        # Part B theme
        (8, 1.0, 2.0, 72), (8, 3.0, 1.5, 76),
        (9, 1.5, 2.2, 74), (10, 0.5, 2.0, 72), (10, 3.0, 1.5, 69),
        (11, 1.0, 3.0, 67),
        (12, 1.5, 1.8, 69), (12, 3.5, 1.5, 72),
        (13, 1.0, 2.2, 71), (14, 0.5, 2.5, 67), (15, 2.0, 2.0, 64),
        # Part C variation
        (16, 1.0, 2.0, 76), (16, 3.0, 1.5, 74),
        (17, 1.0, 2.5, 72), (18, 1.5, 2.0, 71), (18, 3.5, 1.5, 69),
        (19, 1.0, 3.0, 67),
        (20, 1.0, 2.0, 69), (20, 3.0, 1.5, 72),
        (21, 1.0, 2.5, 74), (22, 1.5, 2.5, 72), (23, 2.0, 2.2, 67),
        # Part D peaceful closing bell echoes
        (26, 1.0, 2.5, 72), (27, 2.0, 2.5, 69),
        (29, 1.5, 3.0, 67), (30, 1.0, 3.2, 64),
    ]
    for bar_num, beat_num, dur_beats, midi_note in melody_notes:
        n_t = (bar_num * 4.0 + beat_num) * beat_dur
        n_idx = int(n_t * sr)
        mwave = synth_felt_bell_note(midi_note, dur_beats * beat_dur, sr)
        pan = 0.54 + 0.14 * math.sin(bar_num * 1.1)
        e_n = min(n_idx + len(mwave), total_samples)
        lead_l[n_idx:e_n] += mwave[:e_n - n_idx] * (1.0 - pan)
        lead_r[n_idx:e_n] += mwave[:e_n - n_idx] * pan

    # Dotted-8th stereo ping-pong tape delay on lead melody ONLY
    del_l, del_r = apply_stereo_ping_pong_delay(lead_l, lead_r, delay_sec=0.75 * beat_dur, feedback=0.40, wet=0.46, damp_hz=1700.0, sr=sr)
    left += lead_l + del_l
    right += lead_r + del_r

    # Gentle pink-filtered vintage vinyl floor + rare warm dust micro-pop
    vinyl_bed = fft_band_filter(pink_noise(total_samples, rng, sr), sr, hp_hz=260.0, lp_hz=1900.0, slope=2.0) * 0.0022
    left += vinyl_bed
    right += np.roll(vinyl_bed, int(0.011 * sr))

    # Velvet Hall Reverb + Seamless Wrap + Chill Mastering
    rev_l, rev_r = apply_lush_stereo_reverb(left, right, wet_mix=0.30, decay_sec=2.5, damp_hz=3100.0, sr=sr, seed=42)
    stereo = np.vstack([rev_l, rev_r])
    looped = make_seamless_loop(stereo, loop_samples, tail_samples)
    return master_chill_stereo(looped, target_rms_db=-19.5, lp_cutoff=5200.0, sr=sr), sr


# ==============================================================================
# TRACK 2: "Industrial Pulse" (72 BPM Deep Chilling Ambient Twilight Soundscape)
# ==============================================================================

def synth_glass_pad_chord(chord_midi: list[int], duration_sec: float, sr: int = SAMPLE_RATE) -> tuple[np.ndarray, np.ndarray]:
    """Deep drifting ambient pad with gentle analog chorus detune and slow filter breath."""
    n_samples = int(duration_sec * sr)
    t = np.linspace(0.0, duration_sec, n_samples, endpoint=False, dtype=np.float32)
    attack = np.minimum(1.0, t / 1.9)
    release = np.minimum(1.0, (duration_sec - t) / 2.1)
    env = np.sin(0.5 * math.pi * attack) * np.sin(0.5 * math.pi * release)

    p_l = np.zeros(n_samples, dtype=np.float32)
    p_r = np.zeros(n_samples, dtype=np.float32)

    for i, midi_val in enumerate(chord_midi[1:]):  # Skip low sub root here (layered cleanly below)
        freq = midi_to_freq(midi_val)
        breath = 0.55 + 0.45 * np.sin(2.0 * math.pi * (0.11 + 0.02 * i) * t + i * 0.7)
        w1 = np.sin(2.0 * math.pi * (freq * 0.9985) * t)
        w2 = np.sin(2.0 * math.pi * (freq * 1.0015) * t + 0.8)
        w3 = 0.28 * np.sin(2.0 * math.pi * freq * 2.0 * t) * breath
        note = 0.5 * (w1 + w2) + w3

        pan = 0.5 + 0.34 * math.sin(i * 1.8)
        p_l += note * (1.0 - pan)
        p_r += note * pan

    return (p_l * env * 0.085).astype(np.float32), (p_r * env * 0.085).astype(np.float32)


def synth_kalimba_drop(midi_val: float, duration_sec: float = 2.4, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Delicate water-drop kalimba / glass marimba tone with warm mellow decay."""
    n_samples = int(duration_sec * sr)
    t = np.linspace(0.0, duration_sec, n_samples, endpoint=False, dtype=np.float32)
    freq = midi_to_freq(midi_val)
    attack = np.minimum(1.0, t / 0.016)
    release = np.minimum(1.0, (duration_sec - t) / 0.12)
    env = attack * release * np.exp(-t / 0.85)
    w = (
        np.sin(2.0 * math.pi * freq * t)
        + 0.22 * np.sin(2.0 * math.pi * 2.0 * freq * t) * np.exp(-t / 0.45)
        + 0.07 * np.sin(2.0 * math.pi * 3.0 * freq * t) * np.exp(-t / 0.14)
    )
    return (w * env * 0.068).astype(np.float32)


def generate_industrial_track() -> tuple[np.ndarray, int]:
    rng = np.random.default_rng(202)
    bpm = 72.0  # Deep unhurried ambient pulse (replaces brisk 80 BPM clock ticks)
    sr = SAMPLE_RATE
    beat_dur = 60.0 / bpm
    bar_dur = beat_dur * 4.0
    total_bars = 32
    loop_samples = int(total_bars * bar_dur * sr)
    tail_samples = int(5.0 * sr)
    total_samples = loop_samples + tail_samples

    left = np.zeros(total_samples, dtype=np.float32)
    right = np.zeros(total_samples, dtype=np.float32)
    drop_l = np.zeros(total_samples, dtype=np.float32)
    drop_r = np.zeros(total_samples, dtype=np.float32)

    # 16 2-Bar Hypnotic E Dorian / Gmaj9 Twilight Voicings (spaced cleanly in warm mids)
    ambient_chords = [
        [40, 52, 55, 59, 62, 66],  # Em9
        [36, 48, 55, 59, 62, 67],  # Cmaj9
        [43, 55, 59, 62, 66, 69],  # Gmaj9
        [47, 54, 57, 62, 66, 69],  # Bm7sus4
        [45, 52, 57, 60, 64, 67],  # Am9
        [38, 50, 57, 60, 64, 66],  # D9sus
        [43, 55, 59, 62, 66, 69],  # Gmaj9
        [47, 54, 59, 62, 66, 69],  # Bm11
        # Part 2
        [36, 48, 55, 59, 62, 67],  # Cmaj9
        [38, 50, 57, 62, 64, 69],  # D6/9
        [40, 52, 55, 59, 62, 66],  # Em9
        [47, 54, 57, 62, 66, 69],  # Bm11
        [36, 48, 55, 59, 62, 67],  # Cmaj9
        [45, 52, 57, 60, 64, 67],  # Am9
        [38, 50, 57, 60, 64, 66],  # D9sus
        [40, 52, 55, 59, 62, 66],  # Em9
    ]

    for chord_idx, chord_midi in enumerate(ambient_chords):
        t_start = (chord_idx * 2) * bar_dur
        start_idx = int(t_start * sr)
        dur = bar_dur * 2.35  # Generous crossfade overlap between pad changes
        pl, pr = synth_glass_pad_chord(chord_midi, dur, sr)
        end_idx = min(start_idx + len(pl), total_samples)
        left[start_idx:end_idx] += pl[:end_idx - start_idx]
        right[start_idx:end_idx] += pr[:end_idx - start_idx]

        # Warm rounded sub-root drone (deep 60-95Hz sub cushion + soft octave anchor)
        root_midi = chord_midi[0]
        sub_dur = bar_dur * 2.15
        s_len = int(sub_dur * sr)
        ts = np.linspace(0.0, sub_dur, s_len, endpoint=False, dtype=np.float32)
        s_env = np.minimum(1.0, ts / 0.85) * np.minimum(1.0, (sub_dur - ts) / 0.95)
        f_lo = midi_to_freq(root_midi)
        f_hi = f_lo * 2.0
        drone = (0.72 * np.sin(2.0 * math.pi * f_lo * ts) + 0.42 * np.sin(2.0 * math.pi * f_hi * ts)) * s_env * 0.115
        e_sub = min(start_idx + s_len, total_samples)
        left[start_idx:e_sub] += drone[:e_sub - start_idx]
        right[start_idx:e_sub] += drone[:e_sub - start_idx]

    # Delicate Kalimba / Glass Arpeggio Motifs (no harsh 1200 Hz clock ticks!)
    # Sparse meditative phrasing + calm silence bars (intro 0, breather 16, 28-31)
    melodic_pool = [67, 71, 74, 76, 78, 79, 83, 86]  # G4, B4, D5, E5, F#5, G5, B5, D6
    drop_patterns = [
        [(0.0, 0), (1.5, 2), (3.0, 3)],
        [(0.5, 4), (2.5, 1)],
        [(0.0, 3), (1.5, 5), (2.5, 2)],
        [(1.0, 6), (3.0, 4)],
    ]
    for bar in range(total_bars):
        if bar in (0, 15, 16, 28, 29, 30, 31):
            continue  # Intentional calm breathing pockets
        pat = drop_patterns[bar % len(drop_patterns)]
        for beat_off, scale_offset in pat:
            k_t = (bar * bar_dur) + (beat_off * beat_dur)
            k_idx = int(k_t * sr)
            note_midi = melodic_pool[(bar * 2 + scale_offset) % len(melodic_pool)]
            kwave = synth_kalimba_drop(note_midi, 2.2, sr)
            pan = 0.5 + 0.32 * math.sin((bar + beat_off) * 1.45)
            e_k = min(k_idx + len(kwave), total_samples)
            drop_l[k_idx:e_k] += kwave[:e_k - k_idx] * (1.0 - pan)
            drop_r[k_idx:e_k] += kwave[:e_k - k_idx] * pan

    # Dotted-quarter stereo delay on glass kalimba drops
    del_l, del_r = apply_stereo_ping_pong_delay(drop_l, drop_r, delay_sec=1.5 * beat_dur, feedback=0.45, wet=0.52, damp_hz=1850.0, sr=sr)
    left += drop_l + del_l
    right += drop_r + del_r

    # Subtle, ultra-soft damped sub-pulse heartbeat (felt warmly on beat 0 of mid bars only, NO 1200 Hz ticks)
    for bar in range(4, 28):
        if bar in (15, 16):
            continue
        for p_beat, p_vel in [(0.0, 1.0), (2.0, 0.55)]:
            pt = (bar * bar_dur) + (p_beat * beat_dur)
            p_idx = int(pt * sr)
            p_len = int(0.32 * sr)
            tp = np.linspace(0.0, 0.32, p_len, endpoint=False, dtype=np.float32)
            # Soft warm wool pulse around 56 Hz decaying gently
            pulse = np.sin(2.0 * math.pi * (60.0 * np.exp(-8.0 * tp) + 46.0) * tp) * np.minimum(1.0, tp / 0.028) * np.exp(-9.5 * tp) * 0.045 * p_vel
            e_p = min(p_idx + p_len, total_samples)
            left[p_idx:e_p] += pulse[:e_p - p_idx]
            right[p_idx:e_p] += pulse[:e_p - p_idx]

    # Deep Twilight Hall Reverb + Seamless Wrap + Calm Mastering
    rev_l, rev_r = apply_lush_stereo_reverb(left, right, wet_mix=0.38, decay_sec=3.1, damp_hz=3300.0, sr=sr, seed=84)
    stereo = np.vstack([rev_l, rev_r])
    looped = make_seamless_loop(stereo, loop_samples, tail_samples)
    return master_chill_stereo(looped, target_rms_db=-19.8, lp_cutoff=5600.0, sr=sr), sr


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

    # Transparent Ogg Vorbis encode (-q:a 6 preserves lush reverb tails cleanly; mastering done in Python)
    cmd = [
        "ffmpeg", "-y", "-i", wav_path,
        "-c:a", "libvorbis", "-q:a", "6",
        ogg_path
    ]
    subprocess.run(cmd, check=True)
    if os.path.exists(wav_path):
        os.remove(wav_path)
    sz = os.path.getsize(ogg_path)
    print(f"Generated {ogg_path} ({sz / 1024:.1f} KB)")


if __name__ == "__main__":
    print("Generating Remastered 'Warehouse Chill' (68 BPM Deep Lo-Fi Rhodes & Velvet Hall)...")
    lofi_audio, sr = generate_lofi_track()
    export_audio_to_ogg(lofi_audio, sr, "bgm_lofi_shift")

    print("Generating Remastered 'Industrial Pulse' (72 BPM Deep Chilling Ambient Soundscape)...")
    ind_audio, sr = generate_industrial_track()
    export_audio_to_ogg(ind_audio, sr, "bgm_industrial_pulse")
    print("All BGM tracks rendered cleanly!")
