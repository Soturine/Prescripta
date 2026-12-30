import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import ThemeSelector from "./components/ThemeSelector";
import { applyTheme, THEME_STORAGE_KEY, themePreference } from "./theme";

afterEach(() => window.localStorage.removeItem(THEME_STORAGE_KEY));

describe("tema", () => {
  it("persiste a escolha e a aplica ao documento", () => {
    render(<ThemeSelector />);
    fireEvent.click(screen.getByRole("radio", { name: "Escuro" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
    fireEvent.click(screen.getByRole("radio", { name: "Claro" }));
    expect(document.documentElement.dataset.theme).toBe("light");
  });

  it("segue o sistema por padrão e ignora valor inválido", () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, "neon");
    expect(themePreference()).toBe("system");
    vi.mocked(window.matchMedia).mockReturnValueOnce({ matches: true } as MediaQueryList);
    applyTheme();
    expect(document.documentElement.dataset.theme).toBe("dark");
  });
});
