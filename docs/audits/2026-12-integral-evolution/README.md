# Evolução integral 2026-12

Auditoria e evolução da versão 1.1.0 (`c8e3679`) para a 1.2.0, feita por agente de IA a pedido do
mantenedor. Tudo usa dados sintéticos. **Um teste técnico aprovado não é validação clínica**, e nenhum
especialista em saúde revisou este trabalho.

## Conteúdo

- [Handoff](HANDOFF.md): resumo para quem chega agora, até a v1.2.1.
- [Registro de achados](FINDINGS_REGISTER.md): o que estava errado, a correção e o teste.
- [Pull requests e branches](PR_AND_BRANCH_TRIAGE.md): o que entrou, o que esperou e por quê.
- [Uso das ferramentas](DOGFOOD.md) e [manifesto das execuções](RUN_MANIFEST.json).
- [Experiência e acessibilidade](UX_ACCESSIBILITY.md).

Documentos vivos atualizados: [matriz de capacidades](../../product/capability-matrix.md),
[limitações](../../product/known-limitations.md), [riscos aceitos](../../security/accepted-risks.md),
[registro de perigos](../../security/clinical-safety-hazard-log.md),
[decisões de arquitetura](../../architecture/decisions.md),
[referências externas](../../benchmark/external-references-2026-12.md) e
[desempenho](../../performance/v1.2.0-http-benchmark.md).

## Verificações

Backend, interface e navegador foram testados no `5a6ef25`; depois dele só mudaram documentação, números
do site e a exceção da glibc, com um teste a mais no backend. As ferramentas, a cobertura e os
containers foram medidos em commits próximos, indicados no [manifesto](RUN_MANIFEST.json). A CI repete os mesmos passos no commit publicado.

| Verificação | 1.1.0 | 1.2.0 |
| --- | --- | --- |
| Backend, SQLite | 368 passaram, 5 pulados | 597 passaram, 10 pulados |
| Backend, PostgreSQL 17 | 370 passaram, 3 pulados | 607 passaram, 0 pulados |
| Cobertura do backend (mínimo 82% / 65%) | não medida | 86,7% / 71,8% (em `d450c93`) |
| Interface, testes de componente | 98 passaram | 139 passaram |
| Cobertura da interface: linhas / funções (mínimo 84% / 75%) | não medida | 85,3% / 78,5% |
| Navegador, com axe e comparação visual | 27 passaram, 2 pulados | 44 passaram, 2 pulados |
| Vulnerabilidades HIGH ou CRITICAL, Python e npm | 1 em Python | 0 |
| Vulnerabilidades HIGH ou CRITICAL, imagens | backend 7, interface 29 | backend 1, aceita até 2027-01-31 (EVO-20); interface 0 |
| Segredos no histórico novo (Gitleaks) | não medido | 0 em 40 commits |
| Containers: build, migração, saúde, queda e volta do banco | não executado | passou |
| Backup e restauração com a agenda | não executado | passou, com dados e travas iguais |
| Instalação a partir de um clone limpo | não executado | passou em Windows e Linux |

Pulados: no SQLite, os dez testes que exigem PostgreSQL, todos executados na rodada PostgreSQL. Nela, três
precisam de um banco já migrado e rodaram em separado. No navegador, dois testes de celular e movimento reduzido em projetos onde não se aplicam.

## Controles negativos

Cada proteção foi quebrada de propósito em uma cópia descartável. A verificação precisa falhar.

| Controle | O que foi quebrado | Resultado |
| --- | --- | --- |
| NC-01 | Vínculo com o paciente sempre aceito | Detectado |
| NC-02 | IA pode citar fonte inexistente | Detectado |
| NC-03 | Hash do registro da decisão não conferido | **Não detectado**; teste criado (EVO-21), repetido e detectado |
| NC-04 | Dose até o dobro do limite aceita | Detectado |
| NC-05 | Revisão grava a proposta inteira | Detectado |
| NC-06 | Alergia nunca bloqueia | Detectado |
| NC-07 | Sessão revogada continua válida | Detectado |
| NC-08 | Pedido repetido marca de novo | Detectado |
| NC-09 | Cobertura abaixo do mínimo | Detectado |
| NC-10 | Rota retirada do contrato da API | Detectado |
| NC-11 | Texto de tela vazio | **Não detectado**; checagem corrigida (EVO-22), repetida e detectada |
| NC-12 | Imagem alterada sem atualizar o manifesto | Detectado |

A mutação do cálculo de dose, com 39 defeitos, mostrou que o limite exato e a conta por peso não eram
testados diretamente. Com os testes novos, os 39 são detectados (EVO-25).

## Decisões

- Revisão de documento sem a lista de itens aceitos agora é erro 422. Antes significava aceitar tudo.
- Revisões antigas são refeitas só a partir do evento gravado. Sem evento, o documento sai do contexto.
- Contexto de paciente só vai para provedor local. Conteúdo público e sintético pode usar provedor externo.
- A agenda não escreve no prontuário (ADR 013), e o banco impede conflito (ADR 014).
- As exceções vencidas foram retiradas, não renovadas.
- O mantenedor aceitou a CVE da glibc até 2027-01-31, só para a versão exata do pacote.

## O que ficou de fora

- Validação clínica, epidemiológica, regulatória e teste de invasão independente.
- Leitor de tela real, teste com pessoas e outros navegadores.
- Lista oficial de medicamentos da Anvisa em lote, busca por vetores e OCR.
- DQD, Achilles e ATLAS; servidor FHIR, SMART App Launch e CDS Hooks.
- Avaliação de modelos de IA reais. Os testes usam respostas sintéticas.
- NEW-25 e PRE-07, descritos no registro de achados.
