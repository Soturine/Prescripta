export const THEME_STORAGE_KEY = "prescripta:theme";
export const THEME_PREFERENCES = ["system", "light", "dark"] as const;
export type ThemePreference = (typeof THEME_PREFERENCES)[number];

const SYSTEM_DARK = "(prefers-color-scheme: dark)";

export function themePreference(): ThemePreference {
  try {
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
    return THEME_PREFERENCES.find((item) => item === stored) ?? "system";
  } catch {
    return "system";
  }
}

export function applyTheme(preference: ThemePreference = themePreference()): void {
  const dark = preference === "dark" || (preference === "system" && window.matchMedia(SYSTEM_DARK).matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
}

export function selectTheme(preference: ThemePreference): void {
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, preference);
  } catch {
    // Sem armazenamento, a escolha vale só para esta página.
  }
  applyTheme(preference);
}

/** Acompanha o sistema e as outras abas enquanto o app estiver aberto. */
export function watchTheme(): void {
  window.matchMedia(SYSTEM_DARK).addEventListener("change", () => applyTheme());
  window.addEventListener("storage", (event) => {
    if (event.key === THEME_STORAGE_KEY) applyTheme();
  });
}
