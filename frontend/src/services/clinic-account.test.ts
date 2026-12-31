import { AxiosError, type AxiosResponse } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Appointment } from "../types/clinic";
import * as account from "./account";
import { api } from "./api";
import * as clinic from "./clinic";
import * as session from "./session";

const appointment = { id: 5, version: 3 } as Appointment;
const failure = (status: number, detail?: unknown) =>
  new AxiosError(String(status), undefined, undefined, undefined, { status, data: { detail } } as AxiosResponse);

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(api, "get").mockResolvedValue({ data: "resposta" });
  vi.spyOn(api, "post").mockResolvedValue({ data: { recovery_codes: ["a"] } });
  vi.spyOn(api, "delete").mockResolvedValue({ data: null });
});

describe("contrato da agenda", () => {
  it("envia a versão lida, para o servidor recusar alteração antiga", async () => {
    await clinic.transitionAppointment(appointment, "check_in");
    await clinic.transitionAppointment(appointment, "cancel", "other");
    await clinic.startEncounter(appointment);
    await clinic.finishEncounter(9, { follow_up_days: null, keep_access_days: 30 });
    expect(vi.mocked(api.post).mock.calls).toEqual([
      ["/clinic/appointments/5/transition", { action: "check_in", expected_version: 3, reason_code: null }],
      ["/clinic/appointments/5/transition", { action: "cancel", expected_version: 3, reason_code: "other" }],
      ["/clinic/appointments/5/encounter", null, { params: { expected_version: 3 } }],
      ["/clinic/encounters/9/finish", { follow_up_days: null, keep_access_days: 30 }],
    ]);
  });

  it("leva a chave de idempotência no cabeçalho e o convite só no corpo", async () => {
    const booking = { patient_id: 1 } as Parameters<typeof clinic.bookAppointment>[0];
    await clinic.bookAppointment(booking, "chave-1");
    await clinic.fetchInviteSlots("segredo", "2027-01-05");
    await clinic.requestInviteSlot("segredo", "2027-01-05T12:00:00Z");
    const calls = vi.mocked(api.post).mock.calls;
    expect(calls[0]).toEqual(["/clinic/appointments", booking, { headers: { "Idempotency-Key": "chave-1" } }]);
    expect(calls.slice(1).every(([url]) => !url.includes("segredo"))).toBe(true);
    expect(calls[1][1]).toEqual({ token: "segredo", date_from: "2027-01-05" });
  });

  it("consulta e cadastra nos recursos da unidade", async () => {
    await clinic.fetchClinicSetup();
    await clinic.searchDirectory("ana");
    await clinic.fetchAppointmentEvents(5);
    await clinic.fetchWaitlist();
    await clinic.leaveWaitlist(4);
    await clinic.createSetupItem("blocks", { kind: "holiday" });
    await clinic.removeSetupItem("services", 2);
    await clinic.dispatchReminders();
    expect(vi.mocked(api.get).mock.calls.map(([url]) => url)).toEqual([
      "/clinic/setup", "/clinic/patients", "/clinic/appointments/5/events", "/clinic/waitlist",
    ]);
    expect(vi.mocked(api.delete).mock.calls.map(([url]) => url)).toEqual(["/clinic/waitlist/4", "/clinic/services/2"]);
    expect(vi.mocked(api.post).mock.calls.map(([url]) => url)).toEqual(["/clinic/blocks", "/clinic/reminders/dispatch"]);
  });

  it("traduz o código do servidor e nunca mostra o texto bruto", () => {
    expect(clinic.clinicErrorMessage(failure(409, { code: "practitioner_busy" }))).toMatch(/profissional já está ocupado/);
    expect(clinic.clinicErrorMessage(failure(409, { code: "codigo_novo" }))).toMatch(/Verifique a conexão/);
    expect(clinic.clinicErrorMessage(failure(429))).not.toBe(clinic.clinicErrorMessage(new Error("x")));
    expect(clinic.isConflict(failure(409))).toBe(true);
    expect(clinic.isConflict(failure(500))).toBe(false);
  });
});

describe("contrato da conta", () => {
  it("troca a sessão depois de mudar o segundo fator ou encerrar outras sessões", async () => {
    const rotate = vi.spyOn(session, "rotateSession");
    await account.fetchMfaStatus();
    await account.startMfaEnrollment("senha");
    await account.renewRecoveryCodes("senha", "123456");
    await account.resetUserMfa(8);
    expect(rotate).not.toHaveBeenCalled();
    expect(await account.confirmMfaEnrollment("123456")).toEqual(["a"]);
    await account.disableMfa("senha", "123456");
    await account.endOtherSessions();
    expect(rotate).toHaveBeenCalledTimes(3);
    expect(vi.mocked(api.post).mock.calls.map(([url]) => url)).toEqual([
      "/auth/mfa/enrollment", "/auth/mfa/recovery-codes", "/users/8/mfa/reset",
      "/auth/mfa/enrollment/confirm", "/auth/mfa/disable", "/auth/sessions/end-others",
    ]);
  });

  it("reduz qualquer falha de login a um código conhecido", () => {
    expect(account.authErrorCode(failure(429, { code: "outro" }))).toBe("locked");
    expect(account.authErrorCode(failure(401, { code: "mfa_required" }))).toBe("mfa_required");
    expect(account.authErrorCode(failure(500, "erro interno"))).toBe("unknown");
    expect(account.authErrorCode(new Error("rede"))).toBe("unknown");
  });
});
