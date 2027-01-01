"""Fala de cada linha do roteiro, com o tempo de cada palavra. Uso: voice.py <roteiro> [idioma...]"""
import difflib
import hashlib
import json
import sys

import numpy as np
import soundfile as sf

from asr import normal, transcribe, wer
from audio import to_16k
from tts import ENGINES, ROOT


def trimmed(audio, rate, keep=0.04):
    """Tira o silêncio das pontas: a pausa entre falas é do roteiro, não do motor."""
    loud = np.flatnonzero(np.abs(audio) > 0.01 * np.abs(audio).max())
    pad = int(keep * rate)
    return audio[max(0, loud[0] - pad) : loud[-1] + 2 * pad]


def align(text, heard, seconds):
    """Dá a cada palavra do texto escrito o tempo ouvido. Onde a escuta divergiu, reparte o intervalo por letras."""
    words = text.split()
    written = [(i, token) for i, word in enumerate(words) for token in normal(word).split()]
    spoken = [(w, token) for w in heard for token in normal(w.word).split()]
    times = [None] * len(words)
    matcher = difflib.SequenceMatcher(None, [t for _, t in written], [t for _, t in spoken], autojunk=False)
    for a, b, size in matcher.get_matching_blocks():
        for k in range(size):
            i, w = written[a + k][0], spoken[b + k][0]
            times[i] = (min(times[i][0], w.start), max(times[i][1], w.end)) if times[i] else (w.start, w.end)
    i = 0
    while i < len(words):
        if times[i]:
            i += 1
            continue
        j = i
        while j < len(words) and not times[j]:
            j += 1
        start = times[i - 1][1] if i else 0.0
        end = times[j][0] if j < len(words) else seconds
        sizes = np.cumsum([0] + [len(w) for w in words[i:j]]) / sum(len(w) for w in words[i:j])
        for k in range(i, j):
            times[k] = (start + (end - start) * sizes[k - i], start + (end - start) * sizes[k - i + 1])
        i = j
    return [{"word": w, "start": round(float(s), 3), "end": round(float(min(e, seconds)), 3)} for w, (s, e) in zip(words, times)]


def main():
    board_id, *only = sys.argv[1:]
    board = json.loads((ROOT / "storyboards" / f"{board_id}.json").read_text("utf-8"))
    voices = json.loads((ROOT / "pipeline" / "voices.json").read_text("utf-8"))
    pronunciation = json.loads((ROOT / "pipeline" / "pronunciation.json").read_text("utf-8"))
    for locale in only or board["locales"]:
        voice = voices[locale]
        folder = ROOT / "build" / "voice" / board_id / locale
        folder.mkdir(parents=True, exist_ok=True)
        engine, lines = None, {}
        for scene in board["scenes"]:
            for index, line in enumerate(scene["lines"]):
                text = line["say"][locale]
                overrides = {**pronunciation.get(locale, {}), **line.get("pronunciation", {}).get(locale, {})}
                used = {word: form for word, form in overrides.items() if word in text}
                key = hashlib.sha256(json.dumps([voice, text, used], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
                name = f"{scene['id']}.{index}"
                path, cache = folder / f"{name}.{key}.wav", folder / f"{name}.{key}.json"
                if not cache.exists():
                    for old in folder.glob(f"{name}.*"):
                        old.unlink()
                    engine = engine or ENGINES[voice["engine"]](locale)
                    audio, rate = engine.say(text, voice["voice"], voice["speed"], used)
                    audio = trimmed(audio, rate)
                    sf.write(path, audio, rate)
                    seconds = len(audio) / rate
                    heard, words = transcribe(to_16k(audio, rate), locale, "small")
                    cache.write_text(json.dumps({"text": text, "file": str(path), "seconds": round(seconds, 3), "heard": heard, "words": align(text, words, seconds)}, ensure_ascii=False, indent=1), "utf-8")
                lines[name] = json.loads(cache.read_text("utf-8"))
                print(f"{locale} {name}: {lines[name]['seconds']:.1f} s, WER {wer(text, lines[name]['heard']):.2f} | {lines[name]['heard']}", flush=True)
        (folder / "voice.json").write_text(json.dumps({"voice": voice, "lines": lines}, ensure_ascii=False, indent=1), "utf-8")


if __name__ == "__main__":
    main()
