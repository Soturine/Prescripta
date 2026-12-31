import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";

/**
 * Pedido que não pode acontecer duas vezes. Repetir o mesmo conteúdo depois de uma queda de rede usa a
 * mesma chave, e o servidor devolve o que já fez. Depois que dá certo, a chave é outra: dois
 * recebimentos iguais e seguidos são dois recebimentos.
 */
export function useKeyed<Payload, Result>(
  send: (payload: Payload, key: string) => Promise<Result>,
  { scope, onSuccess }: { scope: string; onSuccess?: (result: Result) => void },
) {
  const client = useQueryClient();
  const attempt = useRef({ signature: "", key: "" });
  return useMutation({
    mutationFn: (payload: Payload) => {
      const signature = JSON.stringify(payload);
      if (attempt.current.signature !== signature) attempt.current = { signature, key: crypto.randomUUID() };
      return send(payload, attempt.current.key);
    },
    onSuccess: (result) => {
      attempt.current = { signature: "", key: "" };
      onSuccess?.(result);
    },
    // Recusa quase sempre quer dizer que a tela estava velha.
    onSettled: () => client.invalidateQueries({ queryKey: [scope] }),
  });
}
