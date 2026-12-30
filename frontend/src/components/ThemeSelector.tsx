import { Monitor, Moon, Sun } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { selectTheme, THEME_PREFERENCES, themePreference } from "../theme";

const icons = { system: Monitor, light: Sun, dark: Moon };

export default function ThemeSelector() {
  const { t } = useTranslation();
  const [preference, setPreference] = useState(themePreference);

  return (
    <fieldset className="flex items-center gap-1 rounded-lg border border-slate-200 p-1">
      <legend className="sr-only">{t("theme.label")}</legend>
      {THEME_PREFERENCES.map((option) => {
        const Icon = icons[option];
        return (
          <label
            className="relative flex min-h-9 flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-md px-2.5 text-xs font-semibold text-slate-600 has-checked:bg-cyan-50 has-checked:text-ocean has-focus-visible:outline-3 has-focus-visible:outline-focus"
            key={option}
          >
            <input
              checked={preference === option}
              className="absolute inset-0 cursor-pointer opacity-0"
              name="theme"
              onChange={() => {
                selectTheme(option);
                setPreference(option);
              }}
              type="radio"
              value={option}
            />
            <Icon aria-hidden="true" className="h-4 w-4" />
            {t(`theme.${option}`)}
          </label>
        );
      })}
    </fieldset>
  );
}
