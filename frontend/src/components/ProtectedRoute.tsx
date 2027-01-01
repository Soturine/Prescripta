import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, Outlet, useLocation } from "react-router-dom";

import { findRoute, organizationHas } from "../config/routes";
import { useAuth } from "../context/AuthContext";
import type { Capability, UserRole } from "../types/user";
import LoadingState from "./LoadingState";

type ProtectedRouteProps = {
  roles?: UserRole[];
  capabilities?: Capability[];
  requireAnyCapability?: boolean;
};

export default function ProtectedRoute({
  roles,
  capabilities,
  requireAnyCapability = false,
}: ProtectedRouteProps) {
  const { t } = useTranslation();
  const { can, canAccess, canAny, isAuthenticated, isLoading, user } = useAuth();
  const location = useLocation();
  const route = findRoute(location.pathname);
  // Quem abriu um endereço sem ter entrado volta a ele depois do login. Quem saiu não: a próxima pessoa
  // deste computador não deve cair na tela da anterior.
  const [wasIn, setWasIn] = useState(isAuthenticated);
  if (isAuthenticated && !wasIn) setWasIn(true);

  if (isLoading) {
    return <LoadingState label={t("accessDenied.validating")} />;
  }

  if (!isAuthenticated) {
    return <Navigate replace state={wasIn ? null : { from: location }} to="/login" />;
  }

  if (roles && !canAccess(roles)) {
    return <Navigate replace to="/access-denied" />;
  }

  if (
    capabilities?.length &&
    !(requireAnyCapability ? canAny(...capabilities) : can(...capabilities))
  ) {
    return <Navigate replace to="/access-denied" />;
  }

  if (route && !organizationHas(route, user?.organization)) {
    return <Navigate replace to="/access-denied" />;
  }

  return <Outlet />;
}
