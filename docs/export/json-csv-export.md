# Exportação JSON e CSV

Exportações são estruturadas e auditadas.

| Rota | Capacidade |
| --- | --- |
| `GET /api/exports/prescriptions/{audit_id}.json` ou `.csv` | `report.read` |
| `GET /api/exports/imports/{import_id}.json` ou `.csv` | `report.read` |
| `GET /api/exports/reports/{report_id}.json` | `report.read` |
| `GET /api/exports/audit-events.json` ou `.csv` | `audit.read` |

- O JSON inclui `export_type`, `export_version`, `generated_at` e `data`.
- O CSV tem cabeçalho e achata objetos quando necessário.
- Prescrição e importação aceitam `anonymized=true`, com os limites descritos em
  [privacidade dos relatórios](../security/report-anonymization.md).
- Chaves, tokens e segredos não são exportados.

A exportação completa de uma organização é outro recurso, descrito em [operar organizações](../operations/organizations.md).
