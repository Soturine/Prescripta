import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import LanguageSelector from "../components/LanguageSelector";
import i18n, {
  LOCALE_STORAGE_KEY,
  resolveLocale,
  selectLocale,
  SUPPORTED_LOCALES,
} from ".";
import { formatMissing } from "../utils/clinicalAnswers";
import { formatAI, formatDateTime, formatDose, formatStatus } from "../utils/formatters";

describe("locale resolution and presentation", () => {
  beforeEach(async () => {
    window.localStorage.clear();
    await selectLocale("pt-BR");
  });

  it("honors manual, persisted, navigator language order and fallback", () => {
    expect(resolveLocale({ manual: "en-US", persisted: "pt-BR", languages: ["pt-BR"] })).toBe("en-US");
    expect(resolveLocale({ persisted: "pt_BR", languages: ["en-US"] })).toBe("pt-BR");
    expect(resolveLocale({ languages: ["fr-FR", "en-GB"], language: "pt-BR" })).toBe("en-US");
    expect(resolveLocale({ languages: ["es-419"], language: "de-DE" })).toBe("es-ES");
    expect(resolveLocale({ languages: ["fr-FR"], language: "de-DE" })).toBe("pt-BR");
  });

  it("persists an accessible manual selection without health data", async () => {
    render(<LanguageSelector />);
    const selector = screen.getByRole("combobox", { name: "Selecionar idioma" });
    expect(screen.getByRole("option", { name: "Português (Brasil)" })).toBeVisible();
    expect(screen.getByRole("option", { name: "English (United States)" })).toBeVisible();
    fireEvent.change(selector, { target: { value: "en-US" } });
    await waitFor(() => expect(i18n.resolvedLanguage).toBe("en-US"));
    expect(window.localStorage).toHaveLength(1);
    expect(window.localStorage.getItem(LOCALE_STORAGE_KEY)).toBe("en-US");
    expect(document.documentElement.lang).toBe("en-US");
  });

  it("translates the missing data the server names in Portuguese, and keeps what it does not know", async () => {
    await selectLocale("en-US");
    expect(formatMissing("condição renal")).toBe("renal condition");
    expect(formatMissing("status de diabetes (registros em conflito)")).toBe("diabetes status (conflicting records)");
    expect(formatMissing("creatinina")).toBe("creatinina");
    await selectLocale("pt-BR");
    expect(formatMissing("status de diabetes (registros em conflito)")).toBe("status de diabetes (registros em conflito)");
  });

  it("never shows the internal name of the local mode", async () => {
    await selectLocale("es-ES");
    expect(formatAI("fallback")).toBe("Reglas locales, sin IA");
    expect(formatAI("openai")).toBe("openai");
  });

  it("localizes statuses, numbers and dates while preserving clinical units", async () => {
    await selectLocale("pt-BR");
    expect(formatStatus("allowed_with_warning")).toBe("Permitido com ressalvas");
    const ptDate = formatDateTime("2026-08-09T12:30:00Z");
    expect(formatDose(1234.5)).toContain("mg");

    await selectLocale("en-US");
    expect(formatStatus("allowed_with_warning")).toBe("Allowed with warnings");
    expect(formatStatus("new_internal_state")).toBe("New internal state");
    expect(formatDateTime("2026-08-09T12:30:00Z")).not.toBe(ptDate);
    expect(formatDose(1234.5)).toContain("mg");
  });

  it("loads Spanish when asked and writes numbers and dates the Spanish way", async () => {
    await selectLocale("es-ES");
    expect(document.documentElement.lang).toBe("es-ES");
    expect(i18n.t("identifiers.save")).toBe("Guardar documento");
    expect(formatStatus("allowed_with_warning")).toBe("Permitido con advertencias");
    expect(formatDose(1234.5)).toMatch(/1\.?234,5\smg/);
  });

  it("keeps the last choice when two languages are asked for in a row", async () => {
    await Promise.all([selectLocale("es-ES"), selectLocale("en-US")]);
    expect(i18n.resolvedLanguage).toBe("en-US");
    expect(window.localStorage.getItem(LOCALE_STORAGE_KEY)).toBe("en-US");
  });

  // Quem usa comando de voz diz o que está escrito no botão (WCAG 2.5.3). O nome longo "xOf" precisa conter o curto "x".
  it.each(SUPPORTED_LOCALES)("keeps the visible label inside the longer spoken name in %s", async (locale) => {
    await selectLocale(locale);
    const titles = ["records.titleOf", "medicationsPage.editOf"]; // um título de página e a dica de um botão que mostra outro texto
    const broken: string[] = [];
    const walk = (node: Record<string, unknown>, path: string) => {
      for (const [key, value] of Object.entries(node)) {
        if (typeof value === "object" && value) walk(value as Record<string, unknown>, `${path}${key}.`);
        const visible = node[key.replace(/Of$/, "")];
        if (!key.endsWith("Of") || typeof value !== "string" || typeof visible !== "string") continue;
        if (titles.includes(path + key) || value.startsWith("{{action}}")) continue;
        if (!value.toLowerCase().includes(visible.toLowerCase())) broken.push(`${path}${key}`);
      }
    };
    walk(i18n.getResourceBundle(locale, "translation") as Record<string, unknown>, "");
    expect(broken).toEqual([]);
  });
});
