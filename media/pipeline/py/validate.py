"""Escuta o arquivo final e compara com o roteiro. Uso: validate.py <mp4> <timeline.json>; responde em JSON."""
import json
import subprocess
import sys

import numpy as np

from asr import transcribe, wer
from audio import silences


def decode(video, rate):
    """O ffmpeg já é requisito; o leitor do faster-whisper quebra com versões novas do PyAV."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-af", "pan=mono|c0=c0", "-ar", str(rate), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def main():
    video, timeline_path = sys.argv[1:]
    timeline = json.load(open(timeline_path, encoding="utf-8"))
    audio = decode(video, 16000)
    full = decode(video, 48000)
    script = " ".join(line["text"] for line in timeline["lines"])
    heard, _ = transcribe(audio, timeline["locale"], "turbo")
    print(json.dumps({
        "wer": round(wer(script, heard), 3), "script": script, "heard": heard,
        "clipped": int((np.abs(full) >= 0.999).sum()),
        "silences": [[round(a, 2), round(b, 2)] for a, b in silences(audio, 16000) if b - a >= 1],
    }, ensure_ascii=False))


main()
