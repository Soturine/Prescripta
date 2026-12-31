import axios from "axios";

import i18n from "../i18n";
import { authErrorCode } from "./account";

/**
 * Texto do código estável do servidor: primeiro o da área, depois o que vale para a organização inteira
 * (modo de leitura, módulo desligado). O texto bruto da resposta nunca aparece.
 */
export function codedMessage(error: unknown, namespace: string): string {
  const code = authErrorCode(error);
  const line = axios.isAxiosError<{ detail?: { line?: number } }>(error) ? error.response?.data?.detail?.line : undefined;
  for (const key of [`${namespace}.${code}`, `organizationErrors.${code}`]) if (i18n.exists(key)) return i18n.t(key, { line });
  if (axios.isAxiosError(error) && error.response?.status === 422) return i18n.t(`${namespace}.invalid`);
  return i18n.t(`${namespace}.unknown`);
}
