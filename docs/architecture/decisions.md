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

Contexto: `RiskEngine.evaluate` devolvia `status`, `recommendation` e `human_review_required` além dos
alertas. Ninguém usava esses campos fora do módulo (auditoria 2026-11, NEW-25), e um mutante que
liberava risco alto ali sobrevivia à suíte inteira. Eram duas respostas para a mesma pergunta.

Decisão: toda decisão exibida, gravada ou auditada vem do `ClinicalDecisionOrchestrator`. Na 1.3.0 os
campos sem uso saíram: `RiskEngine.evaluate` devolve só os alertas das regras e o resumo de dose.

Consequências: não existe um segundo status para divergir. O contrato da API não mudou.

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

Consequências: sem OCR e sem tabelas complexas. Trocar o leitor muda só `pdf_text_worker.py`. A leitura de imagem veio
depois, em um segundo processo (ADR 036).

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

## ADR 019 — Isolamento por instituição na linha

Estado: a parte sobre *Row-Level Security* foi revista no ADR 023. O escopo por linha na aplicação continua.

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

## ADR 022 — A configuração de IA pertence a quem opera a instalação

Contexto: a chave, o provedor e o modelo de IA valem para a instalação inteira, mas a administração de
qualquer instituição podia trocá-los. Consultar a lista de modelos também disparava chamada externa a
partir de um perfil de leitura.

Decisão: só a instituição operadora (`PRESCRIPTA_PLATFORM_INSTITUTION_ID`) grava, apaga, testa ou
ativa. As demais veem o estado e não veem a chave. Ler a configuração não chama provedor.

Alternativas: uma configuração por instituição exigiria chave, orçamento e auditoria separados. Só vale
a pena quando houver mais de um operador real.

## ADR 023 — Segunda barreira entre instituições no PostgreSQL

Estado: o alcance foi ampliado no ADR 029. O mecanismo descrito aqui continua.

Contexto: um filtro esquecido na aplicação expõe dados de outra instituição. Nesta versão a revisão
achou um caso real: uma importação podia apontar para o paciente de outra instituição, ler o cadastro
e gravar nele. O PostgreSQL pode recusar isso sozinho, mas só para um usuário que não seja dono das
tabelas.

Decisão: piloto em 18 tabelas com dados de paciente. A migração cria políticas que comparam cada linha
com a instituição declarada na transação. O valor vale só até o fim da transação, então a conexão volta
limpa ao pool. `python -m app.cli.database` migra como dono e cria o usuário `prescripta_app`, sem posse
das tabelas, que a API usa. `/api/readiness` mostra se a barreira está ativa, e a aplicação avisa na
partida quando está conectada como dono.

Limites: a autorização da aplicação continua sendo a primeira barreira. O SQLite não tem políticas. Sete
tabelas ligadas a paciente ainda não têm: acesso de emergência, atribuições de episódio, participação em
equipe, convites de agendamento, consentimentos, auditoria de integração e concessões de acesso. Tabelas
filhas sem coluna de paciente e as visões de pesquisa também ficam de fora. Um teste falha se surgir
tabela nova de paciente sem política nem justificativa. Quem controla o dono do banco ignora as políticas.

Reverter: conectar a API com o usuário dono desliga a barreira sem migração. `alembic downgrade` remove
as políticas.

## ADR 024 — "Não informado" é um estado próprio

Contexto: campos sim ou não começavam em "não", e "sem doença renal conhecida" disparava o alerta renal.
O mesmo dado ausente significava coisas diferentes no motor, no relatório e na tela.

Decisão: cada campo clínico tem um de quatro estados: presente, ausente confirmado, desconhecido ou em
conflito. `app/domain/clinical_state.py` é a única classificação, usada por regras, contexto, relatório,
IA, documentos e importação. Ausência só existe quando alguém a confirma. Conflito é tratado como
presente até ser resolvido.

Na importação, registro descartado, encerrado ou suspenso na origem não entra como dado atual, e "não há
nenhum" só vale depois que uma pessoa aceita aquele item.

Consequências: `hypertension` e `diabetes` aceitam `null` na API. A migração não adivinha: todo "não"
antigo nesses dois campos, que era o valor padrão, virou desconhecido e precisa ser perguntado.

## ADR 025 — Um contrato de API no Git, comparado com a última release

Contexto: cada release guardava uma cópia completa do OpenAPI, 39 mil linhas, e o comparador reconhecia
quatro tipos de quebra.

Decisão: o repositório guarda só o contrato atual. A comparação lê o da última tag, reprova qualquer
diferença que não seja um acréscimo compatível e exige motivo escrito para cada exceção. O arquivo
completo de cada versão vai anexado à release. Regras em `docs/api/README.md`.

## ADR 026 — Lista DCB importada pelo operador

Contexto: identificar substância por nome livre falha com sal, grafia e marca. A Anvisa publica a lista
DCB, sem API, e o acesso automático às páginas foi recusado.

Decisão: o operador baixa a planilha e a importa por `python -m app.cli.dcb`. A importação mostra o que
entra, sai e muda de nome, guarda o hash do arquivo e só passa a valer quando o operador a ativa. A
versão anterior pode voltar. Nome sem correspondência única continua sem código, para revisão.

Atualização de 31/12/2026: a planilha da IN 473/2026 foi obtida pelo operador e importada. Ela traz CAS
convertidos em data pelo Excel e alguns inválidos. O importador lê o arquivo original, conserta só o que o
dígito verificador confirma, deixa o resto em branco e relata. A leitura usa a biblioteca padrão, com limite
de tamanho e sem DTD, para não acrescentar dependência.

Limites: a DCB identifica a substância; não traz dose, interação nem contraindicação.

## ADR 027 — Demonstração pública roda a API no navegador

Contexto: experimentar o projeto exigia instalar. O GitHub Pages não executa servidor, e hospedar a API traria
custo, contas e dados de terceiros para guardar.

Decisão: publicar em `demo/` a interface com a API original em Python, executada pelo Pyodide em um worker. A
interface troca só o transporte HTTP. Regra clínica não é reescrita em JavaScript nem substituída por resposta
gravada. Os arquivos de terceiros são fixados por hash e servidos pelo próprio site.

Consequências: a primeira abertura baixa cerca de 20 MB. Criptografia, processos e bibliotecas estatísticas não
existem ali e são substituídos ou desligados em `frontend/demo/boot.py`, que não entra na aplicação instalada. A
demonstração não prova segurança nem desempenho. Detalhes em `docs/product/browser-demo.md`.

## ADR 028 — Organização, pessoa e vínculo são três coisas

Contexto: a instituição era só um texto repetido nas tabelas. Não tinha cadastro, estado nem plano, e um e-mail só
existia em uma delas. Quem trabalha em duas clínicas precisava de dois e-mails.

Decisão: `institutions` guarda o cadastro. `identities` é a pessoa que entra: e-mail único, senha e segundo fator.
`users` passa a ser o vínculo dela com uma organização, com papel, permissões e autoria próprios. Os números antigos
não mudam: prontuário e auditoria continuam apontando para `users`. A sessão vale para um vínculo. Trocar de
organização confere o vínculo no servidor, encerra a sessão atual e abre outra.

Banco: um só para todas, com políticas por linha (ADR 029). Um banco por organização multiplicaria migração, cópia e
custo antes de existir quem precise. Quem precisa de separação física instala uma cópia só sua, com o mesmo código.

Consequências:

- Conta que já existe entra em outra organização por convite, com a própria senha e o segundo fator. A administração
  não define senha nem remove o segundo fator de quem também trabalha em outro lugar.
- Conta criada pela administração nasce com uma senha que outra pessoa conhece. Ela só entra em outra organização
  depois de trocá-la, e a troca encerra todas as sessões. As contas da 1.3.1 estão nesse caso.
- O convite vale 7 dias e uma vez; o banco guarda só o hash do código. Nenhum e-mail é enviado, então receber o
  endereço é a única prova de posse daquele e-mail.
- Organização, pessoa jurídica, unidade de atendimento e vínculo com o paciente continuam conceitos separados.

Adiado: login por OIDC. Exige provedor real para testar troca de chaves, vínculo de conta e saída.

## ADR 029 — O banco protege tudo o que tem dono

Contexto: o piloto do ADR 023 cobria 18 tabelas. As tabelas ligadas por outra tabela, a auditoria, a pesquisa e os
próprios usuários dependiam só do filtro da aplicação. A visão de pesquisa ainda lia com os direitos do dono.

Decisão: toda tabela tem um dono declarado em `app/database/tenant_tables.py`: coluna própria, registro de origem,
pessoa, catálogo comum ou instalação. A mesma lista serve à política do banco, à exportação e à exclusão, e um teste
falha se surgir tabela sem classificação. Sem organização declarada na transação, nada aparece.

Antes de saber quem entrou, a sessão só alcança a linha que o pedido prova conhecer: o e-mail digitado, o vínculo do
token assinado ou o convite do código recebido.

O catálogo de medicamentos e seus tetos de dose valem para todas as organizações. Antes, a administração de qualquer
uma podia mudá-los para todas. Agora só a organização operadora grava, na aplicação e no banco.

Limites:

- O SQLite não tem políticas. Ele serve ao desenvolvimento e à demonstração.
- `revoked_access_tokens` não tem política de propósito: linha escondida faria uma sessão encerrada parecer válida.
- Restrições de unicidade e chaves estrangeiras ignoram políticas no PostgreSQL e podem revelar que um valor existe.
- Quem controla o dono do banco ignora as políticas.

## ADR 030 — Plano e permissão respondem perguntas diferentes

Contexto: um consultório de psicologia não precisa de medicamentos, e esconder o menu não impede o uso pela API.

Decisão: o plano diz quais módulos a organização tem e quais são os limites. A capacidade diz o que a pessoa pode
fazer. As duas precisam valer, e as duas são conferidas na API. Desligar um módulo desliga o que depende dele. Os
planos do código são exemplos, sem preço, e quem opera a instalação pode ligar, desligar ou mudar limites por
organização. O uso é contado na hora, com trava, para dois pedidos simultâneos não passarem do limite.

Reduzir o plano não apaga nem esconde nada: só impede inclusões. Teste encerrado, suspensão e pedido de exclusão
deixam a organização em modo de leitura, com exportação liberada. No modo de leitura, toda operação que grava é
recusada, inclusive checagem e emissão de relatório, porque ambas ficam registradas.

A Anvisa trata bloqueio e recomendação de dose como função de dispositivo médico, e considera a configuração de maior
risco do software. Poder desligar o módulo separa as funções; não muda o enquadramento do projeto.

## ADR 031 — Quem opera a plataforma não vê o conteúdo

Contexto: alguém precisa criar organizações, mudar planos e suspender, sem ganhar acesso a prontuário.

Decisão: o console só existe para a organização operadora (`PRESCRIPTA_PLATFORM_INSTITUTION_ID`). Ele mostra cadastro,
plano, estado e contagens, nunca nomes de pacientes ou profissionais. Criar uma organização não dá vínculo com ela.
Não há acesso de suporte ao conteúdo nem entrada em nome de outra pessoa; a organização pode convidar quem quiser. O
console só convida enquanto ninguém entrou. Depois disso, recuperar a administração exige o dono do banco. As
mudanças ficam nas duas trilhas de auditoria, e a organização afetada não recebe o nome de quem operou.

Ciclo de vida: a administração exporta tudo em um ZIP com um arquivo por tabela, os documentos e um manifesto com
SHA-256, depois de confirmar a senha. O pedido de exclusão deixa tudo em leitura por 30 dias e pode ser desfeito. A
exclusão definitiva só roda pela linha de comando, com o dono do banco. Resta um registro vazio com o identificador.

Limites: a exclusão não alcança cópias de segurança, que seguem a retenção de quem opera. O sistema não conhece o
prazo legal de guarda do prontuário, que muda por profissão: a tela avisa, e a decisão é da organização.

## ADR 032 — Registro de atendimento por modelo versionado

Contexto: cada profissão registra coisas diferentes. Uma tabela por profissão exigiria código e migração para cada
pergunta nova, e um texto livre único não permite conferir campo obrigatório nem esconder o que é reservado.

Decisão: a organização monta o formulário na tela, com campos tipados e condição sobre uma resposta anterior. Publicar
congela a versão. O registro guarda a versão usada, então mudar o modelo não muda o passado. Rascunho é só de quem
escreve. Ao assinar, o texto para de mudar: correção e acréscimo ficam ao lado, com autor, data e motivo. A assinatura
é um SHA-256 do conteúdo, do formulário, de quem assinou e da data. Ela mostra alteração posterior; não é assinatura
digital com certificado e não tem o mesmo valor legal.

Resposta que falta tem três nomes: não perguntado, a pessoa não sabe, preferiu não responder. Nenhum deles vira "não".

Leitura: vale o mesmo vínculo de cuidado do resto do prontuário. Um campo pode ser reservado a certas profissões; quem
não pode ler vê que existe algo reservado, sem saber o conteúdo. Na psicologia, o prontuário segue a regra geral e o
registro documental é restrito: só quem o guarda lê. A administração vê a quantidade e pode transferir a guarda quando
a pessoa sai, mas não lê. A exportação da organização leva a linha restrita sem o texto e informa isso no manifesto.

O prazo de guarda é um campo do modelo, vazio de propósito. Muda por profissão e por lei, e o sistema não apaga nada.

Limites:

- Os dez modelos prontos são pontos de partida escritos para a demonstração, sem revisão de especialista.
- Quem controla o dono do banco lê tudo, inclusive o registro restrito. Não há criptografia por pessoa.
- Rascunho não é registro: só quem escreve vê, e o de quem saiu da organização não é transferido nem contado.
- A auditoria diz que houve um registro restrito, sem dizer de qual paciente. A exportação da organização traz a linha
  com o paciente e sem o texto.
- O registro não alimenta a checagem de prescrição. Alergia escrita nele precisa ir para o cadastro clínico.

## ADR 033 — Paciente pode existir sem peso

Contexto: a recepção precisa marcar para quem nunca veio. O cadastro exigia peso, que ela não sabe e não deve perguntar,
e só a medicina podia cadastrar.

Decisão: a recepção cadastra nome, nascimento e contato, e não ganha acesso clínico. O peso passa a ser opcional. A
checagem de prescrição recusa o pedido sem peso (`weight_required`) em vez de supor um valor.

## ADR 034 — Série é um conjunto de agendamentos, não uma regra viva

Contexto: terapia e reabilitação repetem o mesmo horário por meses. Uma regra calculada a cada leitura não participa da
restrição do banco contra dupla reserva, e uma exceção vira caso especial em toda consulta.

Decisão: a série grava todas as datas como agendamentos comuns, na mesma transação. A tabela `clinic_series` guarda só o
combinado. O horário segue a hora local da unidade. Data impossível nunca é pulada nem deslocada em silêncio: a prévia
mostra o motivo e uma pessoa decide. Criar e remarcar em bloco valem para todas as datas ou para nenhuma.

Consequência: a série tem fim (60 datas, dois anos) e só repete por semana. Estender é marcar outra série. Repetição
mensal ficou fora porque o dia 31 e os feriados exigem uma regra que ninguém pediu.

## ADR 035 — A linha do tempo aponta, não copia

Contexto: a linha do tempo antiga lia uma tabela própria, em que documentos e protocolos gravavam um resumo de si mesmos.
Atendimentos, registros e horários ficavam de fora. A ordem era a de gravação, então um exame antigo importado hoje
aparecia como novidade.

Decisão: `/care-timeline` junta, na leitura, as tabelas de cada área. Cada item traz a fonte e o identificador. A ordem é
a do fato; quando a data do fato é desconhecida, o item diz isso. Cada tipo exige a permissão da tela de origem, e a
resposta lista os tipos que o perfil não lê. Um registro restrito de outra pessoa não aparece nem é mencionado.

Consequência: nada precisa ser sincronizado, e uma correção na fonte vale na hora. A consulta lê todas as fontes do
paciente antes de paginar, o que serve a prontuários de centenas de itens. A rota `/timeline` continua, marcada como
obsoleta.

## ADR 036 — Página digitalizada é lida no próprio servidor e conferida número a número

Contexto: a ADR 015 deixou a leitura de imagem de fora por causa do tamanho e da licença dos leitores da época. Laudo
digitalizado é comum, e copiar à mão também erra. Um serviço externo receberia dado de paciente.

Decisão: Tesseract (Apache-2.0) pelo pacote `tesserocr` (MIT), com `pypdfium2` (BSD-3 e Apache-2.0) para desenhar a
página. Tudo roda em outro processo, sem segredos no ambiente, com limite de tempo, memória e CPU. Os dados de português,
inglês e espanhol têm versão fixa e só valem se o SHA-256 conferir. A leitura só acontece quando alguém pede.

O teste inicial mostrou o motor lendo "1,2" como "12" com confiança 97. Por isso a confiança não libera nada: todo item
de imagem com número ou palavra duvidosa fica fora do "marcar todos" e pede conferência própria. Página ilegível é
declarada, não preenchida. Texto de imagem nunca vai a um provedor de IA externo, porque um nome lido errado escaparia da
minimização.

Consequências: a imagem do contêiner cresce, e quem não quiser a função apaga a pasta de dados: a tela passa a dizer que
o servidor não lê imagem. Letra de mão, carimbo e tabela com células mescladas continuam fora. Os acertos medidos estão
em [leitura de documentos](../validation/document-reading.md).

## ADR 037 — Acompanhar entre atendimentos é uma escolha com prazo

Contexto: iniciar o atendimento dá acesso à ficha, e encerrar tira. Ao percorrer um consultório de psicologia do início ao
fim, a pessoa que atende toda semana perdia a ficha entre uma sessão e outra. Restava pedir uma concessão à administração
a cada semana ou deixar o atendimento aberto, o que falsearia a agenda.

Decisão: ao encerrar, o profissional pode continuar acompanhando por até 180 dias; a tela oferece 30, 90 e 180. O padrão
continua sendo encerrar. O vínculo usa a tabela de equipe que já existe, com as permissões que o atendimento daria e que
a pessoa já tem. Ele expira sozinho, fica na auditoria e pode ser encerrado por ela ou pela administração. Escolher um
prazo menor depois não encurta o maior. Se a administração retirou o acesso durante o atendimento, encerrar não o devolve.

Alternativas: acesso permanente a quem já atendeu seria mais simples e juntaria, com os anos, acesso a gente que ninguém
mais acompanha. Prender o acesso a horários futuros mudaria a permissão a cada remarcação feita pela recepção.

Limite: o prazo é decidido por quem atende. O sistema não avalia se ele é necessário.

## ADR 038 — O paciente tem conta própria, fora das contas da equipe

Contexto: dar a um paciente um usuário com o papel "paciente" era o caminho curto. Toda rota profissional passaria a
receber gente de fora, e um erro de permissão em uma delas abriria a clínica.

Decisão: conta, sessão, cookie e rotas do portal são outros. `/api/portal` só aceita a sessão do paciente, e as demais
só a da equipe. A conta vale dentro de uma organização: a mesma pessoa em duas clínicas tem duas contas, e nenhuma sabe
da outra. A interface do portal é outro aplicativo no mesmo pacote e não carrega o menu profissional. A sessão dura
4 horas e fica no banco, então encerrar vale na hora. Duas abas do mesmo navegador dividem o cookie: cada uma manda o
número da conta que está mostrando, e o servidor recusa o pedido quando outra conta entrou depois.

Consequência: quem frequenta duas clínicas tem duas senhas. O portal não oferece segundo fator; bloqueio por tentativa,
lista de aparelhos e aviso de troca de senha reduzem o risco, sem eliminá-lo.

## ADR 039 — Acesso é um vínculo com base, recorte e prazo

Contexto: "mãe vê tudo do filho" é falso em guarda disputada, na adolescência e quando a pessoa cresce. O sistema não
sabe julgar isso.

Decisão: cada vínculo liga uma conta a um paciente e diz a relação, o que pode ver e até quando. A própria pessoa não
tem recorte nem prazo. Qualquer outra tem as três coisas e a base escrita por quem conferiu, com no máximo 366 dias.
O convite vale 7 dias, serve uma vez e pede a data de nascimento do paciente. Encerrar vale no pedido seguinte.
Um conteúdo liberado alcança outras pessoas só quando quem libera marca isso.

Consequência: a clínica renova o vínculo todo ano. O sistema não confere documento, não calcula maioridade e não decide
quem é responsável.

## ADR 040 — Só aparece o que alguém liberou

Contexto: mostrar o prontuário inteiro com filtros exige acertar todos os filtros, para sempre.

Decisão: o portal não lê o prontuário. Ele lê liberações, feitas uma a uma por quem atende: um documento, um registro
assinado ou uma orientação escrita para a pessoa. O registro liberado guarda quais complementos existiam naquele dia;
o que veio depois não aparece, e a equipe e o paciente veem que há algo mais novo. Campo reservado a uma profissão fica
de fora e a tela da equipe diz qual. Registro restrito da psicologia nunca sai. Risco calculado, auditoria e rascunho
não têm rota no portal.

O que o paciente manda passa pela mesma conferência de arquivo dos laudos e espera uma pessoa. Só entra no prontuário
quando ela aceita. Pedido de correção, cópia ou exclusão tem responsável e resposta, e responder não altera dado algum.

Retirar não exige continuar atendendo: quem liberou retira sempre, e a recepção retira vendo só quem, quando e o tipo.
Vale também com a organização suspensa, porque suspensão não pode prender um engano no ar.

Consequência: liberar dá trabalho e pode ser esquecido. Retirar impede novas leituras e não apaga cópias já baixadas.

## ADR 041 — Mensagem sai de uma caixa, por canal simulado, só para quem ligou

Contexto: enviar durante o pedido prende a tela ao fornecedor e, se a gravação falhar depois, avisa algo que não
aconteceu.

Decisão: o aviso é gravado na mesma transação do fato, com uma chave única que impede o segundo. Outro comando envia.
Na hora do envio ele confere de novo se a pessoa ainda tem acesso, se o canal está ligado e se o horário não mudou.
Silêncio das 21h às 8h no fuso da pessoa, que pode mudar. Falha temporária tenta mais quatro vezes (1, 5, 30 e 120
minutos); depois, ou com endereço inexistente, a mensagem para em uma lista que a recepção vê. O texto nunca traz
paciente, serviço, profissional ou conteúdo.

O único canal é um simulador. A confirmação de entrega precisa de assinatura HMAC do corpo com horário de até 5 minutos,
e cada aviso vale uma vez. Os canais começam desligados. O link de senha é a exceção: vai ao e-mail da conta mesmo com
avisos desligados e fora do horário, porque foi a pessoa quem pediu.

Consequência: sem o comando rodando, nada é enviado. O que um canal real exige está em
[mensagens](../operations/messages.md).

## ADR 042 — Dinheiro do paciente e dinheiro do sistema são dois assuntos

Contexto: a clínica cobra pacientes, e quem opera a instalação cobra clínicas. As duas coisas usam as mesmas palavras:
fatura, plano, pagamento, atraso. Juntas, um atraso da clínica poderia esconder a conta de um paciente, e quem opera veria
quem é atendido.

Decisão: tabelas, serviços, telas e permissões separados. `finance.*` é o caixa da clínica e pertence à organização.
`subscription.manage` cuida da assinatura e não abre o financeiro. Quem opera vê plano, valor e estado da assinatura, e
nunca uma cobrança de paciente. Um lado não consulta o outro. O único ponto comum é a organização.

Consequência: algumas palavras aparecem duas vezes no código. Cada tela diz de qual dinheiro fala. A ADR 013 deixava
financeiro e estoque fora do escopo. Isso muda para o registro administrativo de um e o controle simples do outro.
Convênio, nota fiscal e telemedicina continuam fora.

## ADR 043 — O livro da clínica só cresce

Contexto: um saldo editável esconde quem mudou o quê. Número com vírgula em ponto flutuante perde centavos.

Decisão: todo valor é um inteiro na menor unidade da moeda, e a quantidade de casas vem da moeda. Cada fato gera um
lançamento com duas contas que se anulam. Lançamento não é alterado nem apagado: estorno, abatimento e desfazer entram
como lançamento novo, com motivo. Saldo negativo e baixa acima do que falta são recusados no serviço e também por
restrição do banco. Pedido repetido com a mesma chave devolve a mesma resposta. Operações da mesma organização esperam
uma pela outra.

O fechamento soma o livro inteiro e guarda um resumo criptográfico do período. Se alguém mudar uma linha por fora do sistema, a tela
de fechamento acusa. O resumo mostra a mudança; não a impede.

O arquivo do contador leva valores e contas. Serviço e motivo ficam de fora, porque diriam algo da saúde da pessoa.

Consequência: uma organização trabalha com uma moeda, fixada no primeiro lançamento. Antes dele, trocar a moeda apaga os
preços e as linhas de extrato, porque um valor guardado não sabe a própria moeda.

## ADR 044 — O estado da assinatura vem de uma pergunta, não de um aviso

Contexto: fornecedores repetem avisos, entregam fora de ordem e às vezes não entregam. A volta do navegador da página de
pagamento pode ser forjada por quem a abre.

Decisão: o aviso assinado só diz que algo mudou. O sistema guarda o identificador, pergunta o estado atual ao fornecedor
e grava a resposta. Aviso perdido é recuperado por uma conferência que faz a mesma pergunta, inclusive sobre páginas de
pagamento ainda abertas: uma delas pode ter sido paga. Voltar da página de pagamento não muda nada. Atraso, ou renovação
que ninguém confirmou, dá dez dias de uso normal; depois dele, e depois do fim de uma assinatura cancelada, a organização
continua lendo e exportando tudo. Nenhum caminho apaga dado.

O único fornecedor ligado é um simulador que passa pela mesma porta assinada. Fora do ambiente local, a API recusa
iniciar com ele, porque simular pagamento seria liberar plano de graça. O projeto não define preço: quem opera cadastra.

Consequência: um fornecedor real exige contrato, credencial e os passos em
[assinatura das organizações](../operations/subscriptions.md).

## ADR 045 — Documento fiscal não é simulado

Contexto: nota de serviço no Brasil, guia de convênio e fatura na União Europeia têm formato, credencial e regra próprios, que mudam
por lugar e por ano. Uma nota de mentira parece verdadeira.

Decisão: o sistema não emite documento fiscal, não calcula imposto e não oferece tela que pareça fazê-lo. O recibo é
interno e diz que não é nota. Não há sequer interface vazia para um futuro emissor: ela seria desenhada sem fonte. O que
existe é o arquivo para o contador, com contas, valores e moeda.

Consequência: um emissor entra por país, com fonte oficial vigente, ambiente de teste do órgão, credencial de quem emite e
versão da regra gravada em cada documento.

## ADR 046 — País não é idioma, e regra estrangeira não conclui

Contexto: o catálogo de medicamentos é brasileiro. Traduzir a tela para o espanhol não o torna válido na Espanha, e quem
trabalha em Madri pode preferir a interface em inglês.

Decisão: a organização tem um país, separado de idioma, fuso e moeda. O país só sugere os outros três na criação e define os
documentos conferidos. Os perfis têm versão e dizem que ninguém da área os revisou. Quando a regra vem de um país diferente do
da organização, a conferência marca a origem como não avaliada: bloqueios continuam valendo, mas nenhum resultado sai
favorável. Documento nunca é obrigatório; o dígito é conferido só quando uma pessoa digita.

Consequência: fora do Brasil o sistema serve hoje para agenda, registros e financeiro. Um catálogo de outro país exige fonte
oficial, licença e revisão profissional de lá. O que cada profissão pode prescrever também não é presumido.

## ADR 047 — Outro sistema age em nome de uma pessoa

Contexto: uma chave de API da organização alcançaria todos os pacientes, e ninguém saberia quem responde por ela.

Decisão: quem pede a conexão empresta a ela, no máximo, o que já pode fazer. A administração aprova, há prazo, e o código
aparece uma vez; o banco guarda só o resumo. A cada pedido o acesso da pessoa é conferido de novo, e acesso de emergência não
passa para a conexão. O que chega de fora entra como proposta para revisão. Em dado que falta, a resposta diz que falta.

Consequência: quem sai da equipe leva junto as conexões que pediu. Um serviço que precise continuar deve ser pedido de novo por
outra pessoa.

## ADR 048 — SMART App Launch só para teste

Contexto: buscar dados em outro prontuário exige registro do aplicativo, contrato e avaliação de segurança em cada
instituição.

Decisão: o cliente existe, com PKCE, endereços fixos na configuração e volta presa à pessoa e ao navegador que saiu. O acesso
recebido é usado uma vez e descartado. Fora do modo local, a API não inicia com ele ligado. Não há alegação de conformidade.

Consequência: dá para desenvolver e testar o caminho inteiro. Ligá-lo a um prontuário real é outra decisão.

## ADR 049 — Mudar de instalação mantém os números

Contexto: há referências a registros em textos, na auditoria e em resumos criptográficos. Renumerar na chegada quebraria essas
ligações sem avisar.

Decisão: a transferência mantém os números e por isso só entra em instalação vazia, da mesma versão. Ela leva também o texto
restrito, porque perder parte do prontuário na mudança seria pior; em troca, só sai para outro comando, que deve cifrar. Senhas,
segundo fator, conexões e assinatura ficam. Quem recebe confere tudo antes de gravar.

Consequência: não dá para juntar duas organizações vindas de lugares diferentes em uma instalação já em uso.

## ADR 050 — O aviso diz onde olhar

Contexto: sem avisos, um sistema conectado pergunta a toda hora se algo mudou. Mandar o dado junto do aviso seria mais simples
para ele, mas levaria dado de paciente a um endereço digitado em uma tela, sem conferir quem pode vê-lo naquele momento.

Decisão: o aviso leva o tipo e a referência. Quem recebe busca o resto pela conexão, com escopo e vínculo conferidos na hora. O
aviso entra na fila na mesma transação da mudança e sai por um processo à parte, assinado no formato Standard Webhooks. Quem
opera a instalação lista os endereços permitidos; a administração só escolhe entre eles.

Consequência: há uma leitura a mais por mudança. Em troca, um aviso extraviado não conta nada além de um número de cadastro, e a
revogação vale também para o que já estava na fila.

## ADR 051 — O aplicativo se instala pelo navegador e não funciona sem rede

Contexto: recepção e paciente usam o telefone. As opções eram a própria página instalável, um aplicativo em Expo/React Native, um
programa de mesa em Tauri, e qualquer uma delas guardando dados para uso sem conexão.

| Opção | Ganho | Custo |
| --- | --- | --- |
| Página instalável | Ícone, janela própria e o mesmo código, com a mesma permissão conferida no servidor | Sem loja, e o convite de instalação depende do navegador |
| Expo/React Native | Loja, câmera e avisos nativos | Segunda interface inteira para manter, contas de loja, assinatura e teste em aparelho físico |
| Tauri | Arquivos e impressoras da máquina | Instalador assinado e atualização por sistema, sem necessidade conhecida hoje |
| Dados no aparelho | Consultar sem rede | Dado de saúde em telefone perdido ou compartilhado, acesso revogado que continua valendo ali e decisão com dado velho |

Decisão: só a página instalável. O service worker guarda três arquivos, a página de aviso e o ícone, e nunca uma resposta da API nem
uma tela. Sem rede, a pessoa vê que está sem rede. Aplicativo nativo volta à mesa quando alguém precisar de algo que o navegador não
faz, com contas de loja e aparelhos para testar.

Consequência: quem perde a conexão para de trabalhar no sistema e volta ao papel, o que um serviço de saúde já precisa ter previsto.
Trocar a versão no servidor basta: ninguém fica com uma tela antiga guardada.

## ADR 052 — Sem conexão, a ação falha na hora

Contexto: a biblioteca de dados da interface guardava em memória o que fosse pedido sem conexão e enviava quando a rede voltasse. A
pessoa podia já estar em outra tela, com outro paciente, quando a assinatura ou o cancelamento saísse.

Decisão: o pedido sempre tenta e falha. A tela diz que não deu, mantém o que foi digitado e espera a pessoa pedir de novo. Ao voltar a
rede, o que está aberto é relido. Falha de rede nunca é mostrada como falta de permissão, e recusa do servidor tira o dado da tela.

Consequência: é preciso clicar outra vez. Nada é gravado sem alguém olhando.

## ADR 053 — Extensão é arquivo ou outro sistema, nunca código

Contexto: clínicas querem formulários próprios, e fabricantes querem acrescentar funções. Um plugin com código dentro da aplicação
enxergaria o que a aplicação enxerga, de todas as clínicas.

Decisão: há duas formas de estender. O **pacote** é um arquivo JSON com modelos de registro, versão de formato e licença; o servidor
confere cada campo, recusa o que não conhece e cria só rascunhos, que uma pessoa da administração publica. A **conexão** é um sistema à
parte, com escopo, prazo, aprovação e avisos assinados. Nenhum código de terceiro roda no servidor nem no navegador.

Consequência: quem quer uma função nova escreve um sistema que usa a API. A API publicada é o contrato, e a CI recusa mudança que
quebre quem já usa.
