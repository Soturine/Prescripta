import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import LanguageSelector from "./LanguageSelector";

/** Telas de quem ainda não entrou: uma coluna, sem menu. */
export default function EntryScreen({ title, children }: { title: string; children: ReactNode }) {
  const { t } = useTranslation();
  return (
    <main className="mx-auto grid min-h-dvh max-w-xl content-start gap-6 px-5 py-10">
      <div className="flex items-center justify-between gap-4">
        <p className="font-bold">{t("common.appName")}</p>
        <LanguageSelector />
      </div>
      <h1 className="text-3xl font-bold">{title}</h1>
      {children}
    </main>
  );
}
