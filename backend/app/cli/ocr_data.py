"""Baixa os dados de idioma da leitura de imagem: python -m app.cli.ocr_data

Os arquivos vêm do projeto Tesseract (Apache-2.0), em versão fixa, e só ficam se o conteúdo conferir
com o resumo abaixo. Nada do Prescripta é enviado.
"""

from __future__ import annotations

import hashlib
import os
import sys
import urllib.request
from pathlib import Path

from app.core.config import settings

SOURCE = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0"
FILES = {
    "por": "c4932b937207a9514b7514d518b931a99938c02a28a5a5a553f8599ed58b7deb",
    "eng": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
    "spa": "6f2e04d02774a18f01bed44b1111f2cd7f3ba7ac9dc4373cd3f898a40ea6b464",
}


def _matches(content: bytes, language: str) -> bool:
    return hashlib.sha256(content).hexdigest() == FILES[language]


def install(folder: Path) -> list[str]:
    folder.mkdir(parents=True, exist_ok=True)
    fetched = []
    for language in FILES:
        target = folder / f"{language}.traineddata"
        if target.is_file() and _matches(target.read_bytes(), language):
            continue
        with urllib.request.urlopen(f"{SOURCE}/{target.name}", timeout=60) as response:
            content = response.read()
        if not _matches(content, language):
            raise SystemExit(f"{target.name}: conteúdo diferente do esperado; nada foi gravado.")
        partial = target.with_suffix(".partial")
        partial.write_bytes(content)
        os.replace(partial, target)
        fetched.append(language)
    return fetched


def main() -> int:
    folder = Path(settings.ocr_data_dir)
    fetched = install(folder)
    detail = f"baixados: {', '.join(fetched)}" if fetched else "já estava instalada"
    print(f"Leitura de imagem pronta em {folder} ({detail}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
