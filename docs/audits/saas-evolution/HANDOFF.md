# Ponto de retomada

Atualizado em 2026-12-31, com a v1.6.0 pronta para publicar. A próxima onda é a v1.7.0. Para quem for continuar o trabalho, pessoa ou agente.

## Estado

| Onda | Situação |
| --- | --- |
| v1.4.0: várias organizações na mesma instalação | Concluída. [Pedido e entrega](README.md) |
| v1.5.0: prontuário por profissão e agenda avançada | Concluída. [Pedido e entrega](README.md) |
| v1.6.0: portal do paciente e comunicação | Concluída. [Pedido e entrega](README.md) |
| v1.7.0: financeiro e cobrança simulada | Não começou |
| v1.8.0: espanhol e interoperabilidade | Não começou |
| v1.9.0: celular, PWA e extensões | Não começou |
| v2.0.0: consolidação | Não começou |

## Como o isolamento funciona

- `institutions` é a organização, `identities` é a pessoa que entra e `users` é o vínculo entre as duas. Papel e
  permissões ficam no vínculo. `current_user.id` é sempre o vínculo.
- A rota declara o módulo em `backend/app/main.py` e a permissão na própria rota. As duas precisam valer.
- Tabela nova com dono precisa entrar na lista de `backend/app/database/session.py` e ganhar política na migração.
  `tests/test_tenant_tables.py` reprova quem esquecer.
- A matriz de `docs/security` é gerada. Rota nova exige gerar de novo.
- O catálogo é comum. Só a organização operadora escreve nele.

## Como repetir a CI do PostgreSQL

A CI define `PRESCRIPTA_DATABASE_URL` e `PRESCRIPTA_TEST_DATABASE_URL`, as duas em PostgreSQL. Só com a segunda, um teste
que depende do endereço padrão em SQLite passa aqui e reprova lá.

## Como os registros e a leitura funcionam

- O modelo publicado não muda. Cada registro guarda a versão que usou e só o autor escreve no rascunho.
- Registro restrito é lido por quem o guarda, e por mais ninguém. Quem administra só vê a contagem.
- Série é um conjunto de agendamentos comuns. Data mudada à mão sai do bloco e volta quando alguém a move com as próximas.
- A linha do tempo lê as tabelas de origem. Tipo novo entra em `care_timeline_service.py` com módulo e permissão.
- `ocr_worker.py` e `pdf_text_worker.py` rodam em processo próprio e não importam nada da aplicação. O PDFium não aceita duas
  threads: não o chame dentro da API.
- Mudou a leitura ou as regras de texto? Rode `python -m tests.reading_report` e atualize
  [os acertos medidos](../../validation/document-reading.md). O conjunto "blind" já foi visto e não serve mais como prova cega.
- Teste que grava em bloco e recusa no meio precisa de `concurrent_database`: o SQLite em memória da suíte confirma a
  transação antes da hora.

## Como o portal funciona

- `portal_accounts` é a pessoa e `portal_links` é o acesso dela a um paciente, com tipo, recorte e prazo. A sessão é outra
  tabela e outro cookie. Nada do portal usa `current_user`.
- Toda leitura passa por `portal_access.py`, que confere o vínculo a cada pedido. O portal nunca lê o prontuário direto:
  lê o que está em `portal_shares`.
- A interface manda a conta esperada em `X-Portal-Account`. Conta diferente responde 409, por causa de abas abertas.
- Mensagem nova entra pela caixa de saída (`message_outbox.py`), com texto neutro nos dois idiomas. O canal é trocado em
  `message_channels.py`. O que falta para um canal real está em [mensagens](../../operations/messages.md).
- Na demonstração do navegador, equipe e portal dividem o mesmo banco na mesma aba.

## O que começar na v1.7.0

Financeiro da clínica e cobrança do sistema, os dois simulados. Já existem planos e limites sem preço (ADR 030), serviços
da agenda e atendimentos encerrados. Não há valor, recebimento nem convênio. Nenhum dinheiro real, cartão ou preço
inventado.

## Pendências que dependem de alguém

| Tema | De quem depende |
| --- | --- |
| Exceção da `CVE-2026-146838`, até 2027-01-31 | Mantenedor. Não renovar sozinho |
| Provedor de IA real | Mantenedor, com credencial |
| Entrada por OIDC | Um provedor real para teste |
| Revisão das regras clínicas e dos dez nomes que diferem da DCB | Profissional de saúde |
| Prazos de guarda e papéis de controlador e operador | Assessoria jurídica |

## O que não fazer sozinho

Não usar dado real, não ligar cobrança ou envio, não contratar serviço pago, não criar regra clínica sem fonte e revisão,
não mudar a licença, não reescrever tag nem histórico e não abrir acesso da operação ao conteúdo das clínicas.
