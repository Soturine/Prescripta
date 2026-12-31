import { describe, expect, it } from "vitest";

import type { FormFieldDefinition, RecordForm } from "../types/record";
import { contentToSend, emptyField, newKey, optionsFrom, shownFields, tidyRules } from "./recordForm";

const field = (key: string, change: Partial<FormFieldDefinition> = {}): FormFieldDefinition => ({ ...emptyField(key, key), ...change });
const formOf = (...fields: FormFieldDefinition[]): RecordForm => ({ sections: [{ key: "s", title: "S", fields }] });

const pain = field("dor", { type: "yes_no" });
const place = field("local", { type: "choice", options: [{ value: "joelho", label: "Joelho" }, { value: "ombro", label: "Ombro" }], show_if: { field: "dor", is_any_of: [true] } });
const side = field("lado", { show_if: { field: "local", is_any_of: ["joelho"] } });

describe("campos condicionais", () => {
  it("esconde o campo e tudo o que depende dele", () => {
    const form = formOf(pain, place, side);
    expect([...shownFields(form, { dor: true, local: "joelho" })]).toEqual(["dor", "local", "lado"]);
    expect([...shownFields(form, { dor: false, local: "joelho" })]).toEqual(["dor"]);
    // Sem resposta não é "não".
    expect([...shownFields(formOf(pain, field("motivo", { show_if: { field: "dor", is_any_of: [false] } })), {})]).toEqual(["dor"]);
  });

  it("não envia vazio, resposta escondida nem motivo de ausência onde há resposta", () => {
    expect(contentToSend(formOf(pain, place, side), { dor: false, local: "ombro", lado: " " }, { dor: "unknown", local: "declined" }))
      .toEqual({ answers: { dor: false }, absences: {} });
    expect(contentToSend(formOf(pain), {}, { dor: "declined" })).toEqual({ answers: {}, absences: { dor: "declined" } });
  });
});

describe("edição do modelo", () => {
  it("solta a condição quando a pergunta de origem some, desce ou perde a opção", () => {
    expect(tidyRules(formOf(pain, place, side))).toEqual(formOf(pain, place, side));
    expect(tidyRules(formOf(place, side)).sections[0].fields.map((item) => item.show_if)).toEqual([null, side.show_if]);
    expect(tidyRules(formOf(place, pain)).sections[0].fields[0].show_if).toBeNull();
    const shorter = { ...place, options: [place.options[1]] };
    expect(tidyRules(formOf(pain, shorter, side)).sections[0].fields[2].show_if).toBeNull();
    expect(tidyRules(formOf(field("dor"), place)).sections[0].fields[1].show_if).toBeNull();
  });

  it("mantém a chave da opção que só mudou de nome", () => {
    expect(optionsFrom("Joelhos\nOmbro", place.options)).toEqual([{ value: "joelho", label: "Joelhos" }, { value: "ombro", label: "Ombro" }]);
    expect(optionsFrom("Ombro\nJoelho", place.options).map((item) => item.value)).toEqual(["ombro", "joelho"]);
    expect(optionsFrom("Joelho\n\n Ombro \nOmbro\nMão", place.options).map((item) => item.value)).toEqual(["joelho", "ombro", "mao"]);
  });

  it("cria chave única e legível", () => {
    expect(newKey("Dor à noite?", [])).toBe("dor_a_noite");
    expect(newKey("Dor", ["dor", "dor_2"])).toBe("dor_3");
    expect(newKey("???", [])).toBe("campo");
  });
});
