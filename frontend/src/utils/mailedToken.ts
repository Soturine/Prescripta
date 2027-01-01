const TOKEN_LENGTH = 43;

/**
 * O código vem no fragmento do endereço, que o navegador não envia ao servidor nem em `Referer`.
 * No endereço que foi por e-mail há mais uma parte depois do ponto: a prova de que ele chegou lá.
 */
export function mailedToken(hash: string): { token: string | null; proof: string | null } {
  const [token, proof] = hash.replace(/^#/, "").split(".");
  return { token: token.length === TOKEN_LENGTH ? token : null, proof: proof || null };
}
