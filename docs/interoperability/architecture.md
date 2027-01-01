# Arquitetura de interoperabilidade

O código fica em `backend/app/integrations`. Para conectar um sistema, comece por [conectar outro sistema](connecting.md).

## Estrutura

- `adapters/fhir`: importação de `Bundle`, saída em FHIR R4 e tradução do CDS Hooks.
- `adapters/json` e `adapters/csv`: importações simples.
- `mapping/`: mapeamento FHIR, interno e terminológico.
- `services/`: consentimento, auditoria, deduplicação, reconciliação e busca em outro prontuário por SMART, só para teste.

## Princípios

- Dado externo vira registro pendente. Nada entra sozinho no cadastro do paciente.
- Importar exige consentimento ou base legal declarada.
- Aceite e rejeição são humanos e auditados.
- Quem conecta outro sistema é uma pessoa, e ele nunca alcança mais do que ela (ADR 047).

## Limites

Sem scraping de hospitais, sem credenciais de portais, sem RNDS, TISS, HL7 v2 ou DICOM.

## Documentos

- [Conectar outro sistema](connecting.md): conexões, leitura FHIR, CDS Hooks, avisos e SMART.
- [Pacotes e extensões](extending.md).
- [Contratos de importação](../integration/adapter-contracts.md) e [exemplos](../integration/sample-payloads.md).
- [Mapeamento FHIR](fhir-mapping.md) e [reconciliação](clinical-reconciliation.md).
- [API interna da checagem](cds-api.md).
- [Terminologia e OMOP](../architecture/terminology-and-omop.md).
