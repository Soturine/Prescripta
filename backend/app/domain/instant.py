"""Um instante só, em UTC, para toda comparação entre datas com hora."""

from datetime import UTC, datetime


def as_utc(value: datetime) -> datetime:
    """Sem fuso declarado, o valor é UTC; com fuso, é convertido."""

    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def parse_utc(value: str) -> datetime:
    return as_utc(datetime.fromisoformat(value))
