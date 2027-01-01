# Guia para TI e integrações

O frontend React consome uma API FastAPI. Serviços concentram regras, Pydantic valida contratos e SQLAlchemy persiste dados.
PostgreSQL é o banco da stack em containers; SQLite serve só ao ambiente local.

## Instalar e operar

- Esquema: uma migração Alembic cria o banco, e as próximas partem dela. `python -m app.cli.database` migra e prepara o
  usuário comum que a API usa.
- Segredos ficam no servidor, nas variáveis de ambiente ou cifrados no banco, nunca em resposta, log ou `localStorage`. Veja
  [configuração de IA e serviços externos](../ai/provider-configuration.md).
- Implantação, cópia, restauração e incidentes estão em [operação](../operations/README.md).

## Conectar outro sistema

| Caminho | Para quê |
| --- | --- |
| [Conexões, FHIR, CDS Hooks e avisos](../interoperability/connecting.md) | outro sistema lê, propõe dados ou pede a checagem em nome de uma pessoa |
| [Pacotes e extensões](../interoperability/extending.md) | formulários prontos e sistemas à parte que usam a API |
| [Contratos de importação](../integration/adapter-contracts.md) | trazer um `Bundle` FHIR com consentimento e revisão por item |

O que chega de fora entra como proposta. Uma pessoa aceita ou rejeita cada item antes de ele virar dado do paciente.

## Limites

Não há conexão com hospital real, scraping de portais, certificação FHIR nem validação de CRM ou RQE. Uma fonte nova exige
API oficial, contrato, consentimento, retenção definida e avaliação de LGPD.

Veja também o [contrato da API](../api/README.md), a [matriz de capacidades](../product/capability-matrix.md) e o
[desempenho medido](../performance/http-benchmark.md).
