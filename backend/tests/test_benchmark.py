"""A medição da qualificação precisa rodar com as regras de hoje.

Ela só é chamada na véspera de uma versão. Sem este teste, uma regra nova a quebra sem ninguém ver.
O tempo não é cobrado aqui: a máquina da suíte está ocupada com o resto.
"""

from __future__ import annotations

import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_the_qualification_benchmark_runs_with_todays_rules(
    capsys: pytest.CaptureFixture[str],
) -> None:
    policy = json.loads((ROOT / "docs/release-policy.json").read_text(encoding="utf-8"))
    runpy.run_path(str(ROOT / policy["benchmark_script"]))["main"]()
    measured = json.loads(capsys.readouterr().out)
    assert set(measured["elapsed_ms"]) == set(measured["budgets_ms"])
