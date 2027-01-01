#!/usr/bin/env python3
"""Confere a vitrine em três idiomas e as imagens dos READMEs contra os manifestos."""

from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs" / "assets"
LOCALES = ("pt-BR", "en-US", "es-ES")
MAX_BYTES = {".webp": 400_000, ".png": 400_000, ".gif": 5_000_000}
MAX_GALLERY_BYTES = 14_000_000
SCENES = """
    account-security ai-settings audit clinical-abstention clinical-check clinical-record
    clinical-result connections dashboard dashboard-dark document-review empty-state error-state
    evidence finance-charge finance-report first-steps forgot-password login medications
    mobile-navigation mobile-schedule organization organization-switch patient-workspace
    patient-workspace-dark pharmacy platform portal-access portal-phone portal-release protocols
    quick-open reconciliation record-templates reports research-analysis research-workspace
    scanned-review schedule schedule-requests signed-notices stock subscription tablet-schedule
    users
""".split()
CROPS = ("blocked", "document-review", "missing-data")
LOGOS = {"logo-dark.png", "logo-light.png"}


def per_locale(names: list[str] | tuple[str, ...]) -> set[str]:
    return {f"{locale}/{name}.webp" for locale in LOCALES for name in names}


def dimensions(data: bytes, suffix: str) -> tuple[int, int]:
    if suffix == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n"):
        return struct.unpack(">II", data[16:24])
    if suffix == ".gif" and data[:6] in {b"GIF87a", b"GIF89a"}:
        return struct.unpack("<HH", data[6:10])
    # WebP com perda, o único que os geradores escrevem. As medidas vêm após o código de início.
    if suffix == ".webp" and data[8:16] == b"WEBPVP8 " and data[23:26] == b"\x9d\x01\x2a":
        width, height = struct.unpack("<HH", data[26:30])
        return width & 0x3FFF, height & 0x3FFF
    raise ValueError("arquivo que não é a imagem que o nome diz")


def check_entry(path: Path, entry: dict[str, Any], minimum: tuple[int, int]) -> list[str]:
    data, suffix = path.read_bytes(), path.suffix
    try:
        width, height = dimensions(data, suffix)
    except (ValueError, struct.error) as error:
        return [str(error)]
    errors = []
    if len(data) > MAX_BYTES[suffix]:
        errors.append(f"passa de {MAX_BYTES[suffix]} bytes")
    if width < minimum[0] or height < minimum[1]:
        errors.append(f"pequena demais: {width}x{height}")
    if viewport := entry.get("viewport"):
        scaled = (viewport["width"] * entry["scale"], viewport["height"] * entry["scale"])
        if (width, height) != scaled:
            errors.append(f"{width}x{height} não é a tela na escala registrada")
    measured = {
        "bytes": len(data),
        "width": width,
        "height": height,
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    errors += [
        f"{field} difere do manifesto"
        for field, value in measured.items()
        if entry.get(field) != value
    ]
    return errors


def check_folder(
    folder: Path, required: set[str], minimum: tuple[int, int]
) -> tuple[list[str], dict[str, Any]]:
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return [f"{folder.name}: manifesto ilegível: {error}"], {"assets": []}
    entries = {entry["file"]: entry for entry in manifest["assets"]}
    present = {
        path.relative_to(folder).as_posix()
        for path in folder.rglob("*")
        if path.is_file() and path.name != "manifest.json"
    }
    errors = [f"{folder.name}/{name}: falta o arquivo" for name in sorted(required - present)]
    errors += [f"{folder.name}/{name}: arquivo inesperado" for name in sorted(present - required)]
    errors += [
        f"{folder.name}/{name}: manifesto e pasta discordam"
        for name in sorted(entries.keys() ^ present)
    ]
    for name in sorted(required & present & entries.keys()):
        found = check_entry(folder / name, entries[name], minimum)
        errors += [f"{folder.name}/{name}: {error}" for error in found]
    return errors, manifest


def main() -> None:
    errors, gallery = check_folder(ASSETS / "current", per_locale(SCENES), (780, 1000))
    total = sum(entry["bytes"] for entry in gallery["assets"])
    if total > MAX_GALLERY_BYTES:
        errors.append(f"current: {total} bytes passam do limite de {MAX_GALLERY_BYTES}")
    # A animação e a miniatura do vídeo vêm de `media/`; quando existem, são conferidas como as demais.
    readme = ASSETS / "readme"
    film = {
        path.relative_to(readme).as_posix()
        for name in ("demo.gif", "video.webp")
        for path in readme.rglob(name)
    }
    found, crops = check_folder(readme, per_locale(CROPS) | LOGOS | film, (320, 160))
    errors += found
    if crops.get("version") != gallery.get("version"):
        errors.append("readme: os recortes são de outra versão da vitrine")
    if errors:
        print("\n".join(errors))
        sys.exit(1)
    print(
        f"Imagens conferidas: vitrine v{gallery['version']} com {len(gallery['assets'])} "
        f"({total / 1e6:.1f} MB) e README com {len(crops['assets'])}."
    )


if __name__ == "__main__":
    main()
