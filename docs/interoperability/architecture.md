# Arquitetura de Interoperabilidade Clínica

A camada de portas e adaptadores fica em `backend/app/integrations`. Para conectar um sistema, comece por
[conectar outro sistema](connecting.md).

## Principios

- Adapters recebem dados externos e produzem registros internos pendentes.
- Portas definem contratos para paciente, medicamentos, alergias, condições, observacoes, prescricoes e documentos.
- Importação exige consentimento ou base legal aplicavel.
- Nenhum dado importado entra automaticamente no perfil definitivo.
- Aceite/rejeicao dependem de revisão humana e auditoria.
- Quem conecta outro sistema é uma pessoa, e ele nunca alcança mais do que ela (ADR 047).

## Estrutura

- `ports/`: contratos com `Protocol`.
- `adapters/fhir`: importação de pacote, saída em FHIR R4 e tradução do CDS Hooks.
- `adapters/json`: payload generico simples.
- `adapters/csv`: CSV de medicamentos/condições simples.
- `adapters/mock`: fonte hospitalar simulada.
- `mapping/`: mapeamento FHIR, interno e terminologico.
- `services/smart_launch.py`: busca em outro prontuário, só para teste.
- `services/`: consentimento, auditoria, matching, deduplicacao e orquestracao.

## Limites

Sem scraping de hospitais, sem credenciais de portais, sem RNDS, TISS, HL7 v2 ou DICOM.
