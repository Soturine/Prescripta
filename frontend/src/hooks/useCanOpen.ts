import { findRoute, routeAllowed } from "../config/routes";
import { useAuth } from "../context/AuthContext";

/** Atalho para outra tela segue a mesma regra do menu: permissão da pessoa e módulo da organização. */
export function useCanOpen() {
  const { canAny, user } = useAuth();
  return (path: string) => {
    const route = findRoute(path);
    return Boolean(route && routeAllowed(route, canAny, user?.organization));
  };
}
