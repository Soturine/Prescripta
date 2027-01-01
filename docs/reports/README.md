# Relatórios

O motor de relatórios fica em `backend/app/reports`.

| Relatório | Rota |
| --- | --- |
| [Técnico de prescrição](prescription-technical-report.md) | `/api/reports/prescriptions/{audit_id}/pdf` |
| [Orientações ao paciente](patient-guidance-report.md) | `/api/reports/prescriptions/{audit_id}/patient-guidance.pdf` |
| [Reconciliação clínica](reconciliation-report.md) | `/api/reports/imports/{import_id}/reconciliation.pdf` |
| [Auditoria](audit-report.md) | `/api/reports/audit-events/pdf` |
| [Protocolo rápido](../protocols/emergency-protocols-architecture.md) | `/api/reports/protocol-runs/{run_id}/pdf` |

`GET` mostra o conteúdo sem IA e sem gravar. `POST` na mesma rota emite: compõe a narrativa quando permitido e grava hash, autoria e
metadados. Repetir o `POST` sobre o mesmo conteúdo devolve a emissão já feita.

## Modos

- `complete_internal`: interno e completo, conforme a permissão.
- `anonymized`: [sem identificadores diretos](../security/report-anonymization.md).
- `patient_friendly`: linguagem simples para o paciente.
- `technical_audit`: hash, fonte, regra e linha do tempo.

## Fluxo

1. O motor determinístico já decidiu.
2. O [`ReportEvidenceBundle`](report-evidence-bundle.md) reúne os dados mínimos e recebe um hash.
3. Na emissão, o [`AIReportComposer`](ai-report-composer.md) tenta a narrativa; se não puder, usa o texto local.
4. O resultado sai em prévia, PDF ou [JSON e CSV](../export/json-csv-export.md).

A tela **Relatórios** mostra modelo, versão, uso de IA e hashes de cada emissão, com linha do tempo e evidências quando o alvo é uma
checagem. Nenhum relatório traz chave, segredo ou token.
