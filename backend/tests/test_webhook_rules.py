"""As contas dos avisos, sem banco nem rede."""

import base64
from datetime import UTC, datetime, timedelta

from app.domain.webhook import BACKOFF, HISTORY_FOR, KEEP_FOR, new_secret, retry_after, sign


def test_the_signature_matches_the_published_example() -> None:
    """Exemplo da própria especificação do Standard Webhooks, para não conferir a conta com ela."""

    assert sign(
        "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw",
        "msg_p5jXN8AQM9LWM0D4loKWxJek",
        1614265330,
        b'{"test": 2432232314}',
    ) == "v1,g0hM9SsE+OTPJTGt/tmIKtSyZlE3uFJELVlNIOLJ1OE="


def test_waiting_grows_and_ends() -> None:
    now = datetime(2026, 12, 31, tzinfo=UTC)
    waits = [retry_after(attempt, now) - now for attempt in range(1, len(BACKOFF) + 1)]
    assert waits == sorted(waits) == list(BACKOFF)
    assert retry_after(len(BACKOFF) + 1, now) is None


def test_the_queue_gives_up_before_the_notice_is_too_old() -> None:
    """Senão a última tentativa nunca aconteceria, e o aviso sumiria do histórico antes do fim."""

    assert BACKOFF[0] == timedelta(minutes=1)
    assert timedelta(days=1) < sum(BACKOFF, timedelta()) < KEEP_FOR < HISTORY_FOR


def test_a_secret_has_256_bits_and_never_repeats() -> None:
    first, second = new_secret(), new_secret()
    assert first != second
    assert first.startswith("whsec_")
    assert len(base64.b64decode(first.removeprefix("whsec_"))) == 32
