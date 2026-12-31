import { useQuery } from "@tanstack/react-query";

import { organizationHas } from "../../config/routes";
import { useAuth } from "../../context/AuthContext";
import { fetchPatientShares } from "../../services/portalAdmin";

export const sharesKey = (patientId: number) => ["portal", "shares", patientId];

/** Quem pode liberar algo no portal, e o que já está liberado para este paciente. */
export function useShares(patientId: number) {
  const { can, user } = useAuth();
  const allowed = can("portal.share") && organizationHas({ module: "portal" }, user?.organization);
  const query = useQuery({ queryKey: sharesKey(patientId), queryFn: () => fetchPatientShares(patientId), enabled: allowed });
  return { allowed, query };
}
