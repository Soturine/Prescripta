import type { DefaultOptions } from "@tanstack/react-query";

/**
 * Sem conexão, o pedido falha na hora. O padrão da biblioteca guardaria a ação e a mandaria sozinha quando
 * a rede voltasse, talvez minutos depois e em outra tela.
 */
export const networkDefaults = {
  queries: { networkMode: "always", refetchOnReconnect: true },
  mutations: { networkMode: "always" },
} satisfies DefaultOptions;
