import type { AxiosAdapter } from "axios";
import { AxiosError } from "axios";
import { afterEach, describe, expect, it, vi } from "vitest";

import { api } from "./api";
import { queryClient, startSessionEpoch } from "./session";

const original = api.defaults.adapter;
const expired = vi.fn();

/** Servidor que responde 401 quando mandado, para controlar a ordem de chegada. */
function pending401() {
  let answer: () => void = () => undefined;
  const adapter: AxiosAdapter = (config) =>
    new Promise((_, reject) => {
      answer = () => reject(new AxiosError("401", undefined, config, undefined, { status: 401, data: {}, config } as never));
    });
  api.defaults.adapter = adapter;
  return () => answer();
}

afterEach(() => {
  api.defaults.adapter = original;
  window.removeEventListener("prescripta:auth-expired", expired);
  expired.mockClear();
});

describe("época da sessão", () => {
  it("401 da sessão atual encerra; 401 atrasado da anterior não", async () => {
    window.addEventListener("prescripta:auth-expired", expired);
    let answer = pending401();
    const late = api.get("/patients");
    await vi.waitFor(() => expect(answer).toBeDefined());
    await Promise.resolve();
    startSessionEpoch();
    await new Promise((resolve) => setTimeout(resolve));
    answer();
    await expect(late).rejects.toBeInstanceOf(AxiosError);
    expect(expired).not.toHaveBeenCalled();

    answer = pending401();
    const current = api.get("/patients");
    await new Promise((resolve) => setTimeout(resolve));
    answer();
    await expect(current).rejects.toBeInstanceOf(AxiosError);
    expect(expired).toHaveBeenCalledTimes(1);
  });

  it("senha errada no login não é sessão expirada", async () => {
    window.addEventListener("prescripta:auth-expired", expired);
    const answer = pending401();
    const attempt = api.post("/auth/login", {});
    await new Promise((resolve) => setTimeout(resolve));
    answer();
    await expect(attempt).rejects.toBeInstanceOf(AxiosError);
    expect(expired).not.toHaveBeenCalled();
  });

  it("dados de uma conta não ficam em memória para a seguinte", () => {
    queryClient.setQueryData(["patients"], [{ name: "Paciente sintético" }]);
    startSessionEpoch();
    expect(queryClient.getQueryData(["patients"])).toBeUndefined();
  });
});
