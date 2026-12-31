"""A tela de contas parte destes modelos; divergir do servidor concede ou retira acesso sem aviso.

Para atualizar depois de mudar `app/domain/user.py`:
`python -m tests.test_role_templates_parity` na pasta `backend`.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.domain.user import OPTIONAL_CAPABILITIES, ROLE_PROFESSION, capability_values

PATH = Path(__file__).resolve().parents[2] / "frontend" / "src" / "config" / "roleTemplates.json"


def _expected() -> dict[str, dict[str, object]]:
    return {
        role.value: {
            "profession": profession.value,
            "capabilities": capability_values(profession),
            "optional": [item.value for item in OPTIONAL_CAPABILITIES.get(profession, ())],
        }
        for role, profession in ROLE_PROFESSION.items()
    }


def test_interface_role_templates_match_the_server() -> None:
    assert json.loads(PATH.read_text(encoding="utf-8")) == _expected()


if __name__ == "__main__":
    PATH.write_text(json.dumps(_expected(), indent=2) + "\n", encoding="utf-8", newline="\n")
