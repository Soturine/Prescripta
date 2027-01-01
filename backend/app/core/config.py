import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path


def _split_origins(raw_value: str) -> list[str]:
    return [origin.strip() for origin in raw_value.split(",") if origin.strip()]


def _issuers(raw_value: str) -> dict[str, str]:
    """Servidor FHIR → identificador deste aplicativo nele. Só quem opera escreve esta lista."""

    parsed = json.loads(raw_value) if raw_value.strip() else {}
    if not isinstance(parsed, dict) or not all(isinstance(item, str) for item in parsed.values()):
        raise ValueError("PRESCRIPTA_SMART_ISSUERS precisa ser {\"servidor\": \"client_id\"}.")
    return {issuer.rstrip("/"): client_id for issuer, client_id in parsed.items()}


@dataclass(frozen=True)
class Settings:
    app_name: str = "Prescripta"
    api_prefix: str = "/api"
    environment: str = os.getenv("PRESCRIPTA_ENV", "development")
    database_url: str = os.getenv("PRESCRIPTA_DATABASE_URL", "sqlite:///./prescripta.db")
    secret_key: str = os.getenv(
        "PRESCRIPTA_SECRET_KEY",
        "prescripta-local-demo-secret-change-before-production",
    )
    access_token_expire_minutes: int = int(
        os.getenv("PRESCRIPTA_ACCESS_TOKEN_EXPIRE_MINUTES", "60")
    )
    jwt_algorithm: str = "HS256"
    config_encryption_key: str = os.getenv("PRESCRIPTA_CONFIG_ENCRYPTION_KEY", "")
    ai_provider: str = os.getenv("PRESCRIPTA_AI_PROVIDER", "fallback")
    ai_api_key: str = os.getenv("PRESCRIPTA_AI_API_KEY", "")
    ai_model: str = os.getenv("PRESCRIPTA_AI_MODEL", "")
    ai_base_url: str = os.getenv("PRESCRIPTA_AI_BASE_URL", "")
    ai_allowed_hosts: list[str] = field(
        default_factory=lambda: _split_origins(os.getenv("PRESCRIPTA_AI_ALLOWED_HOSTS", ""))
    )
    ai_timeout_seconds: int = int(os.getenv("PRESCRIPTA_AI_TIMEOUT_SECONDS", "30"))
    ai_enable_external_calls: bool = (
        os.getenv("PRESCRIPTA_AI_ENABLE_EXTERNAL_CALLS", "false").lower() == "true"
    )
    ai_temperature: float = float(os.getenv("PRESCRIPTA_AI_TEMPERATURE", "0.2"))
    ai_max_output_tokens: int = int(os.getenv("PRESCRIPTA_AI_MAX_OUTPUT_TOKENS", "900"))
    ai_use_json_mode: bool = os.getenv("PRESCRIPTA_AI_USE_JSON_MODE", "true").lower() == "true"
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY", "")
    google_api_key: str = os.getenv("GOOGLE_API_KEY", "")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    ollama_api_key: str = os.getenv("OLLAMA_API_KEY", "")
    cors_origins: list[str] = field(
        default_factory=lambda: _split_origins(
            os.getenv(
                "PRESCRIPTA_CORS_ORIGINS",
                (
                    "http://localhost:5173,http://127.0.0.1:5173,"
                    "http://localhost:5174,http://127.0.0.1:5174,"
                    "http://localhost:5175,http://127.0.0.1:5175"
                ),
            )
        )
    )
    # A configuração de IA (chave, provedor, modelo) é uma só para a instalação inteira. Só a
    # administração desta instituição a altera; vazio desliga a alteração pela API.
    platform_institution_id: str = os.getenv("PRESCRIPTA_PLATFORM_INSTITUTION_ID", "demo")
    # Solicitação de horário pelo paciente, por convite. Desligada até qualificação própria.
    public_booking_enabled: bool = (
        os.getenv("PRESCRIPTA_PUBLIC_BOOKING_ENABLED", "false").lower() == "true"
    )
    # Endereço que a pessoa abre, no aviso de senha nova. Vazio: a primeira origem do CORS.
    public_url: str = os.getenv("PRESCRIPTA_PUBLIC_URL", "")
    # Vazia, `/metrics` não existe.
    metrics_token: str = field(default=os.getenv("PRESCRIPTA_METRICS_TOKEN", ""), repr=False)
    # Servidor de e-mail: `smtp://usuario:senha@servidor:587` ou `smtps://...`. Vazio: nada sai.
    mail_url: str = field(default=os.getenv("PRESCRIPTA_MAIL_URL", ""), repr=False)
    mail_from: str = os.getenv("PRESCRIPTA_MAIL_FROM", "")
    # Conta externa para a equipe entrar (OpenID Connect). Sem emissor, a opção não existe.
    oidc_issuer: str = os.getenv("PRESCRIPTA_OIDC_ISSUER", "")
    oidc_client_id: str = os.getenv("PRESCRIPTA_OIDC_CLIENT_ID", "")
    oidc_client_secret: str = field(
        default=os.getenv("PRESCRIPTA_OIDC_CLIENT_SECRET", ""), repr=False
    )
    # O nome no botão, como "Conta da rede".
    oidc_name: str = os.getenv("PRESCRIPTA_OIDC_NAME", "")
    # Assina os avisos de entrega do canal. Vazio: nenhum aviso é aceito.
    message_webhook_secret: str = os.getenv("PRESCRIPTA_MESSAGE_WEBHOOK_SECRET", "")
    # Quem cobra a assinatura: `simulated`, `stripe` (modo de teste) ou `off`. Vazio: simulador
    # só em ambiente local.
    billing_provider: str = os.getenv("PRESCRIPTA_BILLING_PROVIDER", "")
    billing_stripe_key: str = field(
        default=os.getenv("PRESCRIPTA_BILLING_STRIPE_KEY", ""), repr=False
    )
    billing_stripe_webhook_secret: str = field(
        default=os.getenv("PRESCRIPTA_BILLING_STRIPE_WEBHOOK_SECRET", ""), repr=False
    )
    # Troque só para o `stripe-mock`.
    billing_stripe_url: str = os.getenv("PRESCRIPTA_BILLING_STRIPE_URL", "https://api.stripe.com")
    # Prontuários de teste que podem abrir o Prescripta (SMART App Launch). Vazio: desligado.
    smart_issuers: dict[str, str] = field(
        default_factory=lambda: _issuers(os.getenv("PRESCRIPTA_SMART_ISSUERS", ""))
    )
    # Endereços que podem receber avisos de mudança, separados por vírgula. Vazio: desligado.
    webhook_hosts: frozenset[str] = field(
        default_factory=lambda: frozenset(
            host.strip().lower()
            for host in os.getenv("PRESCRIPTA_WEBHOOK_HOSTS", "").split(",")
            if host.strip()
        )
    )
    # Dados de idioma da leitura de imagem; sem eles, a página digitalizada fica pendente.
    ocr_data_dir: str = os.getenv(
        "PRESCRIPTA_OCR_DATA_DIR", str(Path(__file__).resolve().parents[2] / "ocr-data")
    )
    auto_seed: bool = os.getenv("PRESCRIPTA_AUTO_SEED", "true").lower() == "true"
    # Idioma dos dados fictícios na primeira carga: pt-BR, en-US ou es-ES.
    demo_locale: str = os.getenv("PRESCRIPTA_DEMO_LOCALE", "pt-BR")


settings = Settings()


class UnsafeRuntimeConfiguration(RuntimeError):
    pass


LOCAL_ENVIRONMENTS = frozenset({"development", "dev", "local", "test", "testing"})
# HS256: segredo curto permite forjar JWT por força bruta offline (RFC 7518 §3.2 exige
# chave >= tamanho do hash, 256 bits).
MIN_SECRET_KEY_LENGTH = 32
# Valores publicados no repositório (default e .env.example) nunca são segredos.
PLACEHOLDER_SECRET_KEYS = frozenset(
    {
        "prescripta-local-demo-secret-change-before-production",
        "change-this-demo-secret-before-production",
    }
)


def is_local_environment(environment: str) -> bool:
    """Única definição de ambiente local; tudo o mais é tratado como produção."""
    return environment.strip().lower() in LOCAL_ENVIRONMENTS


def validate_runtime_settings(app_settings: Settings) -> None:
    # Em qualquer ambiente: nenhuma versão do Prescripta move dinheiro de verdade.
    stripe, key = app_settings.billing_provider == "stripe", app_settings.billing_stripe_key
    if (stripe or key) and not key.startswith(("sk_test_", "rk_test_")):
        raise UnsafeRuntimeConfiguration(
            "PRESCRIPTA_BILLING_STRIPE_KEY precisa ser uma chave de teste da Stripe"
        )
    if stripe and not app_settings.billing_stripe_webhook_secret:
        raise UnsafeRuntimeConfiguration(
            "PRESCRIPTA_BILLING_STRIPE_WEBHOOK_SECRET é necessário para aceitar os avisos"
        )
    if is_local_environment(app_settings.environment):
        return
    errors: list[str] = []
    if app_settings.secret_key in PLACEHOLDER_SECRET_KEYS:
        errors.append("PRESCRIPTA_SECRET_KEY usa o valor demonstrativo")
    elif len(app_settings.secret_key.encode("utf-8")) < MIN_SECRET_KEY_LENGTH:
        errors.append(
            f"PRESCRIPTA_SECRET_KEY precisa de ao menos {MIN_SECRET_KEY_LENGTH} bytes"
        )
    if app_settings.database_url.startswith("sqlite"):
        errors.append("SQLite não é permitido fora de ambiente local/teste")
    if app_settings.auto_seed:
        errors.append("PRESCRIPTA_AUTO_SEED deve estar desabilitado")
    if any("localhost" in origin or "127.0.0.1" in origin for origin in app_settings.cors_origins):
        errors.append("CORS contém origem local")
    if "*" in app_settings.cors_origins:
        errors.append("CORS curinga não é permitido")
    if app_settings.ai_enable_external_calls and not app_settings.config_encryption_key:
        errors.append("chave de criptografia ausente para credenciais externas")
    webhook_secret = app_settings.message_webhook_secret
    if webhook_secret and len(webhook_secret.encode("utf-8")) < MIN_SECRET_KEY_LENGTH:
        errors.append(
            f"PRESCRIPTA_MESSAGE_WEBHOOK_SECRET precisa de ao menos {MIN_SECRET_KEY_LENGTH} bytes"
        )
    metrics_token = app_settings.metrics_token
    if metrics_token and len(metrics_token.encode("utf-8")) < MIN_SECRET_KEY_LENGTH:
        errors.append(
            f"PRESCRIPTA_METRICS_TOKEN precisa de ao menos {MIN_SECRET_KEY_LENGTH} bytes"
        )
    if app_settings.billing_provider not in {"", "off"}:
        errors.append(
            "PRESCRIPTA_BILLING_PROVIDER simulado ou de teste libera plano sem pagamento"
        )
    if app_settings.smart_issuers:
        errors.append("PRESCRIPTA_SMART_ISSUERS é só para teste com dados fictícios")
    if app_settings.public_url and not app_settings.public_url.startswith("https://"):
        errors.append("PRESCRIPTA_PUBLIC_URL precisa ser um endereço https")
    if app_settings.mail_url:
        if not app_settings.mail_url.startswith(("smtp://", "smtps://")):
            errors.append("PRESCRIPTA_MAIL_URL precisa começar com smtp:// ou smtps://")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+", app_settings.mail_from):
            errors.append("PRESCRIPTA_MAIL_FROM precisa ser o e-mail de quem envia")
        if not app_settings.public_url:
            errors.append("PRESCRIPTA_PUBLIC_URL é necessário para os endereços dos e-mails")
    if app_settings.oidc_issuer:
        if not app_settings.oidc_issuer.startswith("https://"):
            errors.append("PRESCRIPTA_OIDC_ISSUER precisa ser um endereço https")
        if not app_settings.oidc_client_id:
            errors.append("PRESCRIPTA_OIDC_CLIENT_ID é necessário com um emissor")
        if not app_settings.public_url:
            errors.append("PRESCRIPTA_PUBLIC_URL é necessário para voltar da conta externa")
    if errors:
        raise UnsafeRuntimeConfiguration(
            "Configuração insegura para ambiente não local: " + "; ".join(errors)
        )
