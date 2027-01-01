import { request } from "@playwright/test";

import { credentials } from "./helpers";

/** A demonstração começa com atendimentos perto da hora atual. Os percursos marcam os próprios horários: o dia começa livre. */
export default async function freeToday() {
  const api = await request.newContext({ baseURL: "http://127.0.0.1:8013", extraHTTPHeaders: { Origin: "http://127.0.0.1:5177" } });
  const [email, password] = credentials.recepcao;
  const done = async (response: Awaited<ReturnType<typeof api.get>>) => {
    if (!response.ok()) throw new Error(`${response.url()}: ${response.status()} ${await response.text()}`);
    return response.json();
  };
  await done(await api.post("/api/auth/login", { data: { email, password } }));
  const day = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(new Date());
  const today: { id: number; version: number }[] = await done(await api.get("/api/clinic/appointments", {
    params: { starts_from: `${day}T00:00:00-03:00`, starts_until: `${day}T23:59:59-03:00` },
  }));
  for (const item of today) {
    await done(await api.post(`/api/clinic/appointments/${item.id}/transition`, {
      data: { action: "cancel", expected_version: item.version, reason_code: "other" },
    }));
  }
  await api.dispose();
}
