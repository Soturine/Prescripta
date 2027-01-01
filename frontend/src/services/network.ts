import type { DefaultOptions } from "@tanstack/react-query";
import { isAxiosError } from "axios";

/**
 * Sem conexão, o pedido falha na hora. O padrão da biblioteca guardaria a ação e a mandaria sozinha quando
 * a rede voltasse, talvez minutos depois e em outra tela.
 */
export const networkDefaults = {
  queries: { networkMode: "always", refetchOnReconnect: true },
  mutations: { networkMode: "always" },
} satisfies DefaultOptions;

/**
 * Se a tela não tem o que mostrar. Uma atualização que falha por falta de rede não apaga o que já foi lido,
 * nem a janela aberta com o trabalho de alguém. Já a recusa do servidor apaga: o acesso pode ter acabado.
 */
export function nothingToShow(query: { data: unknown; error: unknown }) {
  return Boolean(query.error) && (query.data === undefined || refused(query.error));
}

/** O servidor respondeu que não, o que é diferente de ele não ter respondido. */
export function refused(error: unknown) {
  const status = isAxiosError(error) ? error.response?.status : undefined;
  // 408 e 429 são passageiros: pedir de novo resolve.
  return status !== undefined && status < 500 && status !== 408 && status !== 429;
}
