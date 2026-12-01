#!/usr/bin/env python3
"""
Pixel Porter - Studio-Clean Chill & Ambient BGM Generator (float64 DSP)
Generates 2 deeply calm, clear, non-fatiguing, seamlessly looping soundtracks:
1. assets/audio/bgm_lofi_shift.ogg ("Warehouse Chill" - Warm 70 BPM Lo-Fi Felt Rhodes, Upright Bass, Gentle Groove & Lyrical Melody)
2. assets/audio/bgm_industrial_pulse.ogg ("Industrial Pulse" - Tranquil 66 BPM Acoustic Felt Piano, Cushion Pads & Atmospheric Hall)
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


def smooth_fft_len(target_n: int) -> int:
    """Finds nearest >= target_n consisting only of factors 2, 3, 5 so numpy FFT finishes rapidly."""
    best = target_n * 2
    p2 = 1
    while p2 <= best:
        p3 = p2
        while p3 <= best:
            p5 = p3
            while p5 < target_n:
                p5 *= 5
            if p5 < best:
                best = p5
            p3 *= 3
        p2 *= 2
    return best


def fft_band_filter(sig: np.ndarray, sr: int, hp_hz: float = 0.0, lp_hz: float = 20000.0, slope: float = 2.0) -> np.ndarray:
    n = len(sig)
    spec = np.fft.rfft(sig.astype(np.float64))
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    gain = np.ones_like(freqs)
    if hp_hz > 0.0:
        r_hp = np.maximum(freqs, 1e-6) / hp_hz
        gain *= 1.0 / np.sqrt(1.0 + (1.0 / r_hp) ** (2.0 * slope))
        gain[0] = 0.0
    if lp_hz < sr * 0.49:
        r_lp = freqs / lp_hz
        gain *= 1.0 / np.sqrt(1.0 + r_lp ** (2.0 * slope))
    return np.fft.irfft(spec * gain, n=n)


def pink_noise(length: int, rng: np.random.Generator, sr: int = SAMPLE_RATE) -> np.ndarray:
    white = rng.standard_normal(length)
    spec = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(length, 1.0 / sr)
    scale = 1.0 / np.maximum(freqs, 25.0) ** 0.55
    scale[0] = 0.0
    pink = np.fft.irfft(spec * scale, n=length)
    return pink / (np.std(pink) + 1e-12)


def apply_schroeder_hall_reverb(left: np.ndarray, right: np.ndarray, rt60_sec: float = 1.6, damp_hz: float = 2600.0, wet_mix: float = 0.22, sr: int = SAMPLE_RATE) -> tuple[np.ndarray, np.ndarray]:
    """
    True noise-free, circular Frequency-Domain Schroeder/Moorer Algorithmic Hall Reverb.
    Uses 4 mutually-prime damped feedback comb delays per channel + 2 cascaded unity-gain allpass diffusers.
    Mathematically smooth decay, zero graininess, and naturally seamless across the loop boundary!
    """
    n = len(left)
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    w = 2.0 * math.pi * freqs / sr

    # One-pole damping transfer inside each feedback loop: L(w) = (1 - a) / (1 - a * e^{-jw})
    # Cutoff a = exp(-2 * pi * damp_hz / sr)
    a_damp = math.exp(-2.0 * math.pi * damp_hz / sr)
    z1 = np.exp(-1j * w)
    lp_loop = (1.0 - a_damp) / (1.0 - a_damp * z1)

    # Mutually prime comb delay lengths (~29ms to ~52ms, decorrelated L/R)
    combs_l = [1307, 1597, 1913, 2269]
    combs_r = [1373, 1657, 1987, 2347]

    def channel_reverb(sig: np.ndarray, comb_delays: list[int], ap_delays: list[int]) -> np.ndarray:
        spec = np.fft.rfft(sig.astype(np.float64))
        comb_sum = np.zeros_like(spec)
        for d in comb_delays:
            g = 10.0 ** (-3.0 * (d / sr) / max(rt60_sec, 0.2))
            zd = np.exp(-1j * w * d)
            # H(w) = 1 / (1 - g * L(w) * z^{-d})
            comb_sum += spec / (1.0 - g * lp_loop * zd)
        wet = comb_sum * (1.0 / len(comb_delays))
        # Cascade 2 smooth allpass diffusers
        ap_g = 0.52
        for ap_d in ap_delays:
            zap = np.exp(-1j * w * ap_d)
            wet = wet * ((-ap_g + zap) / (1.0 - ap_g * zap))
        return np.fft.irfft(wet, n=n)

    wet_l = channel_reverb(left * 0.80 + right * 0.20, combs_l, [227, 557])
    wet_r = channel_reverb(right * 0.80 + left * 0.20, combs_r, [251, 593])

    dry_gain = 1.0 - wet_mix * 0.28
    out_l = left * dry_gain + wet_l * wet_mix
    out_r = right * dry_gain + wet_r * wet_mix
    return out_l, out_r


def apply_circular_echo(left: np.ndarray, right: np.ndarray, delay_sec: float, feedback: float = 0.36, wet: float = 0.32, damp_hz: float = 1800.0, sr: int = SAMPLE_RATE) -> tuple[np.ndarray, np.ndarray]:
    """Warm circular ping-pong tape echo (seamless around loop boundary via roll)."""
    n = len(left)
    d = int(delay_sec * sr) % n
    cur_l = fft_band_filter(left, sr, hp_hz=180.0, lp_hz=damp_hz, slope=1.5)
    cur_r = fft_band_filter(right, sr, hp_hz=180.0, lp_hz=damp_hz, slope=1.5)
    out_l = np.zeros(n, dtype=np.float64)
    out_r = np.zeros(n, dtype=np.float64)
    gain = wet
    for tap in range(1, 6):
        shift = (tap * d) % n
        if tap % 2 == 1:
            out_r += np.roll(cur_l, shift) * gain
        else:
            out_l += np.roll(cur_r, shift) * gain
        gain *= feedback
        cur_l = fft_band_filter(cur_l, sr, hp_hz=200.0, lp_hz=damp_hz * (0.85 ** tap), slope=1.3)
        cur_r = fft_band_filter(cur_r, sr, hp_hz=200.0, lp_hz=damp_hz * (0.85 ** tap), slope=1.3)
    return out_l, out_r


def master_calm_stereo(stereo: np.ndarray, target_rms_db: float = -22.0, lp_cutoff: float = 5500.0, sr: int = SAMPLE_RATE) -> np.ndarray:
    """
    Warm, relaxed mastering curve:
    - Keeps gentle sub-bass warmth (~20-26% <120Hz), lush natural piano/Rhodes mids, soft smooth top
    - Calm unobtrusive playback loudness (-22 dB RMS, soft ceiling -8.5 dB)
    - Zero loop discontinuity
    """
    n = stereo.shape[1]
    freqs = np.fft.rfftfreq(n, 1.0 / sr)

    hp = 1.0 / np.sqrt(1.0 + (28.0 / np.maximum(freqs, 1.0)) ** 4.0)
    hp[0] = 0.0
    lp = 1.0 / np.sqrt(1.0 + (freqs / lp_cutoff) ** 3.0)

    eq_db = np.zeros_like(freqs)
    # Gentle sub shelf below 90 Hz (-2.2 dB) keeps upright bass cushion without obscuring chords
    eq_db += -2.2 * (1.0 / (1.0 + (freqs / 90.0) ** 3.0))
    # Tiny warmth clarity dip around 230 Hz (-1.0 dB)
    eq_db += -1.0 * np.exp(-0.5 * ((np.log2(np.maximum(freqs, 10.0) / 230.0)) / 0.55) ** 2.0)
    # Warm melodic presence around 680 Hz (+1.8 dB) and gentle bell air around 1600 Hz (+1.5 dB)
    eq_db += 1.8 * np.exp(-0.5 * ((np.log2(np.maximum(freqs, 10.0) / 680.0)) / 0.85) ** 2.0)
    eq_db += 1.5 * np.exp(-0.5 * ((np.log2(np.maximum(freqs, 10.0) / 1600.0)) / 0.70) ** 2.0)

    curve = hp * lp * (10.0 ** (eq_db / 20.0))

    out = np.zeros((2, n), dtype=np.float64)
    for ch in range(2):
        out[ch] = np.fft.irfft(np.fft.rfft(stereo[ch]) * curve, n=n)

    # Lush stereo spatial image (~0.60 stereo correlation -> spacious yet mono-safe)
    mid = 0.5 * (out[0] + out[1])
    side = 0.5 * (out[0] - out[1])
    out[0] = mid + side * 1.12
    out[1] = mid - side * 1.12

    # Loudness calibrate calmly (-22 dB RMS keeps background music deeply restful behind SFX)
    mono = 0.5 * (out[0] + out[1])
    cur_rms = float(np.sqrt(np.mean(mono ** 2))) + 1e-12
    target_rms = 10.0 ** (target_rms_db / 20.0)
    out *= (target_rms / cur_rms)

    # Soft brickwall peak ceiling @ -8.0 dB (zero harsh spikes)
    ceiling = 10.0 ** (-8.0 / 20.0)
    peak = float(np.max(np.abs(out)))
    if peak > ceiling:
        out = ceiling * np.tanh(out / ceiling)

    # Tiny circular crossfade over 8ms to preserve exact Vorbis loop continuity
    fade_n = min(int(0.008 * sr), n // 32)
    edge = 0.5 * (out[:, 0:1] + out[:, -1:])
    ramp = np.linspace(0.0, 1.0, fade_n, endpoint=True, dtype=np.float64)
    out[:, :fade_n] = edge * (1.0 - ramp) + out[:, :fade_n] * ramp
    out[:, -fade_n:] = out[:, -fade_n:] * (1.0 - ramp) + edge * ramp
    return out.astype(np.float32)


def add_circular_note(buf_l: np.ndarray, buf_r: np.ndarray, start_idx: int, wave_l: np.ndarray, wave_r: np.ndarray | None = None, gain_l: float = 1.0, gain_r: float = 1.0) -> None:
    """Adds a note buffer circularly inside a loop array (reverb/note tails wrap cleanly into start)."""
    n = len(buf_l)
    m = min(len(wave_l), n)
    w_r = wave_l if wave_r is None else wave_r
    idx = start_idx % n
    first = min(m, n - idx)
    buf_l[idx:idx + first] += wave_l[:first] * gain_l
    buf_r[idx:idx + first] += w_r[:first] * gain_r
    rem = m - first
    if rem > 0:
        buf_l[:rem] += wave_l[first:first + rem] * gain_l
        buf_r[:rem] += w_r[first:first + rem] * gain_r


# ==============================================================================
# ACOUSTIC INSTRUMENT SYNTHESIS (100% float64 Analytic Phase — Zero Grit)
# ==============================================================================

def synth_felt_rhodes_chord(chord_midi: list[int], duration_sec: float, sr: int = SAMPLE_RATE, rng: np.random.Generator | None = None, strum_ms: float = 24.0, amp: float = 0.18) -> tuple[np.ndarray, np.ndarray]:
    """Warm felt electric piano chord that decays gently and breathes naturally (never drones)."""
    n_samples = int(duration_sec * sr)
    t = np.linspace(0.0, duration_sec, n_samples, endpoint=False, dtype=np.float64)
    chord_l = np.zeros(n_samples, dtype=np.float64)
    chord_r = np.zeros(n_samples, dtype=np.float64)

    # Smooth analytic vibrato/wow integral: sin(2*pi*f*t + mod_index * sin(2*pi*w_f*t))
    wow_f = 0.30
    wow_phase_offset = 0.0 if rng is None else float(rng.uniform(0.0, 2.0 * math.pi))
    fade_out = np.minimum(1.0, (duration_sec - t) / 0.18)

    # Natural stereo auto-pan tremolo (gentle 2.4 Hz)
    trem_l = 1.0 + 0.06 * np.sin(2.0 * math.pi * 2.4 * t)
    trem_r = 1.0 + 0.06 * np.sin(2.0 * math.pi * 2.4 * t + 0.5 * math.pi)

    for i, midi_val in enumerate(chord_midi):
        delay_sec = i * (strum_ms / 1000.0) + (0.0 if rng is None else float(rng.uniform(0.0, 0.005)))
        s_idx = int(delay_sec * sr)
        if s_idx >= n_samples:
            continue

        tn = t[:n_samples - s_idx]
        freq = midi_to_freq(midi_val)
        # Analytic phase integration (float64 exact!)
        mod = (0.0009 * freq / wow_f) * (np.sin(2.0 * math.pi * wow_f * tn + wow_phase_offset) - math.sin(wow_phase_offset))
        ph = 2.0 * math.pi * freq * tn + mod

        atk = np.minimum(1.0, tn / 0.018)
        # Smooth organic piano decay: ~1.5s natural fade so notes clear space before next chord!
        env1 = atk * np.exp(-tn / 1.55)
        env2 = atk * np.exp(-tn / 0.72)
        env3 = atk * np.exp(-tn / 0.32)
        env_tine = np.minimum(1.0, tn / 0.006) * np.exp(-tn / 0.032)

        h1 = np.sin(ph) * env1
        h2 = 0.24 * np.sin(2.0 * ph) * env2
        h3 = 0.06 * np.sin(3.0 * ph) * env3
        tine = 0.025 * np.sin(6.05 * ph) * env_tine

        vel = 1.0 - 0.07 * i
        note = (h1 + h2 + h3 + tine) * vel * fade_out[s_idx:]
        pan = 0.5 + 0.20 * math.sin(i * 1.4)
        chord_l[s_idx:] += note * (1.0 - pan)
        chord_r[s_idx:] += note * pan

    chord_l = np.tanh(chord_l * 0.75) * trem_l * amp
    chord_r = np.tanh(chord_r * 0.75) * trem_r * amp
    return chord_l, chord_r


def synth_felt_piano_note(midi_val: float, duration_sec: float, sr: int = SAMPLE_RATE, amp: float = 0.09, decay_tau: float = 1.25) -> np.ndarray:
    """Delicate close-mic acoustic felt piano / warm Rhodes bell note."""
    n_samples = int(duration_sec * sr)
    t = np.linspace(0.0, duration_sec, n_samples, endpoint=False, dtype=np.float64)
    freq = midi_to_freq(midi_val)
    atk = np.minimum(1.0, t / 0.014)
    rel = np.minimum(1.0, (duration_sec - t) / 0.16)
    e1 = atk * rel * np.exp(-t / decay_tau)
    e2 = atk * rel * np.exp(-t / (decay_tau * 0.48))
    e3 = atk * rel * np.exp(-t / (decay_tau * 0.20))

    ph = 2.0 * math.pi * freq * t
    # Slight felt hammer thump at attack
    felt = 0.035 * np.sin(2.0 * math.pi * (freq * 0.5) * t) * np.minimum(1.0, t / 0.004) * np.exp(-t / 0.04)
    w = (np.sin(ph) * e1 + 0.26 * np.sin(2.0 * ph) * e2 + 0.06 * np.sin(3.0 * ph) * e3 + felt)
    return w * amp


def synth_acoustic_upright_bass(midi_val: float, duration_sec: float, sr: int = SAMPLE_RATE, amp: float = 0.15) -> np.ndarray:
    """Clean, round upright acoustic bass note with warm wood body."""
    n_samples = int(duration_sec * sr)
    t = np.linspace(0.0, duration_sec, n_samples, endpoint=False, dtype=np.float64)
    freq = midi_to_freq(midi_val)
    atk = np.minimum(1.0, t / 0.022)
    rel = np.minimum(1.0, (duration_sec - t) / 0.12)
    env = atk * rel * np.exp(-t / 1.45)
    ph = 2.0 * math.pi * freq * t
    w = 0.78 * np.sin(ph) + 0.30 * np.sin(2.0 * ph) * np.exp(-t / 0.65) + 0.07 * np.sin(3.0 * ph) * np.exp(-t / 0.25)
    return np.tanh(w * 1.05) * env * amp


# ==============================================================================
# TRACK 1: "Warehouse Chill" (70 BPM Warm Lo-Fi Felt Rhodes & Singing Melody)
# ==============================================================================

def generate_lofi_track() -> tuple[np.ndarray, int]:
    rng = np.random.default_rng(303)
    bpm = 70.0
    sr = SAMPLE_RATE
    total_bars = 32
    loop_samples = smooth_fft_len(int(round(total_bars * (4.0 * 60.0 / bpm) * sr)))
    bar_dur = (loop_samples / sr) / total_bars
    beat_dur = bar_dur / 4.0

    left = np.zeros(loop_samples, dtype=np.float64)
    right = np.zeros(loop_samples, dtype=np.float64)
    mel_l = np.zeros(loop_samples, dtype=np.float64)
    mel_r = np.zeros(loop_samples, dtype=np.float64)

    # Cozy, soothing C major / D Dorian / Fmaj7 chord loop (no jarring altered dominants!)
    chord_seq = [
        # Part A (Bars 0-7): Cozy morning shift
        ([50, 57, 60, 64], 38),  # Dm9
        ([43, 53, 57, 62], 43),  # G9sus4
        ([48, 55, 59, 64], 36),  # Cmaj7
        ([45, 52, 57, 60], 45),  # Am7
        ([50, 57, 60, 64], 38),  # Dm9
        ([43, 53, 59, 64], 43),  # G13
        ([48, 55, 59, 64], 36),  # Cmaj7
        ([48, 55, 59, 62], 40),  # Cmaj9/E

        # Part B (Bars 8-15): Singing theme enters warmly
        ([53, 57, 60, 64], 41),  # Fmaj7
        ([52, 55, 59, 64], 40),  # Em7
        ([50, 57, 60, 64], 38),  # Dm9
        ([43, 53, 57, 62], 43),  # G9sus4
        ([53, 57, 60, 64], 41),  # Fmaj7
        ([53, 56, 60, 65], 41),  # Fm6/maj7 warm wistful turn
        ([48, 55, 59, 64], 36),  # Cmaj7
        ([45, 52, 57, 60], 45),  # Am7

        # Part C (Bars 16-23): Gentle uplift
        ([50, 57, 60, 64], 38),  # Dm9
        ([43, 53, 57, 62], 43),  # G9sus4
        ([48, 55, 59, 64], 36),  # Cmaj7
        ([45, 52, 57, 60], 45),  # Am7
        ([46, 53, 57, 60], 46),  # Bbmaj7
        ([53, 57, 60, 64], 41),  # Fmaj7
        ([50, 57, 60, 64], 38),  # Dm9
        ([43, 53, 59, 64], 43),  # G13

        # Part D (Bars 24-31): Peaceful breather (half-time space, beats drop smoothly at 24-27)
        ([53, 57, 60, 64], 41),  # Fmaj7
        ([48, 55, 59, 64], 36),  # Cmaj7
        ([50, 57, 60, 64], 38),  # Dm9
        ([43, 53, 57, 62], 43),  # G9sus4
        ([53, 57, 60, 64], 41),  # Fmaj7
        ([43, 53, 59, 62], 43),  # G6
        ([48, 55, 59, 64], 36),  # Cmaj7
        ([45, 52, 57, 60], 45),  # Am7 -> resolves gently to Dm9
    ]

    for bar_idx, (chord, bass_midi) in enumerate(chord_seq):
        bar_t = bar_idx * bar_dur
        start_idx = int(round(bar_t * sr))
        is_breather = (24 <= bar_idx <= 27)

        # Expressive main chord + occasional delicate off-beat chord touch
        cl, cr = synth_felt_rhodes_chord(chord, bar_dur * 0.92, sr, rng=rng, strum_ms=26.0, amp=0.19)
        add_circular_note(left, right, start_idx, cl, cr)

        if not is_breather and (bar_idx % 2 == 1):
            sub_idx = int(round((bar_t + 2.5 * beat_dur) * sr))
            cl2, cr2 = synth_felt_rhodes_chord(chord[1:], beat_dur * 1.25, sr, rng=rng, strum_ms=16.0, amp=0.075)
            add_circular_note(left, right, sub_idx, cl2, cr2)

        # Warm upright bass groove (balanced level so Rhodes & melody lead smoothly)
        bass_hits = [(0.0, 2.2)] if is_breather else [(0.0, 1.65), (2.5, 1.15)]
        for b_off, b_beats in bass_hits:
            b_idx = int(round((bar_t + b_off * beat_dur) * sr))
            b_wave = synth_acoustic_upright_bass(bass_midi, b_beats * beat_dur, sr, amp=0.105 if b_off == 0.0 else 0.072)
            add_circular_note(left, right, b_idx, b_wave)

    # Feather-soft Lo-Fi Brushed Groove (plays gently right from Bar 0! Drops for calm breath at 24-27)
    rim_brush = fft_band_filter(pink_noise(int(0.12 * sr), rng, sr), sr, hp_hz=550.0, lp_hz=1750.0, slope=2.0)
    hat_brush = fft_band_filter(pink_noise(int(0.055 * sr), rng, sr), sr, hp_hz=2000.0, lp_hz=4500.0, slope=2.2)

    for bar_idx in range(total_bars):
        if 24 <= bar_idx <= 27:
            continue  # 4-bar rhythmic breather only
        bar_t = bar_idx * bar_dur

        # Pillowy muted wool kick on beat 0 & 2.5
        for k_beat, k_vel in [(0.0, 1.0), (2.5, 0.72)]:
            k_idx = int(round((bar_t + k_beat * beat_dur + float(rng.uniform(-0.003, 0.004))) * sr))
            k_dur = 0.22
            k_len = int(k_dur * sr)
            tk = np.linspace(0.0, k_dur, k_len, endpoint=False, dtype=np.float64)
            f_inst = 66.0 * np.exp(-22.0 * tk) + 43.0
            # Analytic integral of 66*exp(-22*t) + 43:
            ph_k = 2.0 * math.pi * ((66.0 / 22.0) * (1.0 - np.exp(-22.0 * tk)) + 43.0 * tk)
            kwave = np.sin(ph_k) * np.minimum(1.0, tk / 0.008) * np.exp(-13.5 * tk) * 0.095 * k_vel
            add_circular_note(left, right, k_idx, kwave)

        # Warm wooden finger-tap/rim + gentle brush (beats 1 & 3)
        for s_beat in [1.0, 3.0]:
            s_idx = int(round((bar_t + s_beat * beat_dur + float(rng.uniform(-0.003, 0.004))) * sr))
            s_len = len(rim_brush)
            ts = np.linspace(0.0, s_len / sr, s_len, endpoint=False, dtype=np.float64)
            wood = np.sin(2.0 * math.pi * 340.0 * ts) * np.minimum(1.0, ts / 0.004) * np.exp(-42.0 * ts) * 0.024
            air = rim_brush * np.minimum(1.0, ts / 0.010) * np.exp(-24.0 * ts) * 0.015
            add_circular_note(left, right, s_idx, wood + air, wood + air, 0.47, 0.53)

        # Soft swung whisper shaker on eighth-note subdivisions
        for h_step in range(8):
            swing = 0.042 if (h_step % 2 == 1) else 0.0
            h_idx = int(round((bar_t + (h_step * 0.5 + swing) * beat_dur + float(rng.uniform(-0.002, 0.003))) * sr))
            h_len = len(hat_brush)
            th = np.linspace(0.0, h_len / sr, h_len, endpoint=False, dtype=np.float64)
            vol = 0.011 if (h_step % 2 == 0) else 0.0065
            hwave = hat_brush * np.minimum(1.0, th / 0.005) * np.exp(-60.0 * th) * vol
            add_circular_note(left, right, h_idx, hwave, hwave, 0.42, 0.58)

    # Expressive, warm lyrical felt-piano melody (memorable, cozy, unhurried phrases with rest!)
    melody_notes = [
        # Intro gentle call (Bars 2-3)
        (2, 0.5, 1.5, 67), (2, 2.5, 1.2, 69), (3, 0.0, 2.2, 72),
        # Part B main gentle melody (Bars 8-15)
        (8, 0.5, 1.5, 72), (8, 2.5, 1.2, 71), (9, 0.0, 2.4, 67),
        (10, 0.5, 1.5, 69), (10, 2.5, 1.2, 72), (11, 0.0, 2.6, 71),
        (12, 0.5, 1.5, 69), (12, 2.5, 1.2, 72), (13, 0.0, 2.2, 74),
        (14, 0.5, 1.8, 72), (14, 2.5, 1.2, 69), (15, 0.0, 2.4, 67),
        # Part C gentle lyrical dialogue (Bars 16-23)
        (16, 0.5, 1.5, 76), (16, 2.5, 1.2, 74), (17, 0.0, 2.4, 72),
        (18, 0.5, 1.5, 69), (18, 2.5, 1.2, 67), (19, 0.0, 2.4, 64),
        (20, 0.5, 1.5, 69), (20, 2.5, 1.2, 72), (21, 0.0, 2.2, 74),
        (22, 0.5, 1.8, 72), (22, 2.5, 1.2, 69), (23, 0.0, 2.5, 67),
        # Breather sigh (Bars 26-30)
        (26, 1.0, 2.5, 72), (28, 1.0, 2.5, 69), (30, 0.5, 2.8, 67),
    ]
    for b_num, beat_num, d_beats, m_midi in melody_notes:
        n_idx = int(round((b_num * 4.0 + beat_num) * beat_dur * sr))
        m_wave = synth_felt_piano_note(m_midi, d_beats * beat_dur, sr, amp=0.11, decay_tau=1.20)
        pan = 0.50 + 0.22 * math.sin(b_num * 0.9)
        add_circular_note(mel_l, mel_r, n_idx, m_wave, m_wave, 1.0 - pan, pan)

    del_l, del_r = apply_circular_echo(mel_l, mel_r, delay_sec=0.75 * beat_dur, feedback=0.35, wet=0.32, damp_hz=1700.0, sr=sr)
    left += mel_l + del_l
    right += mel_r + del_r

    # Subtle vinyl ambiance floor (-52 dB pink warmth, zero static hiss)
    vinyl = fft_band_filter(pink_noise(loop_samples, rng, sr), sr, hp_hz=280.0, lp_hz=1600.0, slope=2.0) * 0.0009
    left += vinyl
    right += np.roll(vinyl, int(0.013 * sr))

    # Clean noise-free Schroeder Velvet Hall Reverb & Chill Mastering
    rev_l, rev_r = apply_schroeder_hall_reverb(left, right, rt60_sec=1.35, damp_hz=2500.0, wet_mix=0.20, sr=sr)
    return master_calm_stereo(np.vstack([rev_l, rev_r]), target_rms_db=-22.0, lp_cutoff=4800.0, sr=sr), sr


# ==============================================================================
# TRACK 2: "Industrial Pulse" (66 BPM Tranquil Felt Piano & Atmospheric Hall)
# ==============================================================================

def synth_soft_cushion_pad(chord_midi: list[int], duration_sec: float, sr: int = SAMPLE_RATE, amp: float = 0.060) -> tuple[np.ndarray, np.ndarray]:
    """Subtle, warm breath-pad supporting piano notes without droning or 440Hz harshness."""
    n_samples = int(duration_sec * sr)
    t = np.linspace(0.0, duration_sec, n_samples, endpoint=False, dtype=np.float64)
    atk = np.minimum(1.0, t / 1.4)
    rel = np.minimum(1.0, (duration_sec - t) / 1.6)
    env = np.sin(0.5 * math.pi * atk) * np.sin(0.5 * math.pi * rel)

    p_l = np.zeros(n_samples, dtype=np.float64)
    p_r = np.zeros(n_samples, dtype=np.float64)
    for i, midi_val in enumerate(chord_midi[1:4]):
        freq = midi_to_freq(midi_val)
        w = np.sin(2.0 * math.pi * freq * t) + 0.18 * np.sin(2.0 * math.pi * freq * 2.0 * t)
        pan = 0.5 + 0.24 * math.sin(i * 1.9)
        p_l += w * (1.0 - pan)
        p_r += w * pan
    return p_l * env * amp, p_r * env * amp


def generate_industrial_track() -> tuple[np.ndarray, int]:
    bpm = 66.0  # Deep meditative ambient pulse
    sr = SAMPLE_RATE
    total_bars = 32
    loop_samples = smooth_fft_len(int(round(total_bars * (4.0 * 60.0 / bpm) * sr)))
    bar_dur = (loop_samples / sr) / total_bars
    beat_dur = bar_dur / 4.0

    left = np.zeros(loop_samples, dtype=np.float64)
    right = np.zeros(loop_samples, dtype=np.float64)
    piano_l = np.zeros(loop_samples, dtype=np.float64)
    piano_r = np.zeros(loop_samples, dtype=np.float64)

    # Soothing E minor / G major / Cmaj7 contemplative chords (2 bars each)
    ambient_chords = [
        [40, 55, 59, 62, 66],  # Em9
        [36, 52, 55, 59, 62],  # Cmaj9
        [43, 55, 59, 62, 66],  # Gmaj7
        [47, 54, 57, 62, 66],  # Bm7sus4
        [45, 52, 57, 60, 64],  # Am7
        [38, 50, 57, 60, 64],  # D9sus
        [43, 55, 59, 62, 66],  # Gmaj7
        [47, 54, 57, 62, 66],  # Bm7sus4
        [36, 52, 55, 59, 62],  # Cmaj9
        [38, 50, 57, 62, 66],  # D6/9
        [40, 55, 59, 62, 66],  # Em9
        [47, 54, 57, 62, 66],  # Bm7sus4
        [36, 52, 55, 59, 62],  # Cmaj9
        [45, 52, 57, 60, 64],  # Am7
        [38, 50, 57, 60, 64],  # D9sus
        [40, 55, 59, 62, 66],  # Em9
    ]

    for c_idx, chord in enumerate(ambient_chords):
        bar_t = (c_idx * 2) * bar_dur
        start_idx = int(round(bar_t * sr))
        # Quiet warm cushion pad underneath (leaves room for piano notes to sparkle)
        pl, pr = synth_soft_cushion_pad(chord, bar_dur * 2.15, sr, amp=0.052)
        add_circular_note(left, right, start_idx, pl, pr)

        # Warm round upright sub root pulse
        root = synth_acoustic_upright_bass(chord[0], bar_dur * 1.85, sr, amp=0.115)
        add_circular_note(left, right, start_idx, root)

        # Gentle broken felt-piano chord arpeggio across Bar 1 of each 2-bar pair
        arp_beats = [0.0, 1.0, 2.0, 3.0]
        for n_i, arp_b in enumerate(arp_beats):
            note_midi = chord[1 + (n_i % (len(chord) - 1))]
            if n_i == 3 and (c_idx % 2 == 0):
                note_midi += 12  # Delicate octave lift on even cycles
            a_idx = int(round((bar_t + arp_b * beat_dur) * sr))
            p_wave = synth_felt_piano_note(note_midi, beat_dur * 2.2, sr, amp=0.075 if n_i == 0 else 0.062, decay_tau=1.55)
            pan = 0.5 + 0.22 * math.sin(n_i * 1.3 + c_idx)
            add_circular_note(piano_l, piano_r, a_idx, p_wave, p_wave, 1.0 - pan, pan)

        # Bar 2 breathing answer notes (sparse calm piano phrasing)
        if c_idx % 2 == 1:
            n_b = int(round((bar_t + (4.0 + 1.5) * beat_dur) * sr))
            p_ans1 = synth_felt_piano_note(chord[-1] + 12, beat_dur * 2.4, sr, amp=0.060, decay_tau=1.65)
            add_circular_note(piano_l, piano_r, n_b, p_ans1, p_ans1, 0.38, 0.62)
            n_b2 = int(round((bar_t + (4.0 + 3.0) * beat_dur) * sr))
            p_ans2 = synth_felt_piano_note(chord[2] + 12, beat_dur * 2.0, sr, amp=0.048, decay_tau=1.45)
            add_circular_note(piano_l, piano_r, n_b2, p_ans2, p_ans2, 0.62, 0.38)

    # Gentle stereo echo on felt piano ONLY (no 1200 Hz clock ticks!)
    del_l, del_r = apply_circular_echo(piano_l, piano_r, delay_sec=1.5 * beat_dur, feedback=0.38, wet=0.36, damp_hz=1800.0, sr=sr)
    left += piano_l + del_l
    right += piano_r + del_r

    # Faint, pillowy heartbeat pulse only in mid-section (Bars 6-24), ultra soft wool thud
    for bar in range(6, 24):
        if bar in (14, 15):
            continue
        p_idx = int(round((bar * bar_dur) * sr))
        tp = np.linspace(0.0, 0.26, int(0.26 * sr), endpoint=False, dtype=np.float64)
        ph_p = 2.0 * math.pi * ((14.0 / 12.0) * (1.0 - np.exp(-12.0 * tp)) + 48.0 * tp)
        pulse = np.sin(ph_p) * np.minimum(1.0, tp / 0.024) * np.exp(-11.0 * tp) * 0.042
        add_circular_note(left, right, p_idx, pulse)

    # Clean noise-free Schroeder Twilight Hall Reverb & Tranquil Mastering
    rev_l, rev_r = apply_schroeder_hall_reverb(left, right, rt60_sec=1.95, damp_hz=2600.0, wet_mix=0.26, sr=sr)
    return master_calm_stereo(np.vstack([rev_l, rev_r]), target_rms_db=-22.5, lp_cutoff=5000.0, sr=sr), sr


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
    subprocess.run(cmd, check=True)
    if os.path.exists(wav_path):
        os.remove(wav_path)
    sz = os.path.getsize(ogg_path)
    print(f"Generated {ogg_path} ({sz / 1024:.1f} KB)")


if __name__ == "__main__":
    print("Rendering float64 Studio-Clean 'Warehouse Chill'...")
    lofi_audio, sr = generate_lofi_track()
    export_audio_to_ogg(lofi_audio, sr, "bgm_lofi_shift")

    print("Rendering float64 Studio-Clean 'Industrial Pulse'...")
    ind_audio, sr = generate_industrial_track()
    export_audio_to_ogg(ind_audio, sr, "bgm_industrial_pulse")
    print("Done!")
