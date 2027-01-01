import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  ExternalLink,
  Eye,
  EyeOff,
  KeyRound,
  RefreshCw,
  Save,
  TestTube2,
  Trash2,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";

import LoadingState from "../components/LoadingState";
import { useAuth } from "../context/AuthContext";
import {
  deleteAICredential,
  fetchAIHealth,
  fetchAIModels,
  fetchAIProviders,
  fetchCurrentAISettings,
  saveAICredential,
  selectAIModel,
  testAIConnection,
} from "../services/api";
import type {
  AICredentialStatus,
  AIHealth,
  AIProviderId,
  AIProviderInfo,
} from "../types/aiSettings";
import { formatAI, formatDateTime, translateCode } from "../utils/formatters";

const providerOrder: AIProviderId[] = [
  "fallback",
  "openai",
  "gemini",
  "ollama",
  "openai_compatible",
];

export default function AISettings() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const [provider, setProvider] = useState<AIProviderId>("fallback");
  const [apiKey, setApiKey] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [selectedModel, setSelectedModel] = useState("");
  const [customModel, setCustomModel] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [externalCalls, setExternalCalls] = useState(false);
  const [useJsonMode, setUseJsonMode] = useState(true);
  const [timeoutSeconds, setTimeoutSeconds] = useState(30);
  const [temperature, setTemperature] = useState(0.2);
  const [maxOutputTokens, setMaxOutputTokens] = useState(900);
  const [credentialStatus, setCredentialStatus] = useState<AICredentialStatus | null>(null);

  const { data: providers = [] } = useQuery({
    queryKey: ["ai-providers"],
    queryFn: fetchAIProviders,
  });
  const { data: current, isLoading: isLoadingCurrent } = useQuery({
    queryKey: ["ai-settings-current"],
    queryFn: fetchCurrentAISettings,
  });
  // A API decide; a tela só evita oferecer o que ela recusaria.
  const canManage = can("ai.settings.manage") && Boolean(current?.can_manage);
  const { data: health } = useQuery({
    queryKey: ["ai-health"],
    queryFn: fetchAIHealth,
  });
  const { data: modelList, isFetching: isFetchingModels } = useQuery({
    queryKey: ["ai-models", provider],
    queryFn: () => fetchAIModels(provider, false),
  });

  useEffect(() => {
    if (!current) {
      return;
    }
    setProvider(current.provider);
    setSelectedModel(current.selected_model ?? "");
    setBaseUrl(current.credential?.base_url ?? "");
    setExternalCalls(current.enable_external_calls);
    setUseJsonMode(current.use_json_mode);
    setTimeoutSeconds(current.timeout_seconds);
    setTemperature(current.temperature);
    setMaxOutputTokens(current.max_output_tokens);
    setCredentialStatus(current.credential);
  }, [current]);

  const activeProvider = useMemo(
    () => providers.find((item) => item.provider === provider),
    [provider, providers],
  );
  const models = modelList?.models ?? [];
  const activeModel = customModel.trim() || selectedModel || null;
  const displayedCredential =
    credentialStatus?.provider === provider
      ? credentialStatus
      : current?.provider === provider
        ? current.credential
        : null;

  const saveCredentialMutation = useMutation({
    mutationFn: () =>
      saveAICredential({
        provider,
        api_key: apiKey.trim() || null,
        base_url: baseUrl.trim() || null,
        persist: true,
      }),
    onSuccess: async (status) => {
      setCredentialStatus(status);
      setApiKey("");
      await queryClient.invalidateQueries({ queryKey: ["ai-settings-current"] });
      await queryClient.invalidateQueries({ queryKey: ["ai-health"] });
    },
  });
  const deleteCredentialMutation = useMutation({
    mutationFn: () => deleteAICredential(provider),
    onSuccess: async (status) => {
      setCredentialStatus(status);
      setApiKey("");
      await queryClient.invalidateQueries({ queryKey: ["ai-settings-current"] });
      await queryClient.invalidateQueries({ queryKey: ["ai-health"] });
    },
  });
  const refreshModelsMutation = useMutation({
    mutationFn: () => fetchAIModels(provider, true),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["ai-models", provider] });
      await queryClient.invalidateQueries({ queryKey: ["ai-health"] });
    },
  });
  const testMutation = useMutation({
    mutationFn: () =>
      testAIConnection({
        provider,
        model: activeModel,
        base_url: baseUrl.trim() || null,
        enable_external_calls: externalCalls,
        use_json_mode: useJsonMode,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["ai-settings-current"] });
      await queryClient.invalidateQueries({ queryKey: ["ai-models", provider] });
      await queryClient.invalidateQueries({ queryKey: ["ai-health"] });
    },
  });
  const selectMutation = useMutation({
    mutationFn: () =>
      selectAIModel({
        provider,
        selected_model: selectedModel || null,
        custom_model: customModel.trim() || null,
        base_url: baseUrl.trim() || null,
        enable_external_calls: externalCalls,
        timeout_seconds: timeoutSeconds,
        temperature,
        max_output_tokens: maxOutputTokens,
        use_json_mode: useJsonMode,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["ai-settings-current"] });
      await queryClient.invalidateQueries({ queryKey: ["ai-health"] });
    },
  });

  return (
    <div className="grid gap-6">
      <header>
        <h1 className="text-3xl font-bold text-ink outline-none" id="page-title" tabIndex={-1}>{t("aiSettings.title")}</h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
          {t("aiSettings.description")}
        </p>
      </header>

      <section className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm font-medium leading-6 text-amber-900">
        {t("aiSettings.notice")}
      </section>

      <AIHealthPanel health={health ?? null} />

      {isLoadingCurrent ? <LoadingState label={t("aiSettings.loading")} /> : null}
      {current && can("ai.settings.manage") && !canManage ? (
        <p className="rounded-lg border border-slate-200 bg-surface p-4 text-sm text-slate-700" role="status">
          {t("aiSettings.managedElsewhere")}
        </p>
      ) : null}

      <section className="grid grid-cols-1 gap-4 xl:grid-cols-[0.9fr_1.1fr]">
        <div className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
          <div className="flex items-center gap-3">
            <KeyRound aria-hidden="true" className="h-5 w-5 text-ocean" />
            <h2 className="text-lg font-bold text-ink">{t("aiSettings.providerCredential")}</h2>
          </div>

          <div className="mt-4 grid gap-4">
            <label className="grid gap-1.5">
              <span className="label">{t("aiSettings.provider")}</span>
              <select
                className="field"
                disabled={!canManage}
                value={provider}
                onChange={(event) => {
                  setProvider(event.target.value as AIProviderId);
                  setSelectedModel("");
                  setCustomModel("");
                }}
              >
                {providerOrder.map((item) => {
                  const info = providers.find((providerItem) => providerItem.provider === item);
                  return (
                    <option key={item} value={item}>
                      {item === "fallback" ? formatAI(item) : info?.label ?? item}
                    </option>
                  );
                })}
              </select>
            </label>

            <div className="grid gap-2 rounded-lg border border-slate-100 bg-slate-50 p-3 text-sm">
              <StatusLine label={t("aiSettings.activeProvider")} value={current ? formatAI(current.provider) : "-"} />
              <StatusLine label={t("aiSettings.activeModel")} value={formatAI(current?.selected_model)} />
              <StatusLine label={t("aiSettings.externalCalls")} value={current?.enable_external_calls ? t("aiSettings.enabled") : t("aiSettings.disabled")} />
              <StatusLine label={t("aiSettings.savedKey")} value={displayedCredential?.masked_api_key ?? t("aiSettings.keyMissing")} />
              <StatusLine label={t("aiSettings.persistence")} value={displayedCredential?.is_persistent ? t("aiSettings.encrypted") : t("aiSettings.memory")} />
              <StatusLine label={t("aiSettings.lastCheck")} value={displayedCredential?.last_verified_at ? formatDateTime(displayedCredential.last_verified_at) : "-"} />
            </div>

            {activeProvider?.requires_base_url ? (
              <label className="grid gap-1.5">
                <span className="label">{t("aiSettings.baseUrl")}</span>
                <input
                  className="field"
                  disabled={!canManage}
                  placeholder={provider === "ollama" ? "http://localhost:11434" : "https://provider.example/v1"}
                  value={baseUrl}
                  onChange={(event) => setBaseUrl(event.target.value)}
                />
              </label>
            ) : null}

            {activeProvider?.requires_api_key ? (
              <label className="grid gap-1.5">
                <span className="label">{t("aiSettings.apiKey")}</span>
                <div className="flex gap-2">
                  <input
                    autoComplete="off"
                    className="field"
                    disabled={!canManage}
                    placeholder={displayedCredential?.masked_api_key ?? t("aiSettings.keyPlaceholder")}
                    type={showKey ? "text" : "password"}
                    value={apiKey}
                    onChange={(event) => setApiKey(event.target.value)}
                  />
                  <button
                    className="btn-secondary aspect-square px-3"
                    onClick={() => setShowKey((value) => !value)}
                    title={showKey ? t("aiSettings.hideKey") : t("aiSettings.showKey")}
                    type="button"
                  >
                    {showKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </label>
            ) : null}

            <div className="flex flex-wrap gap-2">
              <button
                className="btn-primary"
                disabled={!canManage || saveCredentialMutation.isPending || provider === "fallback"}
                onClick={() => saveCredentialMutation.mutate()}
                type="button"
              >
                <Save aria-hidden="true" className="h-4 w-4" />
                {t("aiSettings.saveKey")}
              </button>
              <button
                className="btn-secondary"
                disabled={!canManage || deleteCredentialMutation.isPending || provider === "fallback"}
                onClick={() => deleteCredentialMutation.mutate()}
                type="button"
              >
                <Trash2 aria-hidden="true" className="h-4 w-4" />
                {t("aiSettings.deleteKey")}
              </button>
            </div>

            <ProviderLinks provider={activeProvider} />
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
          <div className="flex items-center gap-3">
            <RefreshCw aria-hidden="true" className="h-5 w-5 text-ocean" />
            <h2 className="text-lg font-bold text-ink">{t("aiSettings.modelCall")}</h2>
          </div>

          <div className="mt-4 grid gap-4">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-100 bg-slate-50 p-3">
              <div>
                <p className="text-sm font-bold text-ink">{t("aiSettings.modelList")}</p>
                <p className="text-xs text-slate-500">
                  {t("aiSettings.modelListStatus", {
                    status: translateCode("aiSettings.listStatus", modelList?.status ?? "manual"),
                    date: modelList?.last_refreshed_at ? formatDateTime(modelList.last_refreshed_at) : "-",
                  })}
                </p>
              </div>
              <button
                className="btn-secondary"
                disabled={!canManage || refreshModelsMutation.isPending || isFetchingModels}
                onClick={() => refreshModelsMutation.mutate()}
                type="button"
              >
                <RefreshCw aria-hidden="true" className="h-4 w-4" />
                {t("aiSettings.refreshModels")}
              </button>
            </div>

            {modelList?.error ? (
              <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm font-semibold text-amber-900">
                {modelList.error}
              </p>
            ) : null}

            <label className="grid gap-1.5">
              <span className="label">{t("aiSettings.availableModel")}</span>
              <select
                className="field"
                disabled={!canManage || Boolean(customModel)}
                value={selectedModel}
                onChange={(event) => setSelectedModel(event.target.value)}
              >
                <option value="">{t("aiSettings.selectModel")}</option>
                {models.map((model) => (
                  <option key={model.model_id} value={model.model_id}>
                    {model.display_name}
                    {model.is_verified ? ` (${t("aiSettings.verified")})` : ""}
                  </option>
                ))}
              </select>
            </label>

            <label className="grid gap-1.5">
              <span className="label">{t("aiSettings.customModel")}</span>
              <input
                className="field"
                disabled={!canManage}
                placeholder={t("aiSettings.customModelPlaceholder")}
                value={customModel}
                onChange={(event) => setCustomModel(event.target.value)}
              />
            </label>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="flex items-center gap-3 rounded-lg border border-slate-200 p-3 text-sm font-semibold text-slate-700">
                <input
                  checked={externalCalls}
                  className="h-4 w-4 accent-ocean"
                  disabled={!canManage || provider === "fallback"}
                  onChange={(event) => setExternalCalls(event.target.checked)}
                  type="checkbox"
                />
                {t("aiSettings.allowExternal")}
              </label>
              <label className="flex items-center gap-3 rounded-lg border border-slate-200 p-3 text-sm font-semibold text-slate-700">
                <input
                  checked={useJsonMode}
                  className="h-4 w-4 accent-ocean"
                  disabled={!canManage}
                  onChange={(event) => setUseJsonMode(event.target.checked)}
                  type="checkbox"
                />
                {t("aiSettings.jsonMode")}
              </label>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <label className="grid gap-1.5">
                <span className="label">{t("aiSettings.timeout")}</span>
                <input
                  className="field"
                  disabled={!canManage}
                  min={1}
                  max={120}
                  type="number"
                  value={timeoutSeconds}
                  onChange={(event) => setTimeoutSeconds(Number(event.target.value))}
                />
              </label>
              <label className="grid gap-1.5">
                <span className="label">{t("aiSettings.temperature")}</span>
                <input
                  className="field"
                  disabled={!canManage}
                  max={2}
                  min={0}
                  step={0.1}
                  type="number"
                  value={temperature}
                  onChange={(event) => setTemperature(Number(event.target.value))}
                />
              </label>
              <label className="grid gap-1.5">
                <span className="label">{t("aiSettings.maxTokens")}</span>
                <input
                  className="field"
                  disabled={!canManage}
                  min={64}
                  max={8000}
                  type="number"
                  value={maxOutputTokens}
                  onChange={(event) => setMaxOutputTokens(Number(event.target.value))}
                />
              </label>
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                className="btn-secondary"
                disabled={!canManage || testMutation.isPending}
                onClick={() => testMutation.mutate()}
                type="button"
              >
                <TestTube2 aria-hidden="true" className="h-4 w-4" />
                {t("aiSettings.testConnection")}
              </button>
              <button
                className="btn-primary"
                disabled={!canManage || selectMutation.isPending}
                onClick={() => selectMutation.mutate()}
                type="button"
              >
                <Save aria-hidden="true" className="h-4 w-4" />
                {t("aiSettings.activateModel")}
              </button>
            </div>

            {testMutation.data ? (
              <p
                className={[
                  "rounded-lg border p-3 text-sm font-semibold",
                  testMutation.data.success
                    ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                    : "border-amber-200 bg-amber-50 text-amber-900",
                ].join(" ")}
              >
                {testMutation.data.message}
              </p>
            ) : null}
            {selectMutation.isError || saveCredentialMutation.isError || testMutation.isError ? (
              <p className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm font-semibold text-red-700">
                {t("aiSettings.operationError")}
              </p>
            ) : null}
          </div>
        </div>
      </section>
    </div>
  );
}

function AIHealthPanel({ health }: { health: AIHealth | null }) {
  const { t } = useTranslation();
  const degraded = health?.circuit_breaker_state === "open";
  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-slate-100 text-ocean">
            <Activity aria-hidden="true" className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-ink">{t("aiSettings.health")}</h2>
            <p className="mt-1 text-sm leading-6 text-slate-600">
              {t("aiSettings.healthDescription")}
            </p>
          </div>
        </div>
        <span
          className={[
            "rounded-lg px-3 py-1 text-xs font-bold",
            degraded ? "bg-amber-50 text-amber-800" : "bg-emerald-50 text-emerald-700",
          ].join(" ")}
        >
          {degraded ? t("aiSettings.breakerOpen") : t("aiSettings.operational")}
        </span>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <HealthMetric label={t("aiSettings.provider")} value={health ? formatAI(health.provider) : "-"} />
        <HealthMetric label={t("aiSettings.model")} value={formatAI(health?.selected_model)} />
        <HealthMetric label={t("aiSettings.externalCalls")} value={health?.external_calls_enabled ? t("aiSettings.enabled") : t("aiSettings.disabled")} />
        <HealthMetric label={t("aiSettings.credential")} value={health ? translateCode("aiSettings.credentialStatus", health.credential_status) : "-"} />
        <HealthMetric label={t("aiSettings.modelCache")} value={health ? translateCode("aiSettings.cacheStatus", health.cache_status) : "-"} />
        <HealthMetric label={t("aiSettings.jsonModeShort")} value={health?.json_mode_enabled ? t("aiSettings.jsonActive") : t("aiSettings.jsonInactive")} />
        <HealthMetric label={t("aiSettings.recentFailures")} value={String(health?.failure_count ?? 0)} />
        <HealthMetric
          label={t("aiSettings.lastCheck")}
          value={health?.last_verified_at ? formatDateTime(health.last_verified_at) : "-"}
        />
      </div>

      {health?.last_error ? (
        <p className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm font-semibold text-amber-900">
          {t("aiSettings.lastError", { message: health.last_error })}
        </p>
      ) : null}

      {health?.recent_events.length ? (
        <div className="mt-4 rounded-lg border border-slate-100 bg-slate-50 p-4">
          <h3 className="text-sm font-bold text-ink">{t("aiSettings.recentHistory")}</h3>
          <div className="mt-3 grid gap-2">
            {health.recent_events.slice(0, 4).map((event) => (
              <div
                className="flex flex-col gap-1 rounded-lg bg-surface p-3 text-sm sm:flex-row sm:items-center sm:justify-between"
                key={`${event.action}-${event.created_at}`}
              >
                <span className="font-semibold text-ink">
                  {translateCode("aiSettings.events", event.action)}: {event.provider}
                  {event.model ? ` / ${event.model}` : ""}
                </span>
                <span className="text-xs font-semibold text-slate-500">
                  {translateCode("aiSettings.results", event.result)}, {formatDateTime(event.created_at)}
                </span>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  );
}

function HealthMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
      <p className="text-xs font-bold text-slate-500">{label}</p>
      <p className="mt-1 break-words text-sm font-bold text-ink">{value}</p>
    </div>
  );
}

function StatusLine({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-slate-500">{label}</span>
      <span className="text-right font-bold text-ink">{value}</span>
    </div>
  );
}

function ProviderLinks({
  provider,
}: {
  provider: AIProviderInfo | undefined;
}) {
  const { t } = useTranslation();
  if (!provider?.api_key_url && !provider?.docs_url) {
    return null;
  }
  return (
    <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-3">
      {provider.api_key_url ? (
        <a className="btn-secondary" href={provider.api_key_url} rel="noreferrer" target="_blank">
          <ExternalLink aria-hidden="true" className="h-4 w-4" />
          {t("aiSettings.getKey")}
        </a>
      ) : null}
      {provider.docs_url ? (
        <a className="btn-secondary" href={provider.docs_url} rel="noreferrer" target="_blank">
          <ExternalLink aria-hidden="true" className="h-4 w-4" />
          {t("aiSettings.openDocs")}
        </a>
      ) : null}
    </div>
  );
}
