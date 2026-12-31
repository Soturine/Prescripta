"""SMART App Launch 2 em modo de teste: buscar em outro prontuário, com autorização dele, os dados
de um paciente. Cliente público com PKCE. O código de acesso é usado na hora e não é guardado; o que
chega fica esperando revisão, como qualquer importação.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx

from app.core.config import settings
from app.core.security import seal, unseal
from app.integrations.adapters.fhir.fhir_bundle_importer import FhirBundleImporter
from app.services.outbound_http import SafeOutboundHTTPClient, SafeOutboundHTTPError
from app.services.safe_url import UnsafeOutboundURLError

STATE_SECONDS = 600
KINDS = {
    "AllergyIntolerance": "alergias",
    "Condition": "condições",
    "MedicationStatement": "medicamentos em uso",
}
SCOPES = " ".join(["launch/patient", *(f"patient/{kind}.rs" for kind in ("Patient", *KINDS))])
_LOOPBACK = {"localhost", "127.0.0.1", "::1"}
_ID = re.compile(r"[A-Za-z0-9\-.]{1,64}")


class SmartProblem(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Trip:
    """O que precisa voltar igual. Vai cifrado num cookie que o navegador não lê."""

    issuer: str
    token_url: str
    state: str
    verifier: str
    user_id: int
    patient_id: int | None
    authorized_by: str
    purpose: str


@dataclass(frozen=True)
class Found:
    bundle: dict[str, Any]
    records: list[dict[str, Any]]
    # O que não veio, para quem revisa não ler silêncio como "não tem".
    notices: list[str]


def redirect_uri() -> str:
    root = settings.public_url or settings.cors_origins[0]
    return f"{root.rstrip('/')}/connect/smart"


class SmartLaunch:
    def __init__(self, issuer: str) -> None:
        self.issuer = issuer.rstrip("/")
        client_id = settings.smart_issuers.get(self.issuer)
        if client_id is None:
            # O endereço vem da URL que alguém abriu: só vale se quem opera já o conhece.
            raise SmartProblem("issuer_unknown", "Este prontuário não está na lista de teste.")
        self.client_id = client_id
        self.host = urlsplit(self.issuer).hostname or ""
        local = self.host in _LOOPBACK
        port = urlsplit(self.issuer).port
        self.http = SafeOutboundHTTPClient(
            environment=settings.environment,
            allowed_hosts=[self.host],
            allow_local_development=local,
            allowed_ports={port} if port else None,
        )

    def start(
        self,
        *,
        user_id: int,
        patient_id: int | None,
        authorized_by: str,
        purpose: str,
        launch: str | None,
    ) -> tuple[str, str]:
        """O endereço para onde a pessoa vai e o cookie que prova, na volta, que foi ela."""

        found = self._json("GET", f"{self.issuer}/.well-known/smart-configuration")
        if "S256" not in (found.get("code_challenge_methods_supported") or []):
            raise SmartProblem("server_refused", "O outro prontuário não oferece PKCE com S256.")
        authorize = self._same_host(found.get("authorization_endpoint"))
        verifier = secrets.token_urlsafe(64)
        trip = Trip(
            issuer=self.issuer,
            token_url=self._same_host(found.get("token_endpoint")),
            state=secrets.token_urlsafe(32),
            verifier=verifier,
            user_id=user_id,
            patient_id=patient_id,
            authorized_by=authorized_by,
            purpose=purpose,
        )
        challenge = hashlib.sha256(verifier.encode()).digest()
        query = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": redirect_uri(),
            "scope": f"launch {SCOPES}" if launch else SCOPES,
            "state": trip.state,
            "aud": self.issuer,
            "code_challenge": base64.urlsafe_b64encode(challenge).rstrip(b"=").decode(),
            "code_challenge_method": "S256",
        }
        if launch:
            query["launch"] = launch
        return f"{authorize}?{urlencode(query)}", seal(json.dumps(asdict(trip)))

    def finish(self, trip: Trip, code: str) -> Found:
        granted = self._json(
            "POST",
            trip.token_url,
            form_body={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri(),
                "client_id": self.client_id,
                "code_verifier": trip.verifier,
            },
        )
        token, patient = granted.get("access_token"), granted.get("patient")
        if not token or str(granted.get("token_type")).lower() != "bearer":
            raise SmartProblem("server_refused", "O outro prontuário não liberou o acesso.")
        if not isinstance(patient, str) or not _ID.fullmatch(patient):
            raise SmartProblem("no_patient", "O outro prontuário não disse qual é o paciente.")
        resources = [self._read(f"Patient/{patient}", token)]
        if (resources[0].get("resourceType"), resources[0].get("id")) != ("Patient", patient):
            raise SmartProblem("server_refused", "O outro prontuário respondeu outro paciente.")
        notices: list[str] = []
        for kind in KINDS:
            items, said = self._list(kind, patient, token)
            resources += items
            notices += said
        bundle = {
            "resourceType": "Bundle",
            "type": "collection",
            "entry": [{"resource": item} for item in resources],
        }
        try:
            return Found(bundle, FhirBundleImporter().import_bundle(bundle), notices)
        except ValueError as exc:
            raise SmartProblem("server_refused", f"A resposta não pôde ser lida: {exc}") from exc

    def _list(self, kind: str, patient: str, token: str) -> tuple[list[dict[str, Any]], list[str]]:
        """Os registros de um tipo e o que faltou, para o silêncio não parecer um "não tem"."""

        label = KINDS[kind]
        page = self._read(kind, token, patient=patient)
        if page.get("resourceType") != "Bundle":
            raise SmartProblem("server_refused", f"O outro prontuário não enviou {label}.")
        if any(link.get("relation") == "next" for link in page.get("link") or []):
            # Metade de uma lista de alergias parece uma lista inteira.
            raise SmartProblem("too_many", "Há registros demais para trazer de uma vez.")
        items, notices = [], []
        for entry in page.get("entry") or []:
            resource = entry.get("resource") or {}
            if resource.get("resourceType") == kind:
                self._about(resource, patient)
                items.append(resource)
            elif resource.get("resourceType") == "OperationOutcome":
                notices += [
                    f"Aviso do outro prontuário sobre {label}: {text[:200]}"
                    for issue in resource.get("issue") or []
                    if (text := str(issue.get("diagnostics") or issue.get("code") or ""))
                ]
        if not items:
            notices.append(f"Não veio nada sobre {label}. Isso não quer dizer que não há.")
        return items, notices

    @staticmethod
    def _about(resource: dict[str, Any], patient: str) -> None:
        subject = resource.get("subject") or resource.get("patient") or {}
        if str(subject.get("reference")).rsplit("Patient/", 1)[-1] != patient:
            raise SmartProblem("server_refused", "A resposta mistura pacientes.")

    def _read(self, path: str, token: str, **params: str) -> dict[str, Any]:
        return self._json(
            "GET",
            f"{self.issuer}/{path}",
            params=params,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/fhir+json"},
            credential_hosts={self.host},
        )

    def _same_host(self, value: Any) -> str:
        """O endereço vem do outro servidor; o código e o acesso não vão para um terceiro."""

        parts = urlsplit(str(value or ""))
        ours = urlsplit(self.issuer)
        if (parts.scheme, parts.netloc) != (ours.scheme, ours.netloc) or parts.query:
            raise SmartProblem("server_refused", "O outro prontuário aponta para outro endereço.")
        return str(value)

    def _json(self, method: str, url: str, **options: Any) -> dict[str, Any]:
        try:
            answer = self.http.request(method, url, **options)
            answer.raise_for_status()
            body = answer.json()
        except (httpx.HTTPError, SafeOutboundHTTPError, UnsafeOutboundURLError, ValueError):
            # Sem o detalhe: a mensagem original pode repetir o código de acesso.
            raise SmartProblem("server_refused", "O outro prontuário não respondeu.") from None
        if not isinstance(body, dict):
            raise SmartProblem("server_refused", "O outro prontuário respondeu fora do formato.")
        return body


def returning(cookie: str | None, state: str, user_id: int) -> Trip:
    """A volta só vale para a mesma pessoa, no mesmo navegador e dentro do prazo."""

    refused = SmartProblem("trip_invalid", "A autorização venceu ou começou em outra aba.")
    try:
        trip = Trip(**json.loads(unseal(cookie or "", STATE_SECONDS)))
    except ValueError:
        raise refused from None
    if not secrets.compare_digest(trip.state.encode(), state.encode()) or trip.user_id != user_id:
        raise refused
    return trip
