#!/usr/bin/env python3
"""Validate the stable product gallery and release-scoped visual evidence."""

from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
ASSETS_ROOT = ROOT / "docs" / "assets"
MAX_BYTES = {".png": 2_000_000, ".gif": 5_000_000, ".mp4": 8_000_000, ".vtt": 20_000}
CURRENT_FILES = {
    "overview.gif",
    "overview.mp4",
    "overview.pt-BR.vtt",
    "overview.en-US.vtt",
    "overview.es-ES.vtt",
    "account-security.png",
    "ai-settings.png",
    "audit.png",
    "clinical-abstention.png",
    "clinical-check.png",
    "clinical-result.png",
    "dashboard-dark.png",
    "dashboard.png",
    "finance-charge.png",
    "finance-report.png",
    "stock.png",
    "subscription.png",
    "dashboard-en-US.png",
    "dashboard-es-ES.png",
    "connections.png",
    "quick-open.png",
    "signed-notices.png",
    "document-review.png",
    "evidence.png",
    "login.png",
    "medications.png",
    "mobile-navigation.png",
    "mobile-schedule.png",
    "clinical-record.png",
    "record-templates.png",
    "scanned-review.png",
    "organization.png",
    "organization-switch.png",
    "overview-poster.png",
    "patient-workspace.png",
    "patient-workspace-dark.png",
    "pharmacy.png",
    "platform.png",
    "portal-access.png",
    "portal-phone.png",
    "portal-release.png",
    "protocols.png",
    "reconciliation.png",
    "reports.png",
    "research-analysis.png",
    "research-workspace.png",
    "schedule.png",
    "users.png",
}


def dimensions(data: bytes, suffix: str) -> tuple[int, int]:
    if suffix == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n"):
        return struct.unpack(">II", data[16:24])
    if suffix == ".gif" and data[:6] in {b"GIF87a", b"GIF89a"}:
        return struct.unpack("<HH", data[6:10])
    if suffix == ".mp4" and data[4:8] == b"ftyp":
        # Largura e altura da faixa de vídeo ficam no fim do tkhd, em ponto fixo 16.16.
        header = data.index(b"tkhd")
        size = struct.unpack(">I", data[header - 4 : header])[0]
        width, height = struct.unpack(">II", data[header + size - 12 : header + size - 4])
        return width >> 16, height >> 16
    raise ValueError("invalid media signature")


def validate_gallery(
    directory: Path,
    *,
    expected_version: str | None,
    required: set[str] | None,
    minimum: tuple[int, int] = (320, 400),
) -> tuple[list[str], str, int]:
    errors: list[str] = []
    manifest_path = directory / "manifest.json"
    if not directory.is_dir():
        return [f"Asset directory missing: {directory.relative_to(ROOT)}"], "", 0
    if not manifest_path.is_file():
        return [f"Asset manifest missing: {manifest_path.relative_to(ROOT)}"], "", 0
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        return [f"Invalid asset manifest {manifest_path.relative_to(ROOT)}: {exc}"], "", 0

    manifest_version = str(manifest.get("version", ""))
    if expected_version is not None and manifest_version != expected_version:
        errors.append(
            f"Manifest {directory.name} is {manifest_version!r}; expected {expected_version!r}."
        )
    entries = {
        entry.get("file"): entry
        for entry in manifest.get("assets", [])
        if isinstance(entry, dict) and isinstance(entry.get("file"), str)
    }
    actual = {
        path.name
        for path in directory.iterdir()
        if path.is_file() and path.suffix.lower() in MAX_BYTES
    }
    expected = required if required is not None else actual
    for name in sorted(expected):
        asset = directory / name
        if not asset.is_file():
            errors.append(f"Required asset missing: {directory.name}/{name}")
            continue
        data = asset.read_bytes()
        suffix = asset.suffix.lower()
        if not data:
            errors.append(f"Empty asset: {directory.name}/{name}")
            continue
        if len(data) > MAX_BYTES[suffix]:
            errors.append(f"Asset exceeds {MAX_BYTES[suffix]} bytes: {directory.name}/{name}")
        measured: dict[str, object] = {}
        if suffix == ".vtt":
            if not data.startswith(b"WEBVTT") or b"-->" not in data:
                errors.append(f"{directory.name}/{name}: invalid captions")
        else:
            try:
                width, height = dimensions(data, suffix)
            except (ValueError, struct.error) as exc:
                errors.append(f"{directory.name}/{name}: {exc}")
                continue
            if width < minimum[0] or height < minimum[1]:
                errors.append(
                    f"Insufficient dimensions in {directory.name}/{name}: {width}x{height}"
                )
            measured = {"width": width, "height": height}
        entry = entries.get(name)
        if entry is None:
            errors.append(f"Asset missing from manifest: {directory.name}/{name}")
            continue
        for field, value in {
            "bytes": len(data),
            **measured,
            "sha256": hashlib.sha256(data).hexdigest(),
        }.items():
            if entry.get(field) != value:
                errors.append(f"Manifest mismatch in {directory.name}/{name}.{field}")

    extras = set(entries) - expected
    missing_entries = actual - set(entries)
    if extras:
        errors.append(f"Unexpected manifest entries in {directory.name}: {', '.join(sorted(extras))}")
    if missing_entries:
        errors.append(
            f"Unmanifested assets in {directory.name}: {', '.join(sorted(missing_entries))}"
        )
    return errors, manifest_version, len(expected)


current_manifest = json.loads(
    (ASSETS_ROOT / "current" / "manifest.json").read_text(encoding="utf-8")
)
current_version = str(current_manifest.get("version", ""))
errors, _, current_count = validate_gallery(
    ASSETS_ROOT / "current",
    expected_version=None,
    required=CURRENT_FILES,
)

readme_errors, _, readme_count = validate_gallery(
    ASSETS_ROOT / "readme",
    expected_version=current_version,
    required={
        "blocked.png",
        "demo.gif",
        "document-review.png",
        "logo-dark.png",
        "logo-light.png",
        "missing-data.png",
    },
    minimum=(320, 160),
)
errors.extend(readme_errors)

release_dir = ASSETS_ROOT / f"v{VERSION}"
release_errors, _, release_count = validate_gallery(
    release_dir,
    expected_version=VERSION,
    required=None,
)
errors.extend(release_errors)
for path in release_dir.glob("*.*") if release_dir.is_dir() else []:
    if path.suffix.lower() in MAX_BYTES and f"-v{VERSION}" not in path.stem:
        errors.append(f"Release asset lacks version suffix: {path.name}")

if errors:
    print("\n".join(errors))
    sys.exit(1)
print(
    f"Assets OK: stable gallery v{current_version} ({current_count}) and "
    f"release v{VERSION} ({release_count}); README ({readme_count})."
)
