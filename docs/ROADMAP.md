# Roadmap técnico e de produto

O roadmap descreve direção, não compromisso clínico ou regulatório. Mesmo a v1.0.0 continuará
demonstrativa enquanto não existir validação independente.

## v0.8.8 — Foundation for Evidence Intelligence, Research & RWE

- fechamento dos workflows profissionais de enfermagem e farmácia;
- faixa usual de dose dimensional e transações centralizadas;
- fundações versionadas de Research, Evidence, Data Quality e AI Task Router;
- vertical slice de coorte determinística com attrition, snapshot e provenance;
- hardening de dependências, advisories e supply chain.

## v0.8.9 — Quality Ratchet, Containers, Healthtech UX, i18n e User Guidance

- cobertura independente mais alta e testes adversariais para IA, Research, Farmácia e escopo clínico;
- imagens reprodutíveis, Compose com PostgreSQL/migração e hardening sem root;
- scan e SBOM de imagens, política de install scripts e provenance de release;
- shell healthtech e workspaces de decisão, farmácia, evidência, pesquisa, paciente e auditoria;
- PT-BR/EN-US com equivalência de status e valores canônicos preservados;
- guia do usuário por rota, ajuda contextual e screenshots atuais.

## v0.9.0 — Research & RWE MVP

- entregue: Study Workspace completo e Cohort Builder visual sobre DSL v2;
- entregue: attrition, Patient Journey sintética fail-closed e Population Analytics;
- entregue: epidemiologia descritiva, small-cell suppression e Data Quality dashboard;
- entregue: Analysis Plan, Research Package aggregate-only e Research Copilot v1 proposal-only.

## v0.9.1 — Terminology & OMOP

- serviço terminológico e revisão de mappings;
- metadados ICD/CID, SNOMED CT, LOINC, RxNorm e ATC conforme licenças;
- adapter OMOP para Person, Visit, Condition, Drug Exposure, Measurement, Procedure e Observation;
- lineage de ETL, matriz de compatibilidade e exports OHDSI-ready somente onde verdadeiros.

## v0.9.2 — Research Copilot v2, Medication Safety RWE e Comparative Analytics

- entregue: ponte auditada Medication Safety → draft de estudo e Signal Explorer sintético;
- entregue: coortes exposed/comparator, Table 1, missingness, SMD, medidas comparativas,
  pessoa-tempo e incidência com denominadores explícitos;
- entregue como experimental: PSM/IPTW com diagnósticos, abstention e sem conclusão causal;
- entregue: Copilot v2 proposal-only, extração/síntese grounded e evals adversariais;
- entregue como piloto default-off: NL→SQL por AST sobre view agregada e execução humana.

## v0.9.3 — Advanced Research Methods, Agentic Evidence & Security Hardening

- entregue: referência numérica independente, sensitivity grids e diagnósticos de PSM/IPTW;
- entregue: planner PostgreSQL autoritativo e transação read-only para NL→SQL default-off;
- entregue: aquisição de metadados PubMed/Crossref/OpenAlex com rights e provenance;
- entregue: workflows agentes limitados com allowlist, budgets e checkpoint humano;
- entregue: hardening CodeQL, CDP e governança de histórico/tags.

## v0.10.0 — Interoperability, Operations & Stabilization

- entregue: Agent Runtime v2 server-authoritative e autorização capability + object scope;
- entregue: subset FHIR R4 JSON delimitado, lineage FHIR/CSV/OMOP e reconciliação humana;
- entregue: observabilidade segura, benchmarks limitados e decisão de não adotar fila assíncrona;
- entregue: migration v0.9.3→v0.10.0, backup→restore PostgreSQL e Qualification exact-SHA;
- entregue: snapshot OpenAPI canônico, policy explícita de quebras e release build-once;
- permanece externo: validação FHIR oficial, DQD/Achilles/ATLAS, pentest e validação clínica.

## v1.0.0 — Stable Demonstrative Platform

- entregue: freeze funcional, frontend final, contratos e documentação da plataforma demonstrativa;
- entregue: CI, Security, Container e Qualification no mesmo SHA, com release provenance e SBOMs;
- entregue: demos sintéticas, galeria evergreen, PT-BR/EN-US e fluxos acessíveis por perfil;
- permanece externo: validações clínica, regulatória, epidemiológica, institucional e de conformance.

## v1.1.0 — Correções da auditoria

- entregue: composição única do risco por idade, alternativas como candidatas, sessão revogável e
  autorização correta no PostgreSQL.

## v1.2.0 — Do agendamento à decisão

- entregue: agenda e atendimento com garantia de reserva no banco e perfil de recepção;
- entregue: laudos em PDF com proposta por trecho e revisão por item;
- entregue: nomes de substâncias resolvidos no paciente e no produto;
- entregue: segundo fator, encerramento de sessões e isolamento por instituição testado em toda a API;
- entregue: interface nova, tema escuro e inglês completo.

## v1.2.1 — README claro e ferramentas atuais

- entregue: logotipo e README legível no celular, com explicação para quem não é da área;
- entregue: Node 26 LTS e dependências atualizadas, sem mudança em regra clínica, API ou banco.

## v1.3.0 — Consolidação

- entregue: "não informado" separado de "não" em regras, relatórios, documentos, importação e telas;
- entregue: matriz de autorização gerada e testada, e segunda barreira entre instituições no PostgreSQL;
- entregue: IA que descarta resposta cortada ou com número sem apoio;
- entregue: importador da lista DCB e um único contrato de API no Git;
- entregue: listas paginadas e leitura mais rápida de documentos longos.

## v1.3.1 — Demonstração no navegador

- entregue: demonstração pública que roda a interface e a API do projeto em uma aba, sem servidor;
- entregue: importador que lê a planilha da DCB como a Anvisa a publica.

## v1.4.0 — Várias clínicas na mesma instalação

- entregue: organização, pessoa e vínculo separados, convites e troca de organização;
- entregue: módulos e limites por organização, conferidos na API;
- entregue: políticas de linha em toda tabela com dono;
- entregue: console da plataforma sem dado clínico, exportação, exclusão com prazo e linha de comando.

## v1.5.0 — Registro por profissão, séries e documento digitalizado

- entregue: formulários por profissão com versão, assinatura, adendo e registro restrito da psicologia;
- entregue: séries de horários, linha do tempo única e acompanhamento entre atendimentos;
- entregue: leitura local de página digitalizada, em três idiomas, com acertos medidos;
- entregue: jornadas completas de consultório de psicologia e de clínica com várias profissões.

## v1.6.0 — Portal do paciente

- entregue: conta própria do paciente, com responsáveis e pessoas autorizadas por prazo e recorte;
- entregue: pedido de horário, conteúdo liberado item a item, envio de exame com conferência e pedidos sobre dados;
- entregue: avisos com escolha de canal, silêncio, nova tentativa e confirmação assinada, em canal simulado.

## v1.7.0 — Financeiro, assinatura simulada e estoque

- entregue: cobranças, recebimento em partes, estorno, crédito, pacotes, despesas, repasses, conciliação e fechamento;
- entregue: assinatura das organizações com fornecedor simulado, avisos assinados e conferência;
- entregue: insumos por lote e validade, separados do cadastro de medicamentos.

## v1.8.0 — Outros países, outros sistemas e implantação

- entregue: interface, site e guias essenciais em espanhol; país da organização separado do idioma;
- entregue: conexões com prazo e aprovação, saída em FHIR R4, CDS Hooks 2.0 e cliente SMART para teste;
- entregue: ensaio com HTTPS, cópia cifrada e restauração medida, monitoramento e imagem sem a análise estatística;
- entregue: transferência de uma organização entre instalações.

## v1.9.0 — No telefone e em extensões

- entregue: instalação como aplicativo, sem paciente nem agenda guardados no aparelho, e o porquê de não haver aplicativo nativo;
- entregue: sem conexão, a ação falha na hora em vez de sair sozinha depois;
- entregue: avisos assinados para outros sistemas e pacotes de modelos sem código;
- entregue: ir direto a uma tela ou paciente pelo teclado e o quadro do que falta hoje.

## Próximos passos possíveis

Em ordem de valor. Nenhum tem data.

1. **Catálogo brasileiro.** O importador já lê a planilha oficial da DCB. Falta revisar os dez nomes do
   catálogo que diferem dela. Identidade oficial não cria regra clínica.
2. **Revisão por especialistas** das regras de idade, dose e psicotrópicos.
3. **OMOP CDM 5.5** e execução de DQD e Achilles sobre a base sintética.

## Caminho para operar com vários clientes

A versão 1.4.0 trouxe isolamento, convites, ciclo de vida e módulos por organização. Antes de hospedar clientes ainda
seria preciso:

| Tema | Falta |
| --- | --- |
| Identidade | OIDC, envio de convite por e-mail, prova de posse do e-mail e recuperação de senha da equipe |
| Ciclo de vida | Prazo de guarda por profissão e exclusão que alcance as cópias de segurança |
| Operação | Metas de recuperação medidas em ambiente real, plantão e resposta a incidentes |
| Comercial | Contrato, fornecedor de pagamento real, preços e nota fiscal do serviço |

Validação clínica, enquadramento regulatório, sistema de qualidade, LGPD institucional, teste de
invasão e conformidade oficial de interoperabilidade são programas externos ao código.
