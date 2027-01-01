"""Transcrição local para medir a fala (WER) e achar o tempo de cada palavra."""
import re
import unicodedata

import jiwer

from tts import MODELS, THREADS

_models = {}


def transcribe(audio_16k, lang, size="turbo"):
    from faster_whisper import WhisperModel

    if size not in _models:
        _models[size] = WhisperModel(str(MODELS / f"whisper-{size}"), device="cpu", compute_type="int8", cpu_threads=THREADS)
    segments, _ = _models[size].transcribe(audio_16k, language=lang[:2], beam_size=5, word_timestamps=True, condition_on_previous_text=False, temperature=0)
    segments = list(segments)
    return " ".join(s.text.strip() for s in segments), [w for s in segments for w in s.words]


def normal(text):
    text = unicodedata.normalize("NFC", text.lower()).replace("-", " ").replace("_", " ")
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def wer(reference, heard):
    return jiwer.wer(normal(reference), normal(heard))
