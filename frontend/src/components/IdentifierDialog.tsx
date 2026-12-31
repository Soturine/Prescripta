import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "../context/AuthContext";
import { createPatientIdentifier } from "../services/api";
import { fetchCountries, organizationErrorMessage } from "../services/organization";
import { translateCode } from "../utils/formatters";
import FormField from "./FormField";
import Modal from "./ui/Modal";

/** Documento do paciente. Os tipos vêm do país da organização e nenhum é obrigatório. */
export default function IdentifierDialog({ onClose, patientId }: { onClose: () => void; patientId: number }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const client = useQueryClient();
  const countries = useQuery({ queryKey: ["countries"], queryFn: fetchCountries, staleTime: Infinity });
  const types = countries.data?.items.find(({ country }) => country === user!.organization.country)?.identifiers ?? [];
  const [type, setType] = useState("");
  const [value, setValue] = useState("");
  const chosen = type || types[0] || "";
  const save = useMutation({
    mutationFn: () => createPatientIdentifier(patientId, { identifier_type: chosen, identifier_value: value.trim(), issuing_system: null, is_primary: false }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["patients", patientId] });
      onClose();
    },
  });
  return (
    <Modal description={t("identifiers.hint")} onClose={onClose} open title={t("identifiers.title")}>
      <form className="grid gap-4" onSubmit={(event: FormEvent) => { event.preventDefault(); save.mutate(); }}>
        <FormField label={t("identifiers.type")}>
          <select className="field" onChange={(event) => { save.reset(); setType(event.target.value); }} value={chosen}>
            {types.map((item) => <option key={item} value={item}>{translateCode("identifierTypes", item)}</option>)}
          </select>
        </FormField>
        <FormField label={t("identifiers.value")}>
          <input autoComplete="off" className="field" maxLength={160} minLength={2} onChange={(event) => { save.reset(); setValue(event.target.value); }} required value={value} />
        </FormField>
        {countries.isError || save.isError ? <p className="field-error" role="alert">{save.isError ? t("identifiers.refused") : organizationErrorMessage(countries.error)}</p> : null}
        <button className="btn-primary justify-self-end" disabled={save.isPending || !chosen} type="submit">{t(save.isPending ? "common.saving" : "identifiers.save")}</button>
      </form>
    </Modal>
  );
}
