"""Avisos a outros sistemas: quem recebe, o que entra na fila e a entrega assinada.

O aviso leva o tipo e a referência, nunca o dado. Quem recebe busca o resto pela conexão, que olha
escopo e vínculo na hora. Por isso o mesmo vale para o envio: sem acesso ao paciente, não há aviso.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from sqlalchemy import and_, delete, insert, inspect, or_, select, update
from sqlalchemy.event import listens_for
from sqlalchemy.orm import Session, selectinload

from app.core.config import is_local_environment, settings
from app.core.security import seal, unseal
from app.core.version import APP_VERSION
from app.database.connection_models import ApiConnectionModel
from app.database.models import ClinicalImportBatchModel, PatientModel, UserModel
from app.database.webhook_models import WebhookDeliveryModel, WebhookModel
from app.domain.connection import NEEDS, ConnectionProblem, ConnectionStatus
from app.domain.instant import as_utc
from app.domain.organization import Module
from app.domain.webhook import (
    BACKOFF,
    HISTORY_FOR,
    KEEP_FOR,
    SCOPE_FOR,
    DeliveryStatus,
    WebhookEvent,
    new_secret,
    retry_after,
    sign,
)
from app.schemas.webhook_schema import WebhookDeliveryRead, WebhookIssued, WebhookRead, WebhookWrite
from app.services.audit_service import AuditService
from app.services.connection_service import status_of
from app.services.object_authorization import ObjectAuthorizationService
from app.services.organization_service import modules_of
from app.services.outbound_http import (
    OutboundRedirectBlocked,
    SafeOutboundHTTPClient,
    SafeOutboundHTTPError,
)
from app.services.safe_url import OutboundNameNotResolvedError, UnsafeOutboundURLError

LOOPBACK = {"localhost", "127.0.0.1"}
TIMEOUT_SECONDS = 10
# O que uma conexão consegue ler do paciente. Mudança de telefone não interessa a quem não o recebe.
EXPORTED = (
    "name",
    "birth_date",
    "allergies",
    "comorbidities",
    "current_medications",
    "confirmed_absent",
)


# Entrada na fila --------------------------------------------------------------------------


@listens_for(Session, "after_flush")
def _queue_changes(session: Session, _context: object) -> None:
    """Pega qualquer caminho de escrita, na mesma transação: se ela não vale, o aviso não existe."""

    for item in session.new | session.dirty:
        if isinstance(item, PatientModel):
            if item.institution_id and _changed(item, EXPORTED):
                _queue(
                    session,
                    item.institution_id,
                    WebhookEvent.PATIENT_CHANGED,
                    f"Patient/{item.id}",
                )
        elif isinstance(item, ClinicalImportBatchModel):
            origin = (item.idempotency_key or "").split(":")
            if (
                origin[0] == "connection"
                and origin[1].isdigit()
                and item.status in {"accepted", "rejected"}
                and _changed(item, ("status",))
            ):
                _queue(
                    session,
                    item.institution_id,
                    WebhookEvent.IMPORT_REVIEWED,
                    f"import/{item.id}",
                    connection_id=int(origin[1]),
                )


def _changed(item: object, names: Iterable[str]) -> bool:
    attributes = inspect(item).attrs
    return any(attributes[name].history.has_changes() for name in names)


def _queue(
    session: Session,
    institution_id: str,
    event: WebhookEvent,
    subject: str,
    *,
    connection_id: int | None = None,
) -> None:
    # A trava impede que os avisos sejam retirados no meio e derrubem a gravação do paciente.
    statement = (
        select(WebhookModel.id, WebhookModel.events)
        .join(ApiConnectionModel, ApiConnectionModel.id == WebhookModel.connection_id)
        .where(
            WebhookModel.institution_id == institution_id,
            ApiConnectionModel.revoked_at.is_(None),
            ApiConnectionModel.expires_at > datetime.now(UTC),
        )
        .with_for_update(read=True, key_share=True, of=WebhookModel)
    )
    if connection_id is not None:
        statement = statement.where(WebhookModel.connection_id == connection_id)
    connection = session.connection()
    rows = [
        _row(institution_id, webhook_id, event, subject)
        for webhook_id, events in connection.execute(statement)
        if event in events
    ]
    if rows:
        connection.execute(insert(WebhookDeliveryModel), rows)


def _row(institution_id: str, webhook_id: int, event: WebhookEvent, subject: str) -> dict:
    now = datetime.now(UTC)
    return {
        "institution_id": institution_id,
        "webhook_id": webhook_id,
        "message_id": f"msg_{uuid4().hex}",
        "event": event.value,
        "subject": subject,
        "status": DeliveryStatus.PENDING.value,
        "attempts": 0,
        "next_attempt_at": now,
        "created_at": now,
    }


# Cadastro ---------------------------------------------------------------------------------


class WebhookService:
    """Só a administração escolhe para onde os avisos vão."""

    def __init__(self, db: Session, user: UserModel) -> None:
        self.db = db
        self.user = user

    def list(self) -> list[WebhookRead]:
        return [
            self._read(item)
            for item in self.db.scalars(
                select(WebhookModel)
                .where(WebhookModel.institution_id == self.user.institution_id)
                .order_by(WebhookModel.id)
            )
        ]

    def save(self, connection_id: int, payload: WebhookWrite) -> WebhookIssued:
        """Endereço novo, segredo novo: o destino antigo não assina pelo novo."""

        connection = self.db.scalar(
            select(ApiConnectionModel)
            .where(
                ApiConnectionModel.id == connection_id,
                ApiConnectionModel.institution_id == self.user.institution_id,
            )
            .with_for_update()
        )
        if connection is None:
            raise ConnectionProblem("not_found", "Conexão não encontrada.")
        if status_of(connection, datetime.now(UTC)) not in {
            ConnectionStatus.ACTIVE,
            ConnectionStatus.WAITING,
        }:
            raise ConnectionProblem("not_active", "Esta conexão já terminou.")
        if any(SCOPE_FOR[event] not in connection.scopes for event in payload.events):
            raise ConnectionProblem(
                "event_above_connection", "A conexão não pode ler o que este aviso anuncia."
            )
        _check_address(payload.url)
        webhook = self._of(connection_id, lock=True)
        same = webhook is not None and webhook.url == payload.url
        secret = None if same and _readable(webhook.secret_encrypted) else new_secret()
        if webhook is None:
            webhook = WebhookModel(
                institution_id=self.user.institution_id, connection_id=connection_id
            )
            self.db.add(webhook)
        elif webhook.url != payload.url:
            self._drop_pending(webhook, "address_changed")
        webhook.url = payload.url
        webhook.events = sorted(set(payload.events))
        if secret:
            webhook.secret_encrypted = seal(secret)
        webhook.paused_at = None
        self.db.flush()
        self._audit("webhook.saved", webhook)
        return WebhookIssued(webhook=self._read(webhook), secret=secret)

    def remove(self, connection_id: int) -> None:
        webhook = self._required(connection_id, lock=True)
        self._audit("webhook.removed", webhook)
        for delivery in self.db.scalars(
            select(WebhookDeliveryModel).where(WebhookDeliveryModel.webhook_id == webhook.id)
        ):
            self.db.delete(delivery)
        self.db.flush()
        self.db.delete(webhook)
        self.db.flush()

    def resume(self, connection_id: int) -> WebhookRead:
        """O que tinha falhado volta para a fila: o outro lado ainda não soube da mudança."""

        webhook = self._required(connection_id, lock=True)
        webhook.paused_at = None
        now = datetime.now(UTC)
        self.db.execute(
            update(WebhookDeliveryModel)
            .where(
                WebhookDeliveryModel.webhook_id == webhook.id,
                or_(
                    WebhookDeliveryModel.status == DeliveryStatus.PENDING.value,
                    and_(
                        WebhookDeliveryModel.status == DeliveryStatus.FAILED.value,
                        WebhookDeliveryModel.created_at > now - KEEP_FOR,
                    ),
                ),
            )
            .values(
                status=DeliveryStatus.PENDING.value,
                attempts=0,
                next_attempt_at=now,
                finished_at=None,
            )
        )
        self._audit("webhook.resumed", webhook)
        self.db.flush()
        return self._read(webhook)

    def test(self, connection_id: int) -> WebhookDeliveryRead:
        webhook = self._required(connection_id)
        delivery = WebhookDeliveryModel(
            **_row(
                webhook.institution_id,
                webhook.id,
                WebhookEvent.TEST,
                f"connection/{connection_id}",
            )
        )
        self.db.add(delivery)
        self.db.flush()
        return _delivery(delivery)

    def deliveries(self, connection_id: int) -> list[WebhookDeliveryRead]:
        webhook = self._required(connection_id)
        return [
            _delivery(item)
            for item in self.db.scalars(
                select(WebhookDeliveryModel)
                .where(WebhookDeliveryModel.webhook_id == webhook.id)
                .order_by(WebhookDeliveryModel.id.desc())
                .limit(20)
            )
        ]

    def _of(self, connection_id: int, *, lock: bool = False) -> WebhookModel | None:
        statement = select(WebhookModel).where(
            WebhookModel.connection_id == connection_id,
            WebhookModel.institution_id == self.user.institution_id,
        )
        if lock:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        return self.db.scalar(statement)

    def _required(self, connection_id: int, *, lock: bool = False) -> WebhookModel:
        webhook = self._of(connection_id, lock=lock)
        if webhook is None:
            raise ConnectionProblem("not_found", "Esta conexão não tem avisos.")
        return webhook

    def _drop_pending(self, webhook: WebhookModel, problem: str) -> None:
        self.db.execute(
            update(WebhookDeliveryModel)
            .where(
                WebhookDeliveryModel.webhook_id == webhook.id,
                WebhookDeliveryModel.status == DeliveryStatus.PENDING.value,
            )
            .values(
                status=DeliveryStatus.DROPPED.value,
                problem=problem,
                finished_at=datetime.now(UTC),
            )
        )

    def _read(self, webhook: WebhookModel) -> WebhookRead:
        return WebhookRead(
            connection_id=webhook.connection_id,
            url=webhook.url,
            events=[WebhookEvent(event) for event in webhook.events],
            created_at=webhook.created_at,
            paused_at=webhook.paused_at,
        )

    def _audit(self, action: str, webhook: WebhookModel) -> None:
        AuditService(self.db).record_action(
            user=self.user,
            action=action,
            resource_type="api_connection",
            resource_id=str(webhook.connection_id),
            details={"host": urlsplit(webhook.url).hostname, "events": webhook.events},
        )


def _readable(sealed: str) -> bool:
    """Falso quando a chave da instalação mudou: aí só um segredo novo volta a funcionar."""

    try:
        return bool(unseal(sealed, None))
    except ValueError:
        return False


def _is_local(host: str) -> bool:
    return host in LOOPBACK and is_local_environment(settings.environment)


def _check_address(url: str) -> None:
    """A lista é de quem opera a instalação. A conferência de rede acontece em cada envio."""

    try:
        parts = urlsplit(url)
        host, port = (parts.hostname or "").lower(), parts.port
    except ValueError:
        host, port, parts = "", None, urlsplit("")
    plain = (
        re.fullmatch(r"[!-~]+", url) is not None
        and not (parts.username or parts.password or parts.query or parts.fragment)
    )
    scheme = parts.scheme == "https" or (parts.scheme == "http" and _is_local(host))
    if not (plain and scheme and (port in {None, 443} or _is_local(host))):
        raise ConnectionProblem(
            "address_invalid",
            "Use um endereço https, sem senha, parâmetros, espaços, acentos ou porta própria.",
        )
    if host not in settings.webhook_hosts:
        raise ConnectionProblem(
            "address_not_allowed", "Este endereço não foi liberado por quem opera a instalação."
        )


def _delivery(item: WebhookDeliveryModel) -> WebhookDeliveryRead:
    waiting = item.status == DeliveryStatus.PENDING
    return WebhookDeliveryRead(
        message_id=item.message_id,
        event=WebhookEvent(item.event),
        status=DeliveryStatus(item.status),
        attempts=item.attempts,
        response_code=item.response_code,
        problem=item.problem,
        created_at=item.created_at,
        finished_at=item.finished_at,
        next_attempt_at=item.next_attempt_at if waiting else None,
    )


# Entrega ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Notice:
    """O que sai da máquina, já fora do banco: nenhuma transação espera a resposta de ninguém."""

    delivery_id: int
    webhook_id: int
    attempt: int
    url: str
    secret_encrypted: str
    message_id: str
    body: bytes


class WebhookSender:
    """Uma rodada de uma organização. Quem chama confirma a transação depois de cada passo."""

    def __init__(self, db: Session, institution_id: str) -> None:
        self.db = db
        self.institution_id = institution_id
        # Quem não respondeu agora não faz os outros esperarem de novo nesta rodada.
        self.silent: set[int] = set()

    def forget_old(self) -> None:
        self.db.execute(
            delete(WebhookDeliveryModel).where(
                WebhookDeliveryModel.institution_id == self.institution_id,
                WebhookDeliveryModel.created_at < datetime.now(UTC) - HISTORY_FOR,
            )
        )

    def claim(self) -> Notice | DeliveryStatus | None:
        """Separa o próximo e já conta a tentativa: se o processo cair, ele não recomeça do zero.

        `None` quando não há mais nada para agora.
        """

        now = datetime.now(UTC)
        delivery = self.db.scalar(
            select(WebhookDeliveryModel)
            .join(WebhookModel, WebhookModel.id == WebhookDeliveryModel.webhook_id)
            .options(selectinload(WebhookDeliveryModel.webhook))
            .where(
                WebhookDeliveryModel.institution_id == self.institution_id,
                WebhookDeliveryModel.status == DeliveryStatus.PENDING.value,
                WebhookDeliveryModel.next_attempt_at <= now,
                WebhookDeliveryModel.webhook_id.not_in(self.silent),
                WebhookModel.paused_at.is_(None),
            )
            .order_by(WebhookDeliveryModel.next_attempt_at, WebhookDeliveryModel.id)
            .limit(1)
            .with_for_update(skip_locked=True, of=WebhookDeliveryModel)
            .execution_options(populate_existing=True)
        )
        if delivery is None:
            return None
        problem = self._reason_to_drop(delivery, now)
        if problem is not None:
            delivery.status, delivery.problem = DeliveryStatus.DROPPED.value, problem
            delivery.finished_at = now
            self.db.flush()
            return DeliveryStatus.DROPPED
        delivery.attempts += 1
        delivery.next_attempt_at = retry_after(delivery.attempts, now) or now + BACKOFF[-1]
        self.db.flush()
        webhook = delivery.webhook
        return Notice(
            delivery_id=delivery.id,
            webhook_id=webhook.id,
            attempt=delivery.attempts,
            url=webhook.url,
            secret_encrypted=webhook.secret_encrypted,
            message_id=delivery.message_id,
            body=json.dumps(
                {
                    "type": delivery.event,
                    "timestamp": as_utc(delivery.created_at).isoformat(),
                    "data": {"reference": delivery.subject},
                },
                separators=(",", ":"),
            ).encode(),
        )

    def _reason_to_drop(self, delivery: WebhookDeliveryModel, now: datetime) -> str | None:
        connection = delivery.webhook.connection
        user = connection.user
        state = status_of(connection, now)
        if state is ConnectionStatus.WAITING:
            return "not_approved"
        if state is not ConnectionStatus.ACTIVE or not user.is_active:
            return "connection_ended"
        if as_utc(delivery.created_at) + KEEP_FOR <= now:
            return "too_old"
        event = WebhookEvent(delivery.event)
        if event is WebhookEvent.TEST:
            return None
        if event not in delivery.webhook.events:
            return "not_chosen"
        scope = SCOPE_FOR[event]
        if (
            scope not in connection.scopes
            or NEEDS[scope] not in (user.capabilities or [])
            or Module.RECORDS not in modules_of(user.institution)
        ):
            return "no_access"
        if event is WebhookEvent.PATIENT_CHANGED:
            if self._newer(delivery):
                return "repeated"
            reachable = select(PatientModel.id).where(
                PatientModel.id == int(delivery.subject.removeprefix("Patient/")),
                ObjectAuthorizationService(self.db).patient_scope(user, emergency=False),
            )
            if self.db.scalar(reachable) is None:
                return "no_access"
        return None

    def _newer(self, delivery: WebhookDeliveryModel) -> bool:
        """O aviso só pede para reler, então o mais novo substitui os anteriores."""

        return (
            self.db.scalar(
                select(WebhookDeliveryModel.id)
                .where(
                    WebhookDeliveryModel.webhook_id == delivery.webhook_id,
                    WebhookDeliveryModel.subject == delivery.subject,
                    WebhookDeliveryModel.event == delivery.event,
                    WebhookDeliveryModel.status == DeliveryStatus.PENDING.value,
                    WebhookDeliveryModel.id > delivery.id,
                )
                .limit(1)
            )
            is not None
        )

    def settle(self, notice: Notice, code: int | None, problem: str | None) -> DeliveryStatus:
        """Guarda o resultado. Enquanto o aviso saía, alguém pode ter mudado ou retirado tudo."""

        if problem in {"timeout", "unreachable"}:
            self.silent.add(notice.webhook_id)
        # Sempre o cadastro antes do aviso, como em `WebhookService`, para um não travar o outro.
        webhook = self.db.scalar(
            select(WebhookModel)
            .where(WebhookModel.id == notice.webhook_id)
            .with_for_update(key_share=True)
        )
        delivery = self.db.scalar(
            select(WebhookDeliveryModel)
            .where(
                WebhookDeliveryModel.id == notice.delivery_id,
                WebhookDeliveryModel.status == DeliveryStatus.PENDING.value,
                WebhookDeliveryModel.attempts == notice.attempt,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if webhook is None or delivery is None:
            return DeliveryStatus.DROPPED
        now = datetime.now(UTC)
        delivery.response_code, delivery.problem = code, problem
        if problem is None:
            delivery.status = DeliveryStatus.SENT.value
        elif code == httpx.codes.GONE or retry_after(notice.attempt, now) is None:
            delivery.status = DeliveryStatus.FAILED.value
            webhook.paused_at = now
            AuditService(self.db).record_action(
                user=None,
                action="webhook.paused",
                resource_type="api_connection",
                resource_id=str(webhook.connection_id),
                details={"problem": problem, "response_code": code},
            )
        if delivery.status != DeliveryStatus.PENDING:
            delivery.finished_at = now
        self.db.flush()
        return DeliveryStatus(delivery.status)


def post(notice: Notice) -> tuple[int | None, str | None]:
    """Envia e diz o código e o problema. Não toca no banco."""

    parts = urlsplit(notice.url)
    host = (parts.hostname or "").lower()
    if host not in settings.webhook_hosts:
        return None, "address_not_allowed"
    try:
        secret = unseal(notice.secret_encrypted, None)
    except ValueError:
        return None, "secret_unreadable"
    moment, local = int(time.time()), _is_local(host)
    try:
        response = SafeOutboundHTTPClient(
            environment=settings.environment,
            allowed_hosts=[host],
            allow_local_development=local,
            allowed_ports={parts.port} if local and parts.port else None,
        ).request(
            "POST",
            notice.url,
            headers={
                "User-Agent": f"Prescripta/{APP_VERSION}",
                "webhook-id": notice.message_id,
                "webhook-timestamp": str(moment),
                "webhook-signature": sign(secret, notice.message_id, moment, notice.body),
            },
            content=notice.body,
            timeout_seconds=TIMEOUT_SECONDS,
            status_only=True,
        )
    except httpx.TimeoutException:
        return None, "timeout"
    except OutboundRedirectBlocked:
        return None, "redirected"
    except OutboundNameNotResolvedError:
        return None, "unreachable"
    except UnsafeOutboundURLError:
        return None, "address_not_allowed"
    except (httpx.HTTPError, SafeOutboundHTTPError):
        return None, "unreachable"
    return response.status_code, None if response.is_success else "refused"
