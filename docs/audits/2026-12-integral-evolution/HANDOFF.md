# Handoff do Prescripta: da v1.1.0 à v1.2.1

Este texto resume o que mudou no projeto, por que mudou, como foi verificado e o que continua aberto. Foi escrito pelo agente de IA que fez o trabalho (Claude), a pedido do mantenedor, com números conferidos no Git em 2026-12-30.

## 1. Contexto mínimo

O Prescripta é um projeto **educacional** que confere prescrições fictícias, mostra a regra usada e avisa quando falta informação. Usa FastAPI, SQLAlchemy e PostgreSQL (SQLite no uso local) no backend, e React com TypeScript na interface.

Regras que não podem ser quebradas:

- Só dados sintéticos. Não emite receita válida e não serve para tratar pacientes.
- Regras determinísticas decidem. A IA extrai, explica e resume, mas nunca muda risco, dose, bloqueio ou resultado.
- A autorização fica no backend. A interface não contém regra clínica.
- Teste técnico aprovado não é validação clínica. Nenhum profissional de saúde revisou este trabalho.

Links: [repositório](https://github.com/Soturine/Prescripta), [site](https://soturine.github.io/Prescripta/), [registro completo da auditoria](https://github.com/Soturine/Prescripta/tree/main/docs/audits/2026-12-integral-evolution).

## 2. Estado em 2026-12-30

| Item | Estado |
| --- | --- |
| Último código no `main` | `9125c02`, com CI, Security e Container aprovados; depois dele entrou este documento |
| Última release | v1.2.1 (`014a0c1`) |
| Release anterior | v1.2.0 (`0d28c3c`), que concentra quase toda a mudança de código |
| Fora de release | Só o PR #100 (`@hookform/resolvers` 7), já no `main` |
| PRs abertos | Nenhum |

## 3. O que são as 63 mil linhas

O número é real, mas engana. Entre a v1.1.0 e a v1.2.0 foram **63.189 linhas adicionadas e 4.810 removidas, em 398 arquivos**. Dessas, 39.253 são um único arquivo gerado: a cópia do contrato da API (OpenAPI), guardada a cada versão para detectar quebra de compatibilidade.

| Tipo | Adicionadas | Removidas |
| --- | ---: | ---: |
| Contrato OpenAPI (gerado) | 39.253 | 0 |
| Arquivos de versões travadas (gerado) | 737 | 653 |
| Código do backend e migrações | 6.086 | 991 |
| Código e estilos da interface | 5.410 | 1.994 |
| Testes | 4.126 | 125 |
| Textos em português e inglês | 3.084 | 176 |
| Documentação | 1.720 | 408 |
| Scripts, CI e containers | 1.298 | 379 |
| Manifestos, site e outros | 1.475 | 84 |
| **Total** | **63.189** | **4.810** |

O tamanho mais honesto da v1.2.0 é cerca de **11,5 mil linhas de código de aplicação e 4,1 mil de testes**.

A v1.2.1 somou 40.819 linhas, e 39.253 são de novo a cópia do contrato, igual à anterior exceto pelo número da versão. Da v1.1.0 até o `9125c02` são 103.378 adicionadas e 6.216 removidas.

## 4. O que era mais grave e foi corrigido

Todos foram reproduzidos no código antes da correção e têm teste. Os códigos são do registro de achados.

1. **Alergia que não bloqueava (EVO-03 e EVO-04, críticos).** Uma alergia registrada por marca, sal, sinônimo ou em inglês não encontrava o medicamento prescrito. Agora os nomes são resolvidos no paciente e no produto, e nome desconhecido impede resultado favorável. Código: `clinical_terms.py`.
2. **Revisão que aceitava tudo (RE-A02).** Aprovar um documento sem selecionar nada aceitava todos os itens, e texto pendente ou rejeitado chegava à IA e aos relatórios. Agora só vale o que uma pessoa aceitou. A API responde 422 se a lista não vier.
3. **Contexto de paciente enviado a IA externa (RE-A03).** Acontecia em extração, explicação, relatório e protocolo. Agora o gateway exige a classificação do dado e recusa antes da rede. Contexto de paciente só vai para provedor local.
4. **Leitura entre instituições (EVO-07).** Protocolos, importações, relatórios, auditoria e painel vazavam entre instituições. Um teste agora chama todas as operações da API.
5. **Leitura errada de documentos (EVO-01 e EVO-05).** "Alergia: dipirona" virava também medicamento em uso, a negação era ignorada e uma reação com data virava histórico.
6. **Bloqueio de login contornável (EVO-08).** Tentativas em paralelo passavam do limite. O bloqueio ficou atômico.
7. **Decisão adulterada no banco (EVO-21).** A explicação lia o registro sem conferir o hash. Agora recusa com 409.
8. **Relatório emitido só por abrir (EVO-09).** Uma leitura criava registro e podia chamar o modelo. Emitir agora é um POST explícito e auditado.

## 5. O que foi acrescentado

- **Agenda e atendimento:** marcação, remarcação, chegada, falta, lista de espera, bloqueios e lembretes simulados. O PostgreSQL impede dupla reserva com restrições de exclusão; no SQLite, as escritas entram em fila. São 12 tabelas novas. A agenda não escreve no prontuário, e financeiro, convênio e telemedicina ficaram fora de propósito.
- **Documentos em PDF e texto:** leitura por regras, sem IA, com página e trecho de cada item e revisão item a item. O PDF é lido em processo separado, com limites. Não há OCR.
- **Segurança da conta:** segundo fator completo, códigos de recuperação de uso único e encerramento de outras sessões.
- **Interface:** tema escuro, português e inglês completos, linguagem simples e todas as páginas sem rolagem horizontal a 320 px. O formulário de prescrição começa vazio, sem sugerir dose.
- **Operação:** `/ready` verifica banco e migrações, e um único comando de instalação atende Windows, Linux e macOS.
- **Desempenho:** a lista de relatórios caiu de 1.506 para 3 consultas e de 2.959 para 34 ms (mediana, 500 relatórios, um cliente, medição local).
- **Apresentação:** site público, README em dois idiomas com logotipo, GIF de 22 s e telas legíveis no celular.

A API passou de 201 para 248 operações. São três migrações novas: `d23c4e5f6071`, `e34d5f607182` e `f45e60718293`.

## 6. O que mudou na v1.2.1

Não houve mudança em regra clínica, API ou banco. A versão trouxe o README novo e a atualização das ferramentas: Node 26 LTS, Vite 8, TypeScript 6.0, Vitest 5, i18next 27, FastAPI 0.169 e `cryptography` 51. Senhas e segredos do segundo fator gravados na versão anterior continuam abrindo, com teste nos dois sentidos.

## 7. Verificação

| Verificação | v1.1.0 | v1.2.1 |
| --- | --- | --- |
| Backend em PostgreSQL | 370 passaram, 3 pulados | 608 passaram |
| Backend em SQLite | 368 passaram, 5 pulados | 598 passaram, 10 pulados (exigem PostgreSQL) |
| Testes de componente da interface | 98 | 139 |
| Testes de navegador, com acessibilidade automática | 27 passaram, 2 pulados | 44 passaram, 2 pulados (não se aplicam) |

Cobertura do backend medida na preparação da v1.2.0: 86,7% das linhas e 71,8% dos desvios. Na interface, na v1.2.1: 85,6% das linhas e 78,5% das funções.

**Controles negativos:** 12 proteções foram quebradas de propósito em cópia descartável. Os testes perceberam 10. As duas falhas viraram correção (EVO-21 e EVO-22), e a repetição detectou as duas.

As duas releases saíram com CI, Security, Container e Qualification aprovados no mesmo commit. O script `release_preflight.py` não foi executado por inteiro na máquina local; as suítes completas rodaram na CI.

## 8. Dogfood das ferramentas Soturine

Dogfood aqui é usar as ferramentas do próprio mantenedor neste projeto real.

| Ferramenta | Uso | O que rendeu |
| --- | --- | --- |
| Assertiva 1.10.0 | Rodou os testes e a cobertura do backend e da interface, e a mutação do cálculo de dose | Apontou rotas sem teste, um teste quebrado e limites de dose que nenhum teste conferia |
| Derivanta Engine 0.1.0 | Leitura estática do código e da CI | Levou à remoção de 14 definições sem uso e à correção de 3 envios de evidência que não falhavam |
| Derivanta (framework) | Método aplicado pelo agente, não executado por programa | Orientou os controles negativos |
| VozNativa, product-backlog-designer, functional-test-designer e functional-test-executor | **Não foram usadas** | Não havia uso que ajudasse nesta tarefa |

**Mutação do cálculo de dose:** foram 39 defeitos artificiais. Na primeira rodada os testes escolhidos detectaram 13; na segunda, 38. O último foi fechado e conferido à mão, sem nova rodada da ferramenta. A regra estava certa, mas um erro na conta por peso poderia passar.

**Defeito corrigido na própria ferramenta:** a Assertiva listava como nunca testada uma rota chamada com chave entre aspas, como `f"/orders/{order['id']}/pay"`. A correção é o [PR #112](https://github.com/Soturine/Assertiva/pull/112), já integrado. No Prescripta, a lista caiu de 107 para 89 rotas.

**Limites observados:**

- A Assertiva não executa Playwright, que rodou direto.
- A Assertiva parou no limite de 900 s em máquina ocupada. Marcou BLOCKED, sem dar por aprovado.
- O Engine ainda acusa itens usados só em teste e módulos que só reexportam.
- As 74 funções complexas e 95 trechos parecidos que o Engine apontou são sinais a avaliar, não defeitos confirmados.

## 9. O que continua aberto

**Com prazo**

- A CVE-2026-146838, na glibc da imagem do backend, não tem pacote corrigido no Debian 13. Os dois conversores que chegam ao código vulnerável foram removidos, mas o pacote segue vulnerável. O mantenedor aceitou o risco **até 2027-01-31**, sem renovação automática. Depois disso, o gate volta a falhar.

**Dívida técnica**

- O motor de risco ainda calcula campos que o orquestrador recompõe (NEW-25, ADR 012).
- Há funções grandes e complexas (PRE-07). O maior arquivo novo é `clinic_service.py`, com 1.042 linhas.
- O isolamento entre instituições é feito na aplicação, sem Row-Level Security no banco (ADR 019).
- A lista de relatórios não tem paginação, e não houve teste de carga com muitos clientes.
- Cada release acrescenta cerca de 39 mil linhas de contrato OpenAPI ao repositório.
- TypeScript 7 espera suporte do `typescript-eslint`.

**Depende de pessoas ou serviços externos**

- Revisão clínica, inclusive do efeito da idade no risco (ADR 010), e avaliação regulatória.
- Teste de invasão independente, leitor de tela real e teste com usuários.
- Avaliação com modelos de IA reais. Os testes usam respostas sintéticas.
- Lista oficial da Anvisa em lote, OCR, servidor FHIR e validação OMOP com DQD, Achilles e ATLAS.

## 10. Onde uma segunda opinião ajuda mais

1. `backend/app/services/clinical_terms.py`: há nomes de substância que ainda escapam ou que casam por engano?
2. `backend/app/services/clinical_text_extraction.py`: quais frases comuns em português quebram a leitura por regras?
3. ADR 010: a elevação do risco por idade, com teto "alto", faz sentido? A resposta final precisa de especialista.
4. ADR 019: em que ponto vale adotar Row-Level Security?
5. Contrato OpenAPI: vale guardar só a última versão no repositório e publicar as antigas como anexo de release?

Ao analisar, separe o que foi executado do que foi apenas lido, e não trate teste aprovado como prova de segurança clínica.
