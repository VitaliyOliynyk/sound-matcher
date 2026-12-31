"""Syntetyczne sygnały testowe: wspólna „muzyka + efekty” i różne „dialogi”."""
from __future__ import annotations

import struct
import subprocess
import wave
from pathlib import Path

import numpy as np

FONT_MIME = "application/x-truetype-font"


def music(duration: float, sr: int, seed: int, density: float = 3.0) -> np.ndarray:
    """Nuty o losowych wysokościach i wybrzmieniach + krótkie szumowe „efekty”."""
    rng = np.random.default_rng(seed)
    n = int(duration * sr)
    x = np.zeros(n, dtype=np.float64)
    for t0 in rng.uniform(0, duration, int(duration * density)):
        f = 100.0 * 2 ** rng.uniform(0, 4.3)
        d = rng.uniform(0.1, 0.6)
        m = int(d * sr)
        i0 = int(t0 * sr)
        m = min(m, n - i0)
        t = np.arange(m) / sr
        x[i0:i0 + m] += rng.uniform(0.05, 0.2) * np.sin(2 * np.pi * f * t) * np.exp(-t / (d / 3))
    for t0 in rng.uniform(0, duration, int(duration * 0.7)):
        m = int(rng.uniform(0.05, 0.3) * sr)
        i0 = int(t0 * sr)
        m = min(m, n - i0)
        x[i0:i0 + m] += rng.uniform(0.05, 0.15) * rng.standard_normal(m) * np.hanning(m)
    return x


def dialog(duration: float, sr: int, seed: int) -> np.ndarray:
    """Szum w paśmie mowy modulowany sylabami, z pauzami (inny dla każdego „języka”)."""
    rng = np.random.default_rng(seed)
    n = int(duration * sr)
    noise = rng.standard_normal(n)
    spec = np.fft.rfft(noise)
    freqs = np.fft.rfftfreq(n, 1 / sr)
    spec[(freqs < 300) | (freqs > 3000)] = 0
    band = np.fft.irfft(spec, n)
    band /= np.abs(band).max()
    t = np.arange(n) / sr
    syll = np.clip(np.sin(2 * np.pi * rng.uniform(3, 5) * t + rng.uniform(0, 6)), 0, None)
    gate = np.zeros(n)
    pos = 0.0
    while pos < duration:
        talk = rng.uniform(1, 4)
        gate[int(pos * sr):int(min(duration, pos + talk) * sr)] = 1
        pos += talk + rng.uniform(0.5, 2)
    return 0.15 * band * syll * gate


def speedup(x: np.ndarray, num: int, den: int) -> np.ndarray:
    """Przyspieszenie num/den razem z tonem (jak PAL speedup)."""
    from scipy.signal import resample_poly
    return resample_poly(x, den, num)


def write_wav(path: Path, x: np.ndarray, sr: int, channels: int = 2) -> None:
    y = np.clip(x / max(1.0, np.abs(x).max() * 1.05), -1, 1)
    pcm = (y * 32767).astype("<i2")
    pcm = np.repeat(pcm[:, None], channels, axis=1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def make_media(ffmpeg: str, out: Path, wavs: list[tuple[Path, str]], duration: float,
               vcodec: str = "mpeg4", acodec: str = "aac", srt: Path | None = None,
               scodec: str | None = None, audio_delay: float = 0.0, abitrate: str = "128k",
               cover: Path | None = None, sub_disposition: str | None = None, font: Path | None = None) -> Path:
    """Plik z wideo (szara plansza) i podanymi ścieżkami audio (ścieżka, język).

    cover: obraz dołączony jako załącznik MKV (ffmpeg pokazuje go jako okładkę/attached_pic).
    font: zwykły załącznik MKV (ffmpeg pokazuje go jako strumień bez pakietów).
    """
    cmd = [ffmpeg, "-nostdin", "-v", "error", "-y",
           "-f", "lavfi", "-i", f"color=c=gray:s=160x120:r=25:d={duration}"]
    for wav, _ in wavs:
        cmd += ["-i", str(wav)]
    if srt:
        cmd += ["-i", str(srt)]
    cmd += ["-map", "0:v"]
    for i in range(len(wavs)):
        cmd += ["-map", f"{i + 1}:a"]
    if srt:
        cmd += ["-map", f"{len(wavs) + 1}:s", "-c:s", scodec or "srt"]
        if sub_disposition:
            cmd += ["-disposition:s:0", sub_disposition]
    if cover:
        cmd += ["-attach", str(cover), "-metadata:s:t:0", "mimetype=image/jpeg"]
    if font:
        cmd += ["-attach", str(font), f"-metadata:s:t:{1 if cover else 0}", f"mimetype={FONT_MIME}"]
    cmd += ["-c:v", vcodec, "-q:v", "8", "-c:a", acodec, "-b:a", abitrate]
    for i, (_, lang) in enumerate(wavs):
        cmd += [f"-metadata:s:a:{i}", f"language={lang}"]
    final = out
    if audio_delay:
        out = out.with_name(out.stem + ".nodelay" + out.suffix)
    cmd += ["-t", str(duration), str(out)]
    subprocess.run(cmd, check=True, timeout=120)
    if audio_delay:
        # audio startuje później niż obraz: przesunięcie znaczników przy remuksie
        subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(out),
                        "-itsoffset", str(audio_delay), "-i", str(out),
                        "-map", "0:v", "-map", "1:a", "-map", "0:s?", "-c", "copy", str(final)],
                       check=True, timeout=120)
    return final


def make_cover(ffmpeg: str, out: Path) -> Path:
    subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=64x64",
                    "-frames:v", "1", str(out)], check=True, timeout=60)
    return out


def make_sup(out: Path, times: list[float]) -> Path:
    """Napisy PGS (Blu-ray): w każdej podanej chwili obrazek 1x1, znikający po sekundzie."""
    def segment(t: float, kind: int, body: bytes) -> bytes:
        return b"PG" + struct.pack(">IIBH", round(t * 90000), 0, kind, len(body)) + body

    data = b""
    window = bytes([1, 0]) + struct.pack(">HHHH", 0, 0, 1, 1)
    for k, t in enumerate(times):
        head = struct.pack(">HHB", 160, 120, 0x10)
        show = head + struct.pack(">HBBBB", 2 * k, 0x80, 0, 0, 1) + struct.pack(">HBBHH", 0, 0, 0, 0, 0)
        clear = head + struct.pack(">HBBBB", 2 * k + 1, 0, 0, 0, 0)
        rle = bytes([1, 0, 0])
        image = struct.pack(">HBB", 0, 0, 0xC0) + (len(rle) + 4).to_bytes(3, "big") + struct.pack(">HH", 1, 1) + rle
        data += (segment(t, 0x16, show) + segment(t, 0x17, window)
                 + segment(t, 0x14, bytes([0, 0, 1, 235, 128, 128, 255])) + segment(t, 0x15, image)
                 + segment(t, 0x80, b""))
        data += segment(t + 1, 0x16, clear) + segment(t + 1, 0x17, window) + segment(t + 1, 0x80, b"")
    out.write_bytes(data)
    return out
