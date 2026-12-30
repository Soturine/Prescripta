# Decisões de arquitetura

## ADR 001 — Regras determinísticas primeiro

Decisão: risco, bloqueio, dose crítica e recomendação final são calculados em `backend/app/services`. IA só explica, extrai ou propõe dentro de contratos tipados e fontes permitidas.

## ADR 002 — PostgreSQL operacional, SQLite local

Decisão: PostgreSQL é o alvo da stack reprodutível e de ambientes não locais. SQLite reduz dependências no desenvolvimento demonstrativo, mas é rejeitado em produção.

## ADR 003 — Frontend sem regra clínica

Decisão: React coleta entradas e apresenta valores canônicos do backend. Locale, badge, filtro ou estado visual não podem reinterpretar risco.

## ADR 004 — Autorização e sessão no backend

Decisão: o backend combina capacidades, instituição, relação/purpose e escopo por objeto. Sessão usa cookie HttpOnly; as decisões históricas de “sem autenticação” e token em `localStorage` foram superadas.

## ADR 005 — Snapshots e unidade de trabalho

Decisão: decisão, auditoria e snapshot são persistidos na mesma transação. Relatórios históricos leem o snapshot, verificam JSON canônico e não consultam o cadastro vivo.

## ADR 006 — Research aggregate-first

Decisão: Research aceita apenas DSL e operadores permitidos, registra attrition e proveniência e retorna agregados. Definições revisadas ganham nova versão, e IA não executa consulta.

## ADR 007 — i18n de apresentação

Decisão: PT-BR e EN-US usam catálogos estáticos e verificados. A escolha manual prevalece sobre preferências do navegador, com fallback PT-BR. Códigos, unidades, valores persistidos e dados de fonte não são traduzidos.

## ADR 008 — Containers reprodutíveis e mínimos

Decisão: bases são fixadas por digest, builds são multi-stage e processos rodam sem root. Migração é um serviço one-shot idempotente antes da API; PostgreSQL permanece na rede interna. O smoke de container valida integração e não duplica a suíte completa.

## ADR 009 — Supply chain bloqueante

Decisão: lockfiles, installs exatos, Actions por SHA, inspeção de install scripts, secret scan, SCA, CodeQL, SBOM, scan de imagem e attestations compõem a evidência. Exceções precisam ser estreitas, justificadas e versionadas.

## ADR 010 — Composição do risco agregado por idade (proposta, pendente de revisão clínica)

Contexto: até a v1.0.0, `RiskEngine` elevava o nível agregado em +1 para idade ≥ 65 (podendo chegar a
`critico`/`bloqueado`), mas o orquestrador — caminho da checagem e do CDS — recalculava o máximo dos
achados e descartava a elevação. No próprio motor, acrescentar `ELDERLY_CAUTION` recalculava o
máximo e **reduzia** `critico` para `alto` (comportamento não monotônico). Tabela de 18 cenários
(idade 64/65/70 × risco base baixo/moderado/alto × cautela) registrada em
`docs/audits/2026-11-prescripta-assurance/FINDINGS_REGISTER.md` (PRE-01).

Decisão: uma única função, `compose_risk_level`, usada por motor, orquestrador e alternativas. É
monotônica (acrescentar achado nunca reduz o nível) e aplica +1 nível por idade com **teto `alto`**
(`AGE_ELEVATION_CEILING`). Idade isolada não gera bloqueio: `critico` exige achado crítico próprio.

Efeito observável: no caminho principal, idosos sem achados passam de `baixo` para `moderado` e com
base `moderado` passam a `alto` (mais conservador que o comportamento anterior do orquestrador). No
caminho de alternativas, base `alto` + idade deixa de virar `critico/bloqueado`.

Severidade de achado × nível agregado: o card `AGE_RISK` tem severidade própria `baixo` e descreve que
eleva o agregado; `highest_severity`/`risk_level` é o **nível agregado** e pode ser maior que todos os
cards. A UI não deve inferir o agregado a partir dos cards.

Status: decisão de engenharia para remover divergência e não monotonicidade; **não é política clínica
validada**. O teto é uma constante revisável. Critérios para revisão por especialista: se idade isolada
deve poder bloquear; se o +1 deve depender de comorbidades, função renal ou classe do fármaco; como
`ELDERLY_CAUTION` interage com o +1. Regras demonstrativas, sem uso assistencial.

## ADR 011 — Alternativas são candidatos para revisão, não substituições

Contexto: alternativas eram avaliadas pelo `RiskEngine` isolado, sem Dose Intelligence, psicotrópicos,
política do prescritor ou cobertura, e com a **dose do medicamento original** aplicada ao candidato;
podiam aparecer como `liberado` (selo verde).

Decisão: cada candidato passa pelo mesmo orquestrador em modo `include_dose=False`: checagens
dependentes de dose são puladas e a dose vira dado ausente (decisão `insufficient_data`, nunca
`evaluated_no_issue`). O status exibido é `atencao` ou `bloqueado`, nunca `liberado`; a resposta
declara `review_status=candidate_for_human_review` e `dose_assessment=not_evaluated_for_alternative`.
Ordem transparente: mesmo grupo alternativo > mesma ação terapêutica > relacionamento cadastrado,
desempate por nome e id; no máximo quatro candidatos, buscados no catálogo inteiro.

## ADR 012 — O orquestrador é a única autoridade de decisão

Contexto: `RiskEngine.evaluate` devolve `status`, `recommendation` e `human_review_required` além de
alertas e nível de risco. Na auditoria 2026-11 (NEW-25) a busca de consumidores mostrou que nenhuma
rota, relatório ou auditoria usa esses campos: o único chamador é o `ClinicalDecisionOrchestrator`,
que lê alertas, resumo de dose, compatibilidade e grafo, e monta o próprio `PrescriptionResult` a
partir de `DecisionStatus` (cobertura, dose, psicotrópicos e política incluídos). Um mutante que
liberava risco HIGH no `RiskEngine` sobrevivia à suíte inteira.

Decisão: o status do `RiskEngine` é um sinal interno (usado por `_compatibility` e pelos testes do
módulo), não uma decisão. Toda decisão exibida, persistida ou auditada vem do orquestrador. O
contrato do `RiskEngine` fica como está nesta versão e o mapeamento nível → status é fixado por teste,
para não divergir em silêncio.

Consequências: código novo não deve ler `RiskEngine.evaluate(...).status`; remover esses campos fica
para uma mudança de contrato com nota de atualização. Revisitar se surgir um segundo consumidor.

## ADR 013 — Agenda como porta de entrada, não como ERP

Contexto: clínicas trabalham a partir da agenda, e o Prescripta começava direto no prontuário. Os
produtos de mercado juntam agenda, cobrança, convênio e telemedicina.

Decisão: um módulo de agenda completo e pequeno, no mesmo monólito, que reutiliza instituição,
usuários e pacientes. Agendamento e atendimento são entidades separadas. A recepção é um perfil novo,
sem capacidade clínica. O atendimento cria um vínculo assistencial de até 12 horas pelo mesmo
mecanismo de episódio que já existia, em vez de uma segunda regra de acesso.

Consequências: financeiro, TISS, nota fiscal, estoque e telemedicina continuam fora. O módulo não
escreve prescrição, linha do tempo clínica nem dados de pesquisa. Usuários criados antes da 1.2.0 não
recebem as novas capacidades sozinhos; a administração precisa concedê-las.

## ADR 014 — O banco impede a dupla reserva

Contexto: conferir se o horário está livre e depois gravar deixa uma janela em que duas pessoas
reservam a mesma vaga.

Decisão: no PostgreSQL, restrições de exclusão por profissional, paciente e sala. No SQLite, que não
tem esse recurso, toda requisição que escreve abre a transação com `BEGIN IMMEDIATE` e entra em fila.
Remarcar altera a mesma linha em uma transação; o horário anterior vai para o histórico de eventos.

Consequências: o SQLite aceita um escritor por vez, o que basta para uma demonstração local. Os
testes de concorrência rodam nos dois bancos com conexões separadas.

## ADR 015 — pypdf em processo separado

Contexto: era preciso ler PDF de origem não confiável. PyMuPDF é mais rápido e preserva melhor o
layout, mas a licença AGPL-3.0 conflita com a distribuição Apache-2.0 do projeto. Docling e Tesseract
trazem modelos e binários que multiplicariam a imagem.

Decisão: pypdf (BSD), em um processo filho com tempo, memória e CPU limitados. Página sem texto é
declarada como pendente de OCR, nunca ignorada.

Consequências: sem OCR e sem tabelas complexas. Trocar o leitor muda só `pdf_text_worker.py`.

## ADR 016 — O arquivo original fica no banco

Contexto: guardar o PDF em disco ou em um bucket exigiria outro controle de acesso, outro backup e
uma forma de manter arquivo e registro consistentes.

Decisão: os bytes ficam no banco, na mesma transação do registro, com SHA-256 e limite de 10 MB.

Consequências: autorização, exclusão e backup têm um só caminho. O banco cresce com os anexos. Se o
volume justificar, um armazenamento de objetos entra pelo serviço de ingestão, sem mudar a API.

## ADR 017 — Contexto de paciente não sai para IA externa

Contexto: a auditoria encontrou quatro caminhos que enviavam contexto clínico a provedor externo
depois de uma pseudonimização por expressão regular. Pseudonimizar não é anonimizar.

Decisão: toda chamada externa passa por um único gateway e declara a classe do dado. Conteúdo sensível
é negado antes de abrir conexão. O caminho permitido é um provedor local autorizado ou o texto
determinístico.

Consequências: explicação, relatório, protocolo e extração ficam sem redação por IA externa. Fontes
públicas e resultados agregados de pesquisa continuam podendo usar provedor externo.

## ADR 018 — Nomes de substâncias resolvidos nos dois lados

Contexto: a alergia "amoxicilina" não encontrava o produto "Amoxicilina tri-hidratada + clavulanato",
porque a comparação era feita por texto. O lado do paciente já resolvia marcas e classes; o do
medicamento prescrito, não.

Decisão: um único resolvedor transforma marca, sal, combinação, nome em inglês e classe em substâncias
do catálogo, para o paciente e para o produto. Um termo que não é reconhecido vira
`TERMINOLOGY_UNRESOLVED` e impede o resultado "sem achados". Uma marca usada por dois produtos
diferentes não é resolvida por palpite.

Consequências: mais checagens terminam em dados insuficientes. É o lado certo para errar.

## ADR 019 — Isolamento por instituição na linha, sem RLS por enquanto

Contexto: registros antigos, como execuções de protocolo e eventos de auditoria, não têm coluna de
instituição. A revisão encontrou leituras entre instituições por esse motivo.

Decisão: manter um banco com escopo por linha. Registro sem instituição pertence à instituição de quem
o criou. Um teste percorre todas as operações `GET` da API como médico, administração e auditoria de
outra instituição e falha se o nome de um paciente aparecer.

Alternativas: *Row-Level Security* daria uma segunda barreira, mas exige um papel de banco sem posse
das tabelas e contexto por conexão; sem isso seria decorativa. Um banco por cliente isola melhor e
custa mais para operar. As duas opções devem ser revistas antes de hospedar clientes reais.

## ADR 020 — Segundo fator e sessões na conta da própria pessoa

Decisão: o segredo TOTP é mostrado como texto para digitar no aplicativo autenticador, sem biblioteca
de QR code. Ele só passa a valer depois de um código correto. Dez códigos de recuperação aparecem uma
vez e são guardados como hash. Cada usuário tem uma versão de sessão: aumentá-la encerra as outras
sessões. A administração não redefine o próprio segundo fator.

`/api/health` responde se o processo está vivo. `/api/ready` responde se o banco está acessível e no
esquema esperado, e é o que o Compose usa para liberar tráfego.

## ADR 021 — Ler um relatório não emite um relatório

Contexto: abrir um PDF por `GET` chamava IA e gravava um novo registro de relatório a cada leitura.

Decisão: `GET` devolve o conteúdo sem IA e sem gravação. `POST` emite: compõe a narrativa quando
permitido, grava hash e autoria, e repetir o pedido sobre o mesmo conteúdo devolve a emissão já feita.

Consequências: clientes que dependiam do `GET` para registrar emissão precisam usar `POST`.
