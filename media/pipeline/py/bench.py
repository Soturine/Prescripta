"""Mesmo parágrafo em cada voz candidata: WER por dois transcritores, duração, pico e silêncios."""
import json
import sys

import numpy as np
import soundfile as sf

from asr import normal, transcribe, wer
from audio import silences, to_16k
from tts import ENGINES, ROOT

TEXTS = {
    "pt-BR": "O Prescripta é um projeto educacional. A equipe cadastra a dipirona e o paracetamol pelo princípio ativo. As fontes brasileiras, como a Anvisa, vêm primeiro. Os dados ficam no PostgreSQL, em uma estrutura multi-tenant, e a importação usa o padrão FHIR.",
    "en-US": "Prescripta is an educational project. The team records dipyrone and paracetamol by active ingredient. Brazilian sources, such as Anvisa, come first. Data is stored in PostgreSQL, with a multi-tenant design, and imports use the FHIR standard.",
    "es-ES": "Prescripta es un proyecto educativo. El equipo registra la dipirona y el paracetamol por principio activo. Las fuentes brasileñas, como Anvisa, van primero. Los datos se guardan en PostgreSQL, con un diseño multi-tenant, y la importación usa el estándar FHIR.",
}
VOICES = {
    "pt-BR": [("kokoro", "pm_alex"), ("kokoro", "pf_dora"), ("piper", "pt_BR-faber-medium"), ("piper", "pt_BR-cadu-medium"), ("supertonic", "F1"), ("supertonic", "M1")],
    "en-US": [("kokoro", "af_heart"), ("kokoro", "am_michael"), ("piper", "en_US-joe-medium"), ("supertonic", "F1"), ("supertonic", "M1")],
    "es-ES": [("kokoro", "ef_dora"), ("kokoro", "em_alex"), ("piper", "es_ES-davefx-medium"), ("piper", "es_ES-sharvard-medium#1"), ("supertonic", "F1"), ("supertonic", "M1")],
}
TERMS = {
    "pt-BR": ["prescripta", "anvisa", "fhir", "postgresql", "tenant", "princípio ativo", "dipirona", "paracetamol"],
    "en-US": ["prescripta", "anvisa", "fhir", "postgresql", "tenant", "active ingredient", "dipyrone", "paracetamol"],
    "es-ES": ["prescripta", "anvisa", "fhir", "postgresql", "tenant", "principio activo", "dipirona", "paracetamol"],
}


def main():
    overrides = json.loads((ROOT / "pipeline" / "pronunciation.json").read_text("utf-8")) if "--overrides" in sys.argv else {}
    out = ROOT / "bench" / ("overrides" if overrides else "raw")
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    chosen = json.loads((ROOT / "pipeline" / "voices.json").read_text("utf-8"))
    for lang, voices in VOICES.items():
        if overrides:
            voices = [(chosen[lang]["engine"], chosen[lang]["voice"])]
        engines = {}
        for engine, voice in voices:
            speaker = engines.setdefault(engine, None) or ENGINES[engine](lang)
            engines[engine] = speaker
            audio, rate = speaker.say(TEXTS[lang], voice, 1.0, overrides.get(lang, {}))
            sf.write(out / f"{lang}.{engine}.{voice.replace('#', '-')}.wav", audio, rate)
            row = {"lang": lang, "engine": engine, "voice": voice, "seconds": round(len(audio) / rate, 1), "peak": round(float(np.abs(audio).max()), 3),
                   "clipped": int((np.abs(audio) >= 0.999).sum()), "longest_silence": round(max((b - a for a, b in silences(audio, rate)), default=0), 2)}
            for size in ("small", "turbo"):
                heard, _ = transcribe(to_16k(audio, rate), lang, size)
                row[f"wer_{size}"] = round(wer(TEXTS[lang], heard), 3)
                row[f"missed_{size}"] = [t for t in TERMS[lang] if t not in normal(heard)]
                row[f"heard_{size}"] = heard
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
    (out / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), "utf-8")


main()
