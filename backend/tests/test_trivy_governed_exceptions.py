"""Evidência de release deriva as exceções Trivy do arquivo real e bloqueia exceção vencida."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "trivy_governed_exceptions", ROOT / "scripts" / "trivy_governed_exceptions.py"
)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


def test_current_file_has_only_the_accepted_exception(capsys) -> None:
    assert module.main([str(ROOT / ".trivyignore.yaml"), "--today", "2026-12-30"]) == 0
    assert json.loads(capsys.readouterr().out) == [
        {"id": "CVE-2026-146838", "expired_at": "2027-01-31"}
    ]


def test_accepted_exception_blocks_release_after_its_deadline(capsys) -> None:
    assert module.main([str(ROOT / ".trivyignore.yaml"), "--today", "2027-02-01"]) == 1
    assert "CVE-2026-146838: vencida" in capsys.readouterr().err


def test_expired_exception_blocks_release(tmp_path, capsys) -> None:
    path = tmp_path / "ignore.yaml"
    path.write_text(
        "vulnerabilities:\n  - id: CVE-0000-1\n    expired_at: 2026-09-07\n", encoding="utf-8"
    )
    assert module.main([str(path), "--today", "2026-11-08"]) == 1
    assert "vencida" in capsys.readouterr().err


def test_missing_expiry_blocks_release(tmp_path) -> None:
    path = tmp_path / "ignore.yaml"
    path.write_text("vulnerabilities:\n  - id: CVE-0000-2\n", encoding="utf-8")
    assert module.main([str(path), "--today", "2026-11-08"]) == 1


def test_empty_policy_is_allowed(tmp_path, capsys) -> None:
    path = tmp_path / "ignore.yaml"
    path.write_text("vulnerabilities: []\n", encoding="utf-8")
    assert module.main([str(path)]) == 0
    assert json.loads(capsys.readouterr().out) == []
