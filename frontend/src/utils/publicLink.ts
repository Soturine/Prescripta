/** Onde a interface está publicada. A demonstração, sem servidor, guarda a rota depois do `#`. */
let base = { address: window.location.origin, newTab: true };

export const setPublicBase = (next: typeof base) => { base = next; };
export const opensNewTab = () => base.newTab;

/** Endereço para entregar a alguém. O código depois do `#` não sai do navegador de quem abre o link. */
export const publicLink = (path: string, token = "") => `${base.address}${path}${token && `#${token}`}`;
