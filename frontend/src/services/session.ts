import { QueryClient } from "@tanstack/react-query";

import { networkDefaults } from "./network";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: { ...networkDefaults.queries, refetchOnWindowFocus: false, retry: 1 },
    mutations: networkDefaults.mutations,
  },
});

let epoch = 0;

export const sessionEpoch = () => epoch;

/**
 * Entrar, sair ou trocar de conta abre uma época nova. Respostas da época anterior não derrubam a
 * sessão atual, e nenhum dado carregado para uma pessoa continua em memória para a seguinte.
 */
export function startSessionEpoch() {
  epoch += 1;
  queryClient.clear();
}

/** A própria conta trocou o cookie: um 401 de pedido em voo se refere ao cookie antigo. */
export function rotateSession() {
  epoch += 1;
}
