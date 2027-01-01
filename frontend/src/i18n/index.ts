import i18n, { type ResourceKey } from "i18next";
import { initReactI18next } from "react-i18next";

import ptBR from "./locales/pt-BR.json";

export const SUPPORTED_LOCALES = ["pt-BR", "en-US", "es-ES"] as const;
export type SupportedLocale = (typeof SUPPORTED_LOCALES)[number];
export const LOCALE_STORAGE_KEY = "prescripta:locale";

export function normalizeLocale(value: string | null | undefined): SupportedLocale | null {
  if (!value) return null;
  const normalized = value.replace("_", "-").toLowerCase();
  if (normalized === "pt" || normalized.startsWith("pt-")) return "pt-BR";
  if (normalized === "en" || normalized.startsWith("en-")) return "en-US";
  if (normalized === "es" || normalized.startsWith("es-")) return "es-ES";
  return null;
}

export function resolveLocale(options: {
  manual?: string | null;
  persisted?: string | null;
  languages?: readonly string[];
  language?: string | null;
}): SupportedLocale {
  const candidates = [
    options.manual,
    options.persisted,
    ...(options.languages ?? []),
    options.language,
  ];
  for (const candidate of candidates) {
    const locale = normalizeLocale(candidate);
    if (locale) return locale;
  }
  return "pt-BR";
}

export function detectBrowserLocale(): SupportedLocale {
  return resolveLocale({
    persisted: window.localStorage.getItem(LOCALE_STORAGE_KEY),
    languages: navigator.languages,
    language: navigator.language,
  });
}

/** Baixado só por quem usa o idioma. O português vem junto porque cobre o que faltar nos outros. */
const LATER: Partial<Record<SupportedLocale, () => Promise<{ default: ResourceKey }>>> = {
  "en-US": () => import("./locales/en-US.json"),
  "es-ES": () => import("./locales/es-ES.json"),
};

async function loadLocale(locale: SupportedLocale): Promise<void> {
  const load = LATER[locale];
  if (load && !i18n.hasResourceBundle(locale, "translation")) {
    i18n.addResourceBundle(locale, "translation", (await load()).default);
  }
}

const first = typeof window === "undefined" ? "pt-BR" : detectBrowserLocale();

void i18n.use(initReactI18next).init({
  resources: {
    "pt-BR": { translation: ptBR },
  },
  lng: LATER[first] ? "pt-BR" : first,
  partialBundledLanguages: true,
  fallbackLng: "pt-BR",
  supportedLngs: [...SUPPORTED_LOCALES],
  load: "currentOnly",
  interpolation: { escapeValue: false },
  returnNull: false,
});

let wanted: SupportedLocale = first;

async function show(locale: SupportedLocale): Promise<void> {
  wanted = locale;
  await loadLocale(locale);
  // Quem troca duas vezes seguidas fica com a última escolha, não com o arquivo que chegou por último.
  if (wanted !== locale) return;
  await i18n.changeLanguage(locale);
  document.documentElement.lang = locale;
}

export async function selectLocale(locale: SupportedLocale): Promise<void> {
  await show(locale);
  if (wanted === locale) window.localStorage.setItem(LOCALE_STORAGE_KEY, locale);
}

/** A primeira tela espera o idioma dela. Sem rede para buscá-lo, abre em português. */
export const localeReady: Promise<void> = LATER[first] ? show(first).catch(() => undefined) : Promise.resolve();

export function currentLocale(): SupportedLocale {
  return normalizeLocale(i18n.resolvedLanguage ?? i18n.language) ?? "pt-BR";
}

export default i18n;
