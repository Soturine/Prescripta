from __future__ import annotations

import base64
import hashlib
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, is_local_environment, settings
from app.database.models import (
    AIConfigurationAuditLogModel,
    AIProviderCredentialModel,
    AIProviderModelCacheModel,
    AIProviderRuntimeStateModel,
    AIProviderSettingsModel,
    AuditEventModel,
    InstitutionModel,
    UserModel,
)
from app.database.tenancy import declared
from app.domain.organization import Module, effective_modules
from app.schemas.ai_settings_schema import (
    AIConnectionTestRequest,
    AIConnectionTestResponse,
    AICredentialSaveRequest,
    AICredentialStatus,
    AIHealthEventRead,
    AIHealthRead,
    AIModelListResponse,
    AIModelSelectRequest,
    AIProviderInfo,
    AIProviderModelRead,
    AISettingsRead,
)
from app.services.outbound_http import SafeOutboundHTTPClient
from app.services.safe_url import UnsafeOutboundURLError, validate_outbound_base_url

MODEL_CACHE_TTL = timedelta(hours=24)
AI_RETRY_ATTEMPTS = 3
AI_CIRCUIT_BREAKER_FAILURE_THRESHOLD = 3
AI_CIRCUIT_BREAKER_COOLDOWN = timedelta(minutes=5)
OPENAI_API_BASE = "https://api.openai.com/v1"
OPENAI_API_HOST = "api.openai.com"
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_API_HOST = "generativelanguage.googleapis.com"

PROVIDER_CATALOG = {
    "fallback": AIProviderInfo(
        provider="fallback",
        label="Fallback local",
        requires_api_key=False,
        supports_model_refresh=False,
        docs_url=None,
    ),
    "openai": AIProviderInfo(
        provider="openai",
        label="OpenAI",
        requires_api_key=True,
        api_key_url="https://platform.openai.com/api-keys",
        docs_url="https://platform.openai.com/docs/models",
    ),
    "gemini": AIProviderInfo(
        provider="gemini",
        label="Gemini",
        requires_api_key=True,
        api_key_url="https://aistudio.google.com/app/apikey",
        docs_url="https://ai.google.dev/gemini-api/docs/models",
    ),
    "ollama": AIProviderInfo(
        provider="ollama",
        label="Ollama",
        requires_api_key=False,
        requires_base_url=True,
        api_key_url=None,
        docs_url="https://ollama.com",
    ),
    "openai_compatible": AIProviderInfo(
        provider="openai_compatible",
        label="OpenAI-compatible",
        requires_api_key=True,
        requires_base_url=True,
        api_key_url=None,
        docs_url="https://platform.openai.com/docs/models",
    ),
}

_MEMORY_CREDENTIALS: dict[str, dict[str, str | None]] = {}


# Classificações que podem sair para um provider externo. Lista de permissão: qualquer valor ausente
# ou desconhecido é tratado como sensível e só pode usar provider local.
EXTERNAL_DATA_CLASSIFICATIONS = frozenset({"public", "synthetic", "internal_demo"})
LOCAL_AI_PROVIDERS = frozenset({"ollama"})


class AIConfigurationError(ValueError):
    pass


class AIProviderError(AIConfigurationError):
    """O provider falhou ou respondeu fora do contrato; quem chamou usa o texto local."""


class AIDataPolicyError(AIConfigurationError):
    """Classificação de dados não autoriza o provider configurado."""


@dataclass(frozen=True)
class ActiveAIConfig:
    provider: str
    model: str | None
    api_key: str | None
    base_url: str | None
    enable_external_calls: bool
    timeout_seconds: int
    temperature: float
    max_output_tokens: int
    use_json_mode: bool


class AISecretService:
    def __init__(self, app_settings: Settings = settings) -> None:
        self.settings = app_settings

    @property
    def can_persist(self) -> bool:
        return bool(self.settings.config_encryption_key.strip())

    @property
    def requires_persistence_key(self) -> bool:
        return not is_local_environment(self.settings.environment)

    def encrypt(self, value: str) -> str:
        return self._fernet().encrypt(value.encode("utf-8")).decode("ascii")

    def decrypt(self, encrypted_value: str) -> str:
        try:
            return self._fernet().decrypt(encrypted_value.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise AIConfigurationError("Credencial de IA não pôde ser descriptografada.") from exc

    def mask(self, value: str | None) -> str | None:
        if not value:
            return None
        if len(value) <= 8:
            return "..." + value[-2:]
        return f"{value[:4]}...{value[-4:]}"

    def _fernet(self) -> Fernet:
        if not self.can_persist:
            raise AIConfigurationError(
                "PRESCRIPTA_CONFIG_ENCRYPTION_KEY ausente; use armazenamento em memória."
            )
        digest = hashlib.sha256(self.settings.config_encryption_key.encode("utf-8")).digest()
        key = base64.urlsafe_b64encode(digest)
        return Fernet(key)


class AISettingsService:
    def __init__(self, db: Session, app_settings: Settings = settings) -> None:
        self.db = db
        self.settings = app_settings
        self.secrets = AISecretService(app_settings)

    def providers(self) -> list[AIProviderInfo]:
        return list(PROVIDER_CATALOG.values())

    def current(self) -> AISettingsRead:
        config = self.runtime_config()
        credential = self.credential_status(config.provider)
        row = self._settings_row()
        external_status = "fallback"
        if config.provider != "fallback" and config.enable_external_calls:
            external_status = "enabled" if self._provider_ready(config) else "needs_configuration"
        return AISettingsRead(
            provider=config.provider,
            selected_model=config.model,
            enable_external_calls=config.enable_external_calls,
            timeout_seconds=config.timeout_seconds,
            temperature=config.temperature,
            max_output_tokens=config.max_output_tokens,
            use_json_mode=config.use_json_mode,
            credential=credential,
            external_status=external_status,
            updated_at=row.updated_at if row else None,
        )

    def health(self) -> AIHealthRead:
        current = self.current()
        config = self.runtime_config()
        cached_models = self._cached_models(config.provider)
        credential = current.credential
        state = self._circuit_state(config.provider)
        recent_events = list(
            self.db.scalars(
                select(AIConfigurationAuditLogModel)
                .order_by(AIConfigurationAuditLogModel.created_at.desc())
                .limit(8)
            )
        )
        credential_status = "not_required"
        if PROVIDER_CATALOG[config.provider].requires_api_key:
            credential_status = (
                "configured" if credential and credential.has_credential else "missing"
            )

        if not cached_models:
            cache_status = "empty"
        elif self._cache_is_fresh(cached_models):
            cache_status = "fresh"
        else:
            cache_status = "stale"

        return AIHealthRead(
            provider=current.provider,
            selected_model=current.selected_model,
            external_calls_enabled=current.enable_external_calls,
            external_status=current.external_status,
            credential_status=credential_status,
            cache_status=cache_status,
            json_mode_enabled=current.use_json_mode,
            fallback_available=current.fallback_available,
            circuit_breaker_state="open" if state.get("degraded_until") else "closed",
            failure_count=int(state.get("failure_count") or 0),
            degraded_until=state.get("degraded_until"),
            last_verified_at=credential.last_verified_at if credential else None,
            last_error=credential.last_error if credential else None,
            recent_events=[
                AIHealthEventRead(
                    action=event.action,
                    provider=event.provider,
                    model=event.model,
                    result=event.result,
                    error_summary=event.error_summary,
                    created_at=event.created_at,
                )
                for event in recent_events
            ],
        )

    def credential_status(self, provider: str) -> AICredentialStatus:
        provider = self._normalize_provider(provider)
        memory = _MEMORY_CREDENTIALS.get(provider)
        row = self._credential(provider)
        masked = row.masked_api_key if row else None
        base_url = row.base_url if row else None
        persistent = bool(row and row.is_persistent)
        if memory:
            masked = str(memory.get("masked_api_key") or masked or "")
            base_url = str(memory.get("base_url") or base_url or "") or None
            persistent = False
        has_credential = bool(masked or self._env_api_key(provider))
        if not masked and self._env_api_key(provider):
            masked = self.secrets.mask(self._env_api_key(provider))
        if not base_url:
            base_url = self._env_base_url(provider)
        return AICredentialStatus(
            provider=provider,
            has_credential=has_credential,
            masked_api_key=masked,
            base_url=base_url,
            is_active=bool(row.is_active) if row else True,
            is_persistent=persistent,
            last_verified_at=row.last_verified_at if row else None,
            last_error=row.last_error if row else None,
        )

    def save_credential(
        self,
        payload: AICredentialSaveRequest,
        user: UserModel,
    ) -> AICredentialStatus:
        provider = self._normalize_provider(payload.provider)
        api_key = (payload.api_key or "").strip() or None
        base_url = (payload.base_url or "").strip() or None
        if provider in {"openai", "gemini"} and base_url:
            raise AIConfigurationError(
                "Providers oficiais usam endpoint fixo e não aceitam Base URL customizada."
            )
        if base_url:
            base_url = self._validated_base_url(provider, base_url)
        if provider in {"openai", "gemini", "openai_compatible"} and not api_key:
            raise AIConfigurationError("Informe uma API Key para este provider.")

        if not payload.persist:
            if self.secrets.requires_persistence_key:
                raise AIConfigurationError(
                    "Credenciais em memória não são permitidas em produção."
                )
            _MEMORY_CREDENTIALS[provider] = {
                "api_key": api_key,
                "masked_api_key": self.secrets.mask(api_key),
                "base_url": base_url,
            }
            self._audit(user, "credential_saved", provider, None, "not_persistent", None)
            self.db.flush()
            return self.credential_status(provider)

        if not self.secrets.can_persist:
            if self.secrets.requires_persistence_key:
                raise AIConfigurationError(
                    "PRESCRIPTA_CONFIG_ENCRYPTION_KEY é obrigatória em produção."
                )
            _MEMORY_CREDENTIALS[provider] = {
                "api_key": api_key,
                "masked_api_key": self.secrets.mask(api_key),
                "base_url": base_url,
            }
            self._audit(user, "credential_saved", provider, None, "not_persistent", None)
            self.db.flush()
            return self.credential_status(provider)

        row = self._credential(provider)
        if row is None:
            row = AIProviderCredentialModel(
                provider=provider,
                created_by=user.id,
                updated_by=user.id,
            )
            self.db.add(row)
        if api_key:
            row.encrypted_api_key = self.secrets.encrypt(api_key)
            row.masked_api_key = self.secrets.mask(api_key)
        row.base_url = base_url
        row.updated_by = user.id
        row.is_active = True
        row.is_persistent = bool(api_key and payload.persist)
        row.last_error = None
        _MEMORY_CREDENTIALS.pop(provider, None)
        self._audit(user, "credential_saved", provider, None, "success", None)
        self.db.flush()
        return self.credential_status(provider)

    def delete_credential(self, provider: str, user: UserModel) -> AICredentialStatus:
        provider = self._normalize_provider(provider)
        row = self._credential(provider)
        if row:
            row.encrypted_api_key = None
            row.masked_api_key = None
            row.is_active = False
            row.updated_by = user.id
        _MEMORY_CREDENTIALS.pop(provider, None)
        self._audit(user, "credential_deleted", provider, None, "success", None)
        self.db.flush()
        return self.credential_status(provider)

    def select_model(
        self,
        payload: AIModelSelectRequest,
        user: UserModel,
    ) -> AISettingsRead:
        provider = self._normalize_provider(payload.provider)
        model = (payload.custom_model or payload.selected_model or "").strip() or None
        if provider != "fallback" and payload.custom_model:
            cached = self._model_cache(provider, payload.custom_model)
            if cached is None or not cached.is_verified:
                raise AIConfigurationError(
                    "Modelo customizado precisa ser testado antes de ativar."
                )
        row = self._ensure_settings_row()
        row.provider = provider
        row.selected_model = model
        row.enable_external_calls = payload.enable_external_calls and provider != "fallback"
        row.timeout_seconds = payload.timeout_seconds
        row.temperature = payload.temperature
        row.max_output_tokens = payload.max_output_tokens
        row.use_json_mode = payload.use_json_mode
        row.updated_by = user.id
        if payload.base_url:
            if provider in {"openai", "gemini"}:
                raise AIConfigurationError(
                    "Providers oficiais usam endpoint fixo e não aceitam Base URL customizada."
                )
            self._upsert_base_url(
                provider,
                self._validated_base_url(provider, payload.base_url),
                user,
            )
        self._audit(
            user,
            "model_selected",
            provider,
            model,
            "success",
            None,
            external_calls_enabled=row.enable_external_calls,
        )
        self.db.flush()
        return self.current()

    def list_models(
        self,
        provider: str,
        *,
        refresh: bool,
        user: UserModel | None,
        allow_network: bool = True,
    ) -> AIModelListResponse:
        provider = self._normalize_provider(provider)
        cached = self._cached_models(provider)
        if provider == "fallback":
            models = [
                self._upsert_model(
                    provider="fallback",
                    model_id="fallback_deterministic",
                    display_name="Fallback determinístico",
                    capabilities=["local", "deterministic"],
                    supports_json=True,
                    supports_structured_output=True,
                    source="manual",
                )
            ]
            self.db.flush()
            return self._model_response(provider, "manual", models)
        if cached and not refresh and self._cache_is_fresh(cached):
            return self._model_response(provider, "cache", cached)
        if not allow_network:
            return self._model_response(provider, "cache" if cached else "manual", cached)
        try:
            config = self.runtime_config(provider_override=provider, enable_external_calls=True)
            models = self._refresh_provider_models(config)
            if user:
                self._audit(user, "model_list_refreshed", provider, None, "success", None)
            self.db.flush()
            return self._model_response(provider, "updated", models)
        except Exception as exc:  # pragma: no cover - provider/network defensive path
            error = self._safe_error(exc)
            if user:
                self._audit(user, "model_list_refreshed", provider, None, "error", error)
            self.db.flush()
            if cached:
                return self._model_response(provider, "error_cache", cached, error=error)
            return AIModelListResponse(provider=provider, status="manual", models=[], error=error)

    def test_connection(
        self,
        payload: AIConnectionTestRequest,
        user: UserModel,
    ) -> AIConnectionTestResponse:
        provider = self._normalize_provider(payload.provider)
        model = (payload.model or "").strip() or None
        if provider == "fallback":
            checked_at = datetime.now(UTC)
            self._mark_verified(provider, model or "fallback_deterministic", checked_at)
            self._audit(user, "connection_tested", provider, model, "success", None)
            self.db.flush()
            return AIConnectionTestResponse(
                provider=provider,
                model=model,
                success=True,
                used_fallback=True,
                status="fallback",
                message="Fallback local disponível.",
                last_verified_at=checked_at,
            )
        config = self.runtime_config(
            provider_override=provider,
            model_override=model,
            base_url_override=payload.base_url,
            enable_external_calls=payload.enable_external_calls,
            use_json_mode_override=payload.use_json_mode,
        )
        if not config.enable_external_calls:
            message = "Chamadas externas de IA estão desabilitadas."
            self._audit(user, "connection_tested", provider, model, "blocked", message)
            self.db.flush()
            return AIConnectionTestResponse(
                provider=provider,
                model=model,
                success=False,
                used_fallback=True,
                status="external_calls_disabled",
                message=message,
                error_summary=message,
            )
        try:
            result = self.complete_json(
                system_instructions=(
                    "Responda apenas JSON válido com a chave ok=true. Não use dados clínicos reais."
                ),
                payload={"test": "prescripta_ai_settings"},
                purpose="connection_test",
                data_classification="public",
                config=config,
            )
            if result.get("ok") is not True:
                raise AIConfigurationError("Provider respondeu, mas sem JSON esperado.")
            checked_at = datetime.now(UTC)
            self._mark_verified(provider, config.model or model or "custom", checked_at)
            self._mark_credential_verified(provider, checked_at, None)
            self._audit(user, "connection_tested", provider, config.model, "success", None)
            self.db.flush()
            return AIConnectionTestResponse(
                provider=provider,
                model=config.model,
                success=True,
                status="verified",
                message="Conexão testada com sucesso.",
                last_verified_at=checked_at,
            )
        except Exception as exc:  # pragma: no cover - provider/network defensive path
            error = self._safe_error(exc)
            self._mark_credential_verified(provider, None, error)
            self._audit(user, "connection_tested", provider, config.model, "error", error)
            self.db.flush()
            return AIConnectionTestResponse(
                provider=provider,
                model=config.model,
                success=False,
                used_fallback=True,
                status="error",
                message="IA externa indisponível; fallback local será usado.",
                error_summary=error,
            )

    def runtime_config(
        self,
        *,
        provider_override: str | None = None,
        model_override: str | None = None,
        base_url_override: str | None = None,
        enable_external_calls: bool | None = None,
        use_json_mode_override: bool | None = None,
    ) -> ActiveAIConfig:
        row = self._settings_row()
        provider = self._normalize_provider(
            provider_override or (row.provider if row else self.settings.ai_provider)
        )
        if provider in {"openai", "gemini"} and base_url_override:
            raise AIConfigurationError(
                "Providers oficiais usam endpoint fixo e não aceitam Base URL customizada."
            )
        model = model_override or (row.selected_model if row else self.settings.ai_model) or None
        credential = self._credential(provider)
        base_url = None
        if provider not in {"openai", "gemini"}:
            base_url = base_url_override or (credential.base_url if credential else None)
            base_url = base_url or self._env_base_url(provider)
        if base_url:
            base_url = self._validated_base_url(provider, base_url)
        if enable_external_calls is not None:
            external_calls = bool(enable_external_calls)
        elif row:
            external_calls = bool(row.enable_external_calls)
        else:
            external_calls = self.settings.ai_enable_external_calls
        if enable_external_calls is None and not self._organization_has_ai():
            external_calls = False
        return ActiveAIConfig(
            provider=provider,
            model=model,
            api_key=self._api_key(provider),
            base_url=base_url,
            enable_external_calls=external_calls and provider != "fallback",
            timeout_seconds=row.timeout_seconds if row else self.settings.ai_timeout_seconds,
            temperature=row.temperature if row else self.settings.ai_temperature,
            max_output_tokens=row.max_output_tokens if row else self.settings.ai_max_output_tokens,
            use_json_mode=(
                use_json_mode_override
                if use_json_mode_override is not None
                else row.use_json_mode
                if row
                else self.settings.ai_use_json_mode
            ),
        )

    def _organization_has_ai(self) -> bool:
        """Sem o módulo, nenhum texto da organização vai a um modelo: vale o fallback local."""

        institution_id = declared(self.db, "institution_id")
        institution = institution_id and self.db.get(InstitutionModel, institution_id)
        if not institution:
            return True
        return Module.AI in effective_modules(institution.plan, institution.module_overrides)

    def complete_json(
        self,
        *,
        system_instructions: str,
        payload: dict,
        purpose: str,
        data_classification: str,
        config: ActiveAIConfig | None = None,
    ) -> dict:
        """Único ponto de saída para providers de IA.

        `data_classification` é obrigatório: contexto de paciente (`sensitive`/`restricted`) só pode
        usar provider local, e a negação acontece antes de qualquer rede.
        """
        config = config or self.runtime_config()
        if not self.allows_data(config, data_classification):
            self._record_outbound_call(
                config, purpose, "blocked_by_data_policy", "AIDataPolicyError"
            )
            raise AIDataPolicyError(
                "Contexto de paciente não é enviado a provider externo; usando fallback local."
            )
        if not self._provider_ready(config):
            raise AIConfigurationError("Provider externo não configurado; usando fallback local.")
        if self._provider_degraded(config.provider):
            raise AIConfigurationError(
                "Provider externo temporariamente indisponível; usando fallback local."
            )
        try:
            content = self._external_completion_with_retry(
                config,
                system_instructions,
                payload,
                purpose,
            )
            parsed = self._parse_json(content)
            self._record_outbound_call(config, purpose, "success", None)
            self._record_provider_success(config.provider)
            return parsed
        except Exception as exc:
            safe_error = self._safe_error(exc)
            self._record_outbound_call(config, purpose, "error", safe_error)
            self._record_provider_failure(config.provider, safe_error)
            if isinstance(exc, AIConfigurationError):
                raise
            # Rede, HTTP, JSON e formato viram um erro só: consumidor nenhum precisa listar tipos.
            raise AIProviderError(f"Resposta inutilizável do provider: {safe_error}") from exc

    @staticmethod
    def allows_data(config: ActiveAIConfig, data_classification: str) -> bool:
        return (
            config.provider in LOCAL_AI_PROVIDERS
            or data_classification in EXTERNAL_DATA_CLASSIFICATIONS
        )

    def _provider_ready(self, config: ActiveAIConfig) -> bool:
        if config.provider == "fallback" or not config.enable_external_calls:
            return False
        if not config.model:
            return False
        if config.provider in {"openai", "gemini", "openai_compatible"} and not config.api_key:
            return False
        if config.provider in {"ollama", "openai_compatible"} and not config.base_url:
            return False
        return True

    def _refresh_provider_models(self, config: ActiveAIConfig) -> list[AIProviderModelCacheModel]:
        if config.provider in {"openai", "openai_compatible"}:
            return self._refresh_openai_compatible_models(config)
        if config.provider == "gemini":
            return self._refresh_gemini_models(config)
        if config.provider == "ollama":
            return self._refresh_ollama_models(config)
        return []

    def _refresh_openai_compatible_models(
        self, config: ActiveAIConfig
    ) -> list[AIProviderModelCacheModel]:
        if not config.api_key:
            raise AIConfigurationError("API Key ausente para listar modelos.")
        base = self._openai_base_url(config)
        response = self._request_outbound(
            config,
            "GET",
            f"{base}/models",
            headers={"Authorization": f"Bearer {config.api_key}"},
            timeout_seconds=config.timeout_seconds,
        )
        response.raise_for_status()
        models = []
        for item in response.json().get("data", []):
            model_id = str(item.get("id") or "").strip()
            if not model_id:
                continue
            models.append(
                self._upsert_model(
                    provider=config.provider,
                    model_id=model_id,
                    display_name=model_id,
                    capabilities=["text", "json"],
                    supports_json=True,
                    supports_structured_output=True,
                    source="provider",
                )
            )
        return models

    def _refresh_gemini_models(self, config: ActiveAIConfig) -> list[AIProviderModelCacheModel]:
        if not config.api_key:
            raise AIConfigurationError("API Key ausente para listar modelos.")
        response = self._request_outbound(
            config,
            "GET",
            f"{GEMINI_API_BASE}/models",
            headers={"x-goog-api-key": config.api_key},
            timeout_seconds=config.timeout_seconds,
        )
        response.raise_for_status()
        models = []
        for item in response.json().get("models", []):
            model_id = str(item.get("name") or "").replace("models/", "")
            if not model_id:
                continue
            methods = item.get("supportedGenerationMethods") or []
            models.append(
                self._upsert_model(
                    provider="gemini",
                    model_id=model_id,
                    display_name=str(item.get("displayName") or model_id),
                    capabilities=list(methods),
                    supports_json=True,
                    supports_structured_output=False,
                    source="provider",
                )
            )
        return models

    def _refresh_ollama_models(self, config: ActiveAIConfig) -> list[AIProviderModelCacheModel]:
        base_url = (config.base_url or self.settings.ollama_base_url).rstrip("/")
        response = self._request_outbound(
            config,
            "GET",
            f"{base_url}/api/tags",
            timeout_seconds=config.timeout_seconds,
        )
        response.raise_for_status()
        models = []
        for item in response.json().get("models", []):
            model_id = str(item.get("name") or "").strip()
            if not model_id:
                continue
            models.append(
                self._upsert_model(
                    provider="ollama",
                    model_id=model_id,
                    display_name=model_id,
                    capabilities=["local", "text"],
                    supports_json=True,
                    supports_structured_output=False,
                    source="provider",
                )
            )
        return models

    def _external_completion_with_retry(
        self,
        config: ActiveAIConfig,
        system_instructions: str,
        payload: dict,
        purpose: str,
    ) -> str:
        last_error: Exception | None = None
        for attempt in range(AI_RETRY_ATTEMPTS):
            try:
                return self._external_completion(config, system_instructions, payload, purpose)
            except Exception as exc:
                last_error = exc
                if attempt >= AI_RETRY_ATTEMPTS - 1 or not self._is_transient_provider_error(exc):
                    raise
                time.sleep(0.2 * (2**attempt))
        raise last_error or AIConfigurationError(f"Provider indisponível para {purpose}.")

    def _is_transient_provider_error(self, exc: Exception) -> bool:
        if isinstance(
            exc,
            (
                httpx.TimeoutException,
                httpx.ConnectError,
                httpx.NetworkError,
                httpx.RemoteProtocolError,
            ),
        ):
            return True
        if isinstance(exc, httpx.HTTPStatusError):
            status_code = exc.response.status_code
            return status_code == 429 or status_code >= 500
        return False

    def _circuit_state(self, provider: str) -> dict[str, Any]:
        row = self.db.get(AIProviderRuntimeStateModel, provider)
        if row is None:
            return {"failure_count": 0, "degraded_until": None}
        degraded_until = row.degraded_until
        if degraded_until is not None and degraded_until.tzinfo is None:
            degraded_until = degraded_until.replace(tzinfo=UTC)
        if degraded_until is not None and degraded_until <= datetime.now(UTC):
            row.failure_count = 0
            row.degraded_until = None
            row.last_error_hash = None
            self.db.flush()
            return {"failure_count": 0, "degraded_until": None}
        return {
            "failure_count": row.failure_count,
            "degraded_until": degraded_until,
            "last_error_hash": row.last_error_hash,
        }

    def _provider_degraded(self, provider: str) -> bool:
        degraded_until = self._circuit_state(provider).get("degraded_until")
        return isinstance(degraded_until, datetime) and degraded_until > datetime.now(UTC)

    def _record_provider_success(self, provider: str) -> None:
        row = self.db.get(AIProviderRuntimeStateModel, provider)
        if row is not None:
            row.failure_count = 0
            row.degraded_until = None
            row.last_error_hash = None
            self.db.flush()

    def _record_provider_failure(self, provider: str, error: str) -> None:
        if provider == "fallback":
            return
        row = self.db.scalar(
            select(AIProviderRuntimeStateModel)
            .where(AIProviderRuntimeStateModel.provider == provider)
            .with_for_update()
        )
        if row is None:
            row = AIProviderRuntimeStateModel(provider=provider)
            self.db.add(row)
        failure_count = int(row.failure_count or 0) + 1
        degraded_until = row.degraded_until
        if failure_count >= AI_CIRCUIT_BREAKER_FAILURE_THRESHOLD:
            degraded_until = datetime.now(UTC) + AI_CIRCUIT_BREAKER_COOLDOWN
        row.failure_count = failure_count
        row.degraded_until = degraded_until
        row.last_error_hash = hashlib.sha256(error.encode("utf-8")).hexdigest()
        self.db.flush()

    def _external_completion(
        self,
        config: ActiveAIConfig,
        system_instructions: str,
        payload: dict,
        purpose: str,
    ) -> str:
        if config.provider in {"openai", "openai_compatible"}:
            return self._openai_compatible_completion(config, system_instructions, payload)
        if config.provider == "gemini":
            return self._gemini_completion(config, system_instructions, payload)
        if config.provider == "ollama":
            return self._ollama_completion(config, system_instructions, payload)
        raise AIConfigurationError(f"Provider não suportado para {purpose}.")

    def _openai_compatible_completion(
        self,
        config: ActiveAIConfig,
        system_instructions: str,
        payload: dict,
    ) -> str:
        base = self._openai_base_url(config)
        body: dict[str, Any] = {
            "model": config.model,
            "messages": [
                {"role": "system", "content": system_instructions},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            "temperature": config.temperature,
            "max_tokens": config.max_output_tokens,
        }
        if config.use_json_mode:
            body["response_format"] = {"type": "json_object"}
        response = self._request_outbound(
            config,
            "POST",
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {config.api_key}"},
            json_body=body,
            timeout_seconds=config.timeout_seconds,
        )
        response.raise_for_status()
        choice = response.json()["choices"][0]
        self._assert_complete(choice.get("finish_reason"), choice["message"].get("refusal"))
        return str(choice["message"]["content"])

    def _gemini_completion(
        self,
        config: ActiveAIConfig,
        system_instructions: str,
        payload: dict,
    ) -> str:
        model = str(config.model or "").replace("models/", "")
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_instructions}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": json.dumps(payload, ensure_ascii=False)}],
                }
            ],
            "generationConfig": {
                "temperature": config.temperature,
                "maxOutputTokens": config.max_output_tokens,
            },
        }
        if config.use_json_mode:
            body["generationConfig"]["responseMimeType"] = "application/json"
        response = self._request_outbound(
            config,
            "POST",
            f"{GEMINI_API_BASE}/models/{model}:generateContent",
            headers={"x-goog-api-key": config.api_key},
            json_body=body,
            timeout_seconds=config.timeout_seconds,
        )
        response.raise_for_status()
        candidate = response.json()["candidates"][0]
        self._assert_complete(candidate.get("finishReason"))
        parts = candidate["content"]["parts"]
        return str(parts[0].get("text") or "")

    def _ollama_completion(
        self,
        config: ActiveAIConfig,
        system_instructions: str,
        payload: dict,
    ) -> str:
        base_url = (config.base_url or self.settings.ollama_base_url).rstrip("/")
        headers = {"Authorization": f"Bearer {config.api_key}"} if config.api_key else {}
        body: dict[str, Any] = {
            "model": config.model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_instructions},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            "options": {
                "temperature": config.temperature,
                "num_predict": config.max_output_tokens,
            },
        }
        if config.use_json_mode:
            body["format"] = "json"
        response = self._request_outbound(
            config,
            "POST",
            f"{base_url}/api/chat",
            headers=headers,
            json_body=body,
            timeout_seconds=config.timeout_seconds,
        )
        response.raise_for_status()
        answer = response.json()
        self._assert_complete(answer.get("done_reason"))
        return str(answer["message"]["content"])

    @staticmethod
    def _assert_complete(reason: str | None, refusal: str | None = None) -> None:
        """Texto cortado, filtrado ou recusado não é resposta, mesmo se for JSON válido."""

        if refusal or (reason is not None and reason.lower() != "stop"):
            raise AIProviderError("Provider recusou ou interrompeu a resposta.")

    def _parse_json(self, content: str) -> dict:
        raw = content.strip()
        if raw.startswith("```"):
            raw = raw.strip("`")
            raw = raw.removeprefix("json").strip()
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end >= start:
            raw = raw[start : end + 1]
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise AIConfigurationError("Provider retornou JSON fora do formato esperado.")
        return parsed

    def _openai_base_url(self, config: ActiveAIConfig) -> str:
        if config.provider == "openai":
            return OPENAI_API_BASE
        if not config.base_url:
            raise AIConfigurationError("Base URL é obrigatória para provider OpenAI-compatible.")
        base = config.base_url.rstrip("/")
        return base if base.endswith("/v1") else f"{base}/v1"

    def _validated_base_url(self, provider: str, base_url: str) -> str:
        if provider in {"openai", "gemini"}:
            raise AIConfigurationError(
                "Providers oficiais usam endpoint fixo e não aceitam Base URL customizada."
            )
        try:
            return validate_outbound_base_url(
                base_url,
                environment=self.settings.environment,
                allowed_hosts=self.settings.ai_allowed_hosts,
                allow_local_development=provider == "ollama",
                allowed_ports={11434} if provider == "ollama" else {443},
            )
        except UnsafeOutboundURLError as exc:
            raise AIConfigurationError(str(exc)) from exc

    def _settings_row(self) -> AIProviderSettingsModel | None:
        return self.db.scalar(select(AIProviderSettingsModel).order_by(AIProviderSettingsModel.id))

    def _ensure_settings_row(self) -> AIProviderSettingsModel:
        row = self._settings_row()
        if row is None:
            row = AIProviderSettingsModel(
                provider=self._normalize_provider(self.settings.ai_provider),
                selected_model=self.settings.ai_model or None,
                enable_external_calls=self.settings.ai_enable_external_calls,
                timeout_seconds=self.settings.ai_timeout_seconds,
                temperature=self.settings.ai_temperature,
                max_output_tokens=self.settings.ai_max_output_tokens,
                use_json_mode=self.settings.ai_use_json_mode,
            )
            self.db.add(row)
            self.db.flush()
        return row

    def _credential(self, provider: str) -> AIProviderCredentialModel | None:
        return self.db.scalar(
            select(AIProviderCredentialModel).where(AIProviderCredentialModel.provider == provider)
        )

    def _api_key(self, provider: str) -> str | None:
        memory = _MEMORY_CREDENTIALS.get(provider)
        if memory and memory.get("api_key"):
            return str(memory["api_key"])
        row = self._credential(provider)
        if row and row.encrypted_api_key and row.is_active:
            return self.secrets.decrypt(row.encrypted_api_key)
        return self._env_api_key(provider) or None

    def _env_api_key(self, provider: str) -> str:
        if provider == "openai":
            return self.settings.openai_api_key or self.settings.ai_api_key
        if provider == "gemini":
            return self.settings.gemini_api_key or self.settings.google_api_key
        if provider == "ollama":
            return self.settings.ollama_api_key
        if provider == "openai_compatible":
            return self.settings.ai_api_key or self.settings.openai_api_key
        return ""

    def _env_base_url(self, provider: str) -> str | None:
        if provider == "ollama":
            return self.settings.ai_base_url or self.settings.ollama_base_url
        if provider == "openai_compatible":
            return self.settings.ai_base_url or None
        return None

    def _request_outbound(
        self,
        config: ActiveAIConfig,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        timeout_seconds: int | float,
    ) -> httpx.Response:
        if config.provider == "openai":
            allowed_hosts = [OPENAI_API_HOST]
            credential_hosts = {OPENAI_API_HOST}
            allow_local = False
            allowed_ports = {443}
        elif config.provider == "gemini":
            allowed_hosts = [GEMINI_API_HOST]
            credential_hosts = {GEMINI_API_HOST}
            allow_local = False
            allowed_ports = {443}
        elif config.provider == "openai_compatible":
            allowed_hosts = self.settings.ai_allowed_hosts
            credential_hosts = set(allowed_hosts)
            allow_local = False
            allowed_ports = {443}
        elif config.provider == "ollama":
            allowed_hosts = []
            credential_hosts = {"localhost", "127.0.0.1", "::1"}
            allow_local = True
            allowed_ports = {11434}
        else:
            raise AIConfigurationError("Provider externo não possui política de saída.")
        return SafeOutboundHTTPClient(
            environment=self.settings.environment,
            allowed_hosts=allowed_hosts,
            allow_local_development=allow_local,
            allowed_ports=allowed_ports,
        ).request(
            method,
            url,
            headers=headers,
            json_body=json_body,
            params=params,
            timeout_seconds=timeout_seconds,
            credential_hosts=credential_hosts,
        )

    def _record_outbound_call(
        self,
        config: ActiveAIConfig,
        purpose: str,
        result: str,
        error_summary: str | None,
    ) -> None:
        destination = {
            "openai": OPENAI_API_HOST,
            "gemini": GEMINI_API_HOST,
        }.get(config.provider)
        if destination is None and config.base_url:
            destination = urlsplit(config.base_url).hostname
        self.db.add(
            AuditEventModel(
                user_id=None,
                user_name=None,
                user_email=None,
                user_role=None,
                action="ai_provider.outbound_call",
                resource_type="ai_provider",
                resource_id=config.provider,
                status=result,
                details={
                    "provider": config.provider,
                    "destination_host": destination,
                    "purpose": purpose,
                    "error_summary": error_summary,
                    "redirects_followed": False,
                    "credential_logged": False,
                },
            )
        )

    def _upsert_base_url(self, provider: str, base_url: str, user: UserModel) -> None:
        row = self._credential(provider)
        if row is None:
            row = AIProviderCredentialModel(
                provider=provider,
                created_by=user.id,
                updated_by=user.id,
                is_persistent=False,
            )
            self.db.add(row)
        row.base_url = base_url
        row.updated_by = user.id

    def _cached_models(self, provider: str) -> list[AIProviderModelCacheModel]:
        return list(
            self.db.scalars(
                select(AIProviderModelCacheModel)
                .where(AIProviderModelCacheModel.provider == provider)
                .order_by(AIProviderModelCacheModel.model_id)
            )
        )

    def _model_cache(self, provider: str, model_id: str) -> AIProviderModelCacheModel | None:
        return self.db.scalar(
            select(AIProviderModelCacheModel).where(
                AIProviderModelCacheModel.provider == provider,
                AIProviderModelCacheModel.model_id == model_id,
            )
        )

    def _cache_is_fresh(self, models: list[AIProviderModelCacheModel]) -> bool:
        latest = max(model.refreshed_at for model in models)
        if latest.tzinfo is None:
            latest = latest.replace(tzinfo=UTC)
        return datetime.now(UTC) - latest <= MODEL_CACHE_TTL

    def _upsert_model(
        self,
        *,
        provider: str,
        model_id: str,
        display_name: str,
        capabilities: list[str],
        supports_json: bool,
        supports_structured_output: bool,
        source: str,
        supports_tools: bool = False,
        context_window: int | None = None,
    ) -> AIProviderModelCacheModel:
        row = self._model_cache(provider, model_id)
        if row is None:
            row = AIProviderModelCacheModel(provider=provider, model_id=model_id)
            self.db.add(row)
        row.display_name = display_name
        row.capabilities = capabilities
        row.context_window = context_window
        row.supports_json = supports_json
        row.supports_structured_output = supports_structured_output
        row.supports_tools = supports_tools
        row.is_available = True
        row.source = source
        row.refreshed_at = datetime.now(UTC)
        return row

    def _mark_verified(self, provider: str, model_id: str, verified_at: datetime) -> None:
        row = self._model_cache(provider, model_id)
        if row is None:
            row = self._upsert_model(
                provider=provider,
                model_id=model_id,
                display_name=model_id,
                capabilities=["verified"],
                supports_json=True,
                supports_structured_output=True,
                source="verified",
            )
        row.is_verified = True
        row.refreshed_at = verified_at

    def _mark_credential_verified(
        self,
        provider: str,
        verified_at: datetime | None,
        error: str | None,
    ) -> None:
        row = self._credential(provider)
        if row:
            row.last_verified_at = verified_at
            row.last_error = error

    def _model_response(
        self,
        provider: str,
        status: str,
        models: list[AIProviderModelCacheModel],
        *,
        error: str | None = None,
    ) -> AIModelListResponse:
        latest = max((model.refreshed_at for model in models), default=None)
        return AIModelListResponse(
            provider=provider,
            status=status,
            models=[AIProviderModelRead.model_validate(model) for model in models],
            last_refreshed_at=latest,
            error=error,
        )

    def _audit(
        self,
        user: UserModel,
        action: str,
        provider: str,
        model: str | None,
        result: str,
        error_summary: str | None,
        *,
        external_calls_enabled: bool | None = None,
    ) -> None:
        row = self._settings_row()
        self.db.add(
            AIConfigurationAuditLogModel(
                user_id=user.id,
                action=action,
                provider=provider,
                model=model,
                external_calls_enabled=(
                    bool(external_calls_enabled)
                    if external_calls_enabled is not None
                    else bool(row.enable_external_calls)
                    if row
                    else False
                ),
                result=result,
                error_summary=error_summary,
            )
        )
        self.db.add(
            AuditEventModel(
                user_id=user.id,
                user_name=user.name,
                user_email=user.email,
                user_role=user.role,
                action=f"ai_configuration.{action}",
                resource_type="ai_settings",
                resource_id=provider,
                status=result,
                details={
                    "provider": provider,
                    "model": model,
                    "external_calls_enabled": (
                        bool(external_calls_enabled)
                        if external_calls_enabled is not None
                        else bool(row.enable_external_calls)
                        if row
                        else False
                    ),
                    "error_summary": error_summary,
                    "secret_logged": False,
                },
            )
        )

    def _safe_error(self, exc: Exception) -> str:
        text = str(exc) or type(exc).__name__
        for provider in PROVIDER_CATALOG:
            api_key = self._env_api_key(provider)
            if api_key:
                text = text.replace(api_key, "[secret]")
        for memory in _MEMORY_CREDENTIALS.values():
            secret = memory.get("api_key")
            if secret:
                text = text.replace(str(secret), "[secret]")
        return text[:300]

    def _normalize_provider(self, provider: str | None) -> str:
        normalized = (provider or "fallback").strip().lower()
        if normalized in {"gpt", "openai"}:
            normalized = "openai"
        if normalized in {"llama", "local"}:
            normalized = "ollama"
        if normalized not in PROVIDER_CATALOG:
            raise AIConfigurationError("Provider de IA não suportado.")
        return normalized
