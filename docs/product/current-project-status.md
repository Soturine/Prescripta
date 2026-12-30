# Estado atual do projeto

O Prescripta é uma demonstração educacional de segurança de medicamentos, com agenda, evidência e
pesquisa sobre dados sintéticos. O código está na versão indicada em
[`VERSION`](../../VERSION); as versões publicadas estão no [índice de releases](../releases/README.md).

O que existe, com limite e evidência de cada item, está na
[matriz de capacidades](capability-matrix.md). O que falta está em
[limitações conhecidas](known-limitations.md) e no [roadmap](../ROADMAP.md).

## Em uma leitura

- As regras determinísticas decidem. O backend é a única autoridade de permissão e de risco.
- A IA é opcional, propõe e explica. Contexto de paciente não vai para provedor externo.
- Dado ausente ou termo desconhecido impede um resultado favorável.
- PostgreSQL é o banco da stack. SQLite serve só para desenvolvimento local.
- Não há validação clínica, regulatória, epidemiológica ou institucional.
