import numpy as np


def to_16k(audio, rate):
    """Reduz para 16 kHz com um passa-baixa curto; basta para o transcritor."""
    count = int(len(audio) * 16000 / rate)
    cutoff = min(1.0, 16000 / rate) * 0.9
    taps = np.arange(-48, 49)
    kernel = np.sinc(taps * cutoff) * np.hamming(97)
    return np.interp(np.arange(count) * rate / 16000, np.arange(len(audio)), np.convolve(audio, kernel / kernel.sum(), "same")).astype(np.float32)


def silences(audio, rate, floor=0.002, shortest=0.3):
    """Trechos quietos como [(início, fim)] em segundos."""
    frame = rate // 50
    quiet = np.sqrt((audio[: len(audio) // frame * frame].reshape(-1, frame) ** 2).mean(1)) < floor
    edges = np.flatnonzero(np.diff(np.r_[0, quiet.astype(int), 0]))
    return [(a / 50, b / 50) for a, b in zip(edges[::2], edges[1::2]) if (b - a) / 50 >= shortest]
