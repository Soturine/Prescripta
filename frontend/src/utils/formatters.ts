import type { PrescriptionStatus, RiskLevel } from "../types/prescription";
import type { UserRole } from "../types/user";
import i18n, { currentLocale } from "../i18n";

export function splitList(value: string) {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function joinList(value: string[] | null | undefined) {
  return value?.join(", ") ?? "";
}

// Converte um código da API em rótulo localizado. Código desconhecido vira texto legível, nunca enum cru.
export function translateCode(namespace: string, code: string, fallback = humanizeTechnicalValue(code)) {
  const key = `${namespace}.${code.replace(/\./g, "_")}`;
  return i18n.exists(key) ? i18n.t(key) : fallback;
}

export function formatRisk(level: RiskLevel | string) {
  return translateCode("risk", level);
}

export function formatStatus(status: PrescriptionStatus | string) {
  return translateCode("status", status);
}

export function formatValidationStatus(status: string | null | undefined) {
  return status ? translateCode("validationStatus", status) : "-";
}

export function formatCapability(capability: string) {
  return translateCode("capabilities", capability);
}

// Efeito fora da taxonomia controlada chega como texto livre e é exibido como recebido.
export function formatAdverseEffect(code: string) {
  return translateCode("adverseEffects", code, code);
}

/** O servidor grava em UTC, e o SQLite devolve a hora sem dizer o fuso. Sem isto, ela seria lida como hora local. */
export function instantOf(value: string) {
  return new Date(/T[\d:.]+$/.test(value) ? `${value}Z` : value);
}

export function formatDateTime(value: string) {
  return new Intl.DateTimeFormat(currentLocale(), {
    dateStyle: "short",
    timeStyle: "short",
  }).format(instantOf(value));
}

// Dose exibida nunca é arredondada (o padrão de toLocaleString corta em 3 casas: 0,0005 → "0,001"),
// mantém zero à esquerda, sem zeros à direita e sem separador de milhar (em pt-BR o ponto de milhar
// é confundível com decimal). Ver alerta Anvisa 4614 sobre exibição de decimais em prescrição.
const doseFormatOptions: Intl.NumberFormatOptions = {
  maximumFractionDigits: 20,
  minimumIntegerDigits: 1,
  useGrouping: false,
};

// O backend serializa Decimal como texto ("4000.000000000000").
export function formatDose(value: number | string | null | undefined) {
  return value === null || value === undefined
    ? i18n.t("common.notCalculable")
    : `${Number(value).toLocaleString(currentLocale(), doseFormatOptions)} mg`;
}

export function formatRole(role: UserRole | string | null | undefined) {
  return role ? translateCode("roles", role) : "-";
}

export function humanizeTechnicalValue(value: string) {
  const spaced = value.replace(/[._-]+/g, " ").trim();
  return spaced ? spaced.charAt(0).toLocaleUpperCase(currentLocale()) + spaced.slice(1) : "-";
}

export function formatAuditAction(action: string) {
  return translateCode("auditActions", action);
}
