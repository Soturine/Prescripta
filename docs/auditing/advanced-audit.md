# Auditoria

A tela `/audit` filtra eventos, abre o detalhe com [linha do tempo](decision-timeline.md) e evidências e exporta JSON, CSV e
PDF. A exportação é ela mesma auditada.

Filtros: usuário, perfil, paciente, medicamento, princípio ativo, tipo de evento, risco, status, severidade, provedor e modelo
de IA, fallback, fonte, jurisdição, período e texto livre.

## Exemplos de eventos

| Assunto | Ações |
| --- | --- |
| Prescrição | `prescription.alert_fired` |
| Relatório e exportação | `report.generated`, `report.pdf_downloaded`, `export.json`, `export.csv` |
| Orientação de medicamento | `medication_counseling.generate`, `medication_counseling.review` |
| Perfil funcional | `patient.functional_profile.update` |
| Reconciliação | `clinical_reconciliation.item.accepted`, `clinical_reconciliation.item.rejected` |

Evento não guarda senha, chave, código de acesso nem conteúdo de registro restrito. Quem vê e exporta a auditoria está na
[matriz de autorização](../security/authorization-matrix.csv).
