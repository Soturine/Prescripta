"""Síntese de voz local. Cada motor recebe texto e devolve (áudio mono float32, taxa).

Pronúncia: um dicionário {palavra: forma}. Forma simples é uma regrafia ("Prescrípta"); forma entre
barras é IPA ("/pɾeskɾˈiptɐ/") e vai direto ao motor, sem passar pelo conversor de grafia.
"""
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "models"
THREADS = 4


def split_overrides(text, overrides):
    """Aplica as regrafias e separa os trechos em IPA: [(é_ipa, palavra, conteúdo)]."""
    plain = {k: v for k, v in overrides.items() if not v.startswith("/")}
    ipa = {k: v.strip("/") for k, v in overrides.items() if v.startswith("/")}
    bounded = lambda words: r"(?<!\w)(" + "|".join(map(re.escape, sorted(words, key=len, reverse=True))) + r")(?!\w)"
    if plain:
        text = re.sub(bounded(plain), lambda m: plain[m[1]], text)
    if not ipa:
        return [(False, text, text)]
    return [(i % 2 == 1, piece, ipa.get(piece, piece)) for i, piece in enumerate(re.split(bounded(ipa), text)) if piece]


class KokoroEngine:
    name, version, license = "Kokoro-82M v1.0 (kokoro-onnx 0.7.0)", "1.0", "https://huggingface.co/hexgrad/Kokoro-82M (Apache-2.0)"

    def __init__(self, lang):
        import onnxruntime as rt
        from kokoro_onnx import Kokoro

        options = rt.SessionOptions()
        options.intra_op_num_threads = THREADS
        session = rt.InferenceSession(str(MODELS / "kokoro-v1.0.onnx"), options, providers=["CPUExecutionProvider"])
        self.model = Kokoro.from_session(session, str(MODELS / "voices-v1.0.bin"))
        self.lang = lang
        if lang == "en-US":
            from misaki import en, espeak

            self.english = en.G2P(trf=False, british=False, fallback=EspeakFallback(self.espeak))

    def espeak(self, text, lang):
        import phonemizer

        out = phonemizer.phonemize(text, lang, preserve_punctuation=True, with_stress=True, language_switch="remove-flags")
        return " ".join(out.split())

    def phonemes(self, text, overrides):
        pieces = split_overrides(text, overrides)
        if self.lang == "en-US":
            marked = "".join(f"[{word}](/{value}/)" if is_ipa else value for is_ipa, word, value in pieces)
            return self.english(marked)[0]
        out = ""
        for is_ipa, _, value in pieces:
            if is_ipa:
                out += value
                continue
            spoken = self.espeak(value, {"pt-BR": "pt-br", "es-ES": "es"}[self.lang]) if re.search(r"\w", value) else value.strip()
            out += (" " if value[:1].isspace() else "") + spoken + (" " if value[-1:].isspace() else "")
        return " ".join(out.split())

    def say(self, text, voice, speed, overrides):
        audio, rate = self.model.create(self.phonemes(text, overrides), voice, speed, is_phonemes=True, sentence_pause=0.42, clause_pause=0.16)
        return np.asarray(audio, np.float32), rate


class EspeakFallback:
    """Palavras fora do dicionário do misaki passam pelo espeak-ng, com os símbolos do modelo."""

    SWAPS = [("dʒ", "ʤ"), ("tʃ", "ʧ"), ("eɪ", "A"), ("aɪ", "I"), ("aʊ", "W"), ("ɔɪ", "Y"), ("oʊ", "O"), ("əʊ", "O"),
             ("ɚ", "əɹ"), ("ɜː", "ɜ"), ("r", "ɹ"), ("x", "k"), ("ɐ", "ə"), ("ː", ""), ("ɬ", "l"), ("ʔ", "t")]

    def __init__(self, espeak):
        self.espeak = espeak

    def __call__(self, token):
        out = self.espeak(token.text, "en-us")
        for old, new in self.SWAPS:
            out = out.replace(old, new)
        return out, 2


class PiperEngine:
    name, version = "Piper (piper-tts 1.9.3)", "1.9.3"

    def __init__(self, lang):
        self.loaded = {}

    def say(self, text, voice, speed, overrides):
        import onnxruntime as rt
        from piper_tts import PiperVoice, SynthesisConfig

        name, _, speaker = voice.partition("#")
        if name not in self.loaded:
            self.loaded[name] = PiperVoice.load(str(MODELS / "piper" / f"{name}.onnx"))
        marked = "".join(f"[[ {value} ]]" if is_ipa else value for is_ipa, _, value in split_overrides(text, overrides))
        config = SynthesisConfig(speaker_id=int(speaker) if speaker else None, length_scale=1 / speed, sentence_silence=0.35)
        chunks = list(self.loaded[name].synthesize(marked, config))
        return np.concatenate([c.audio_float_array for c in chunks]).astype(np.float32), chunks[0].sample_rate


class SupertonicEngine:
    """Só para comparação: a licença OpenRAIL do modelo impõe restrições de uso também às saídas."""

    name, version = "Supertonic 3 (supertonic 1.3.1)", "3"

    def __init__(self, lang):
        from supertonic import TTS

        self.lang = lang[:2]
        self.model = TTS(model="supertonic-3", model_dir=str(MODELS / "supertonic-3"), auto_download=False, intra_op_num_threads=THREADS)

    def say(self, text, voice, speed, overrides):
        text = "".join(word for _, word, _ in split_overrides(text, overrides))
        audio, _ = self.model.synthesize(text, voice_style=self.model.get_voice_style(voice_name=voice), lang=self.lang, speed=speed)
        return np.asarray(audio, np.float32).ravel(), self.model.sample_rate


ENGINES = {"kokoro": KokoroEngine, "piper": PiperEngine, "supertonic": SupertonicEngine}
