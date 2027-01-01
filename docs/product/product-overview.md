# Visão do produto

O Prescripta é uma plataforma demonstrativa para clínicas, com dados sintéticos. Ela junta
[agenda](clinic-operations.md), prontuário por profissão, portal do paciente, financeiro e estoque a três áreas de estudo:

- **Segurança de medicamentos:** cinco perguntas sobre quem é o paciente, qual é o medicamento, qual a exposição informada,
  quais regras documentadas se aplicam e o que precisa de revisão humana.
- **Evidências:** fonte, trecho, versão, direitos de uso e vínculo auditável.
- **Pesquisa:** estudos sobre dados sintéticos, com saída agregada. Os métodos experimentais não sustentam conclusão causal.

A regra comum é: **LLMs propose. Deterministic systems calculate. Humans approve. Sources substantiate.**

## Em uma leitura

- As regras determinísticas decidem. O backend é a única autoridade de permissão e de risco; esconder um botão não
  substitui a permissão da API.
- A IA é opcional, propõe e explica. Contexto de paciente não vai para provedor externo.
- Dado ausente ou termo desconhecido impede um resultado favorável.
- PostgreSQL é o banco da stack. SQLite serve só para desenvolvimento local.
- Não há validação clínica, regulatória, epidemiológica ou institucional.

## Para quem

Quem avalia ou estuda arquitetura de saúde digital, ensino e prototipação com dados fictícios. Ele não serve para prescrição
real, diagnóstico, operação como dispositivo médico, integração hospitalar contratada nem curadoria completa de medicamentos.

O que existe, com limite e evidência de cada item, está na [matriz de capacidades](capability-matrix.md). O que falta está em
[limitações conhecidas](known-limitations.md) e no [roadmap](../ROADMAP.md).
