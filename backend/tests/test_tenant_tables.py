"""Toda tabela tem dono conhecido, e o banco aplica o mesmo dono que a exportação e a exclusão."""

from __future__ import annotations

from conftest import (
    ROW_SECURITY,
    finance_security,
    record_security,
    stock_security,
    tenant_security,
)

from app.database.tenant_tables import (
    BY_PARENT,
    IDENTITY,
    OPTIONAL_OWNER,
    PLATFORM,
    SHARED,
    SPECIAL,
    TABLES,
)


def _with_required_owner() -> set[str]:
    return {
        table.name
        for table in TABLES.values()
        if "institution_id" in table.c and not table.c.institution_id.nullable
    }


def _policies() -> set[str]:
    statements = " ".join(rule for item in ROW_SECURITY for rule in item.protect())
    return {
        words.split()[0]
        for words in statements.replace("ALTER TABLE ", "\n").split("\n")
        if "ENABLE ROW LEVEL SECURITY" in words
    }


def test_every_table_has_exactly_one_kind_of_owner() -> None:
    groups = [
        _with_required_owner(),
        set(BY_PARENT),
        OPTIONAL_OWNER,
        SPECIAL,
        IDENTITY,
        SHARED,
        PLATFORM,
    ]
    assert set().union(*groups) == set(TABLES)
    assert sum(map(len, groups)) == len(TABLES)


def test_the_database_protects_every_table_that_belongs_to_someone() -> None:
    assert _policies() == set(TABLES) - SHARED - PLATFORM


def test_dependent_rows_follow_the_same_parent_in_the_policy_and_in_the_export() -> None:
    by_author = {table: ("user_id", "users") for table in tenant_security.BY_AUTHOR}
    policies = (
        tenant_security.BY_PARENT
        | record_security.BY_PARENT
        | finance_security.BY_PARENT
        | stock_security.BY_PARENT
        | by_author
    )
    assert {table: BY_PARENT[table] for table in policies} == policies


def test_a_shared_table_never_carries_patient_or_staff_as_required_data() -> None:
    for name in SHARED:
        for column in TABLES[name].columns:
            targets = {key.column.table.name for key in column.foreign_keys}
            assert "patients" not in targets, (name, column.name)
            assert "users" not in targets or column.nullable, (name, column.name)
