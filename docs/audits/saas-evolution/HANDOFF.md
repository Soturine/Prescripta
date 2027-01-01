# Ponto de retomada

Atualizado em 2026-12-31, com a v1.8.0 publicada e a v1.9.0 em validação no ramo `feat/mobile-extensibility`. Para quem for
continuar o trabalho, pessoa ou agente.

A v1.8.0 saiu do commit `659ae2bb610e4db62690e707c8f9f46dddc3c9c9`, com a execução 53073054656 de Qualification.

## Estado

| Onda | Situação |
| --- | --- |
| v1.4.0: várias organizações na mesma instalação | Concluída. [Pedido e entrega](README.md) |
| v1.5.0: prontuário por profissão e agenda avançada | Concluída. [Pedido e entrega](README.md) |
| v1.6.0: portal do paciente e comunicação | Concluída. [Pedido e entrega](README.md) |
| v1.7.0: financeiro, assinatura simulada e estoque | Concluída. [Pedido e entrega](README.md) |
| v1.8.0: outros países, outros sistemas e implantação | Concluída. [Pedido e entrega](README.md) |
| v1.9.0: celular, PWA e extensões | Código pronto, em validação no ramo `feat/mobile-extensibility`. [Pedido e entrega](README.md) |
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

## Como o dinheiro funciona

- `finance_ledger.py` é a única porta de lançamento e trava a linha de configuração da organização antes de gravar.
  Saldo guardado em cobrança ou conta é conferido contra o livro em **Fechamento**.
- Valor é inteiro na menor unidade. As casas vêm da moeda (`EXPONENTS`). Moeda nova entra ali, no schema e na tela.
- `subscription_service.py` só muda o plano em `_apply`, a partir de uma consulta ao fornecedor. `catch_up` consulta a
  assinatura e as páginas abertas; a conferência e o botão da tela usam a mesma função.
- Um fornecedor real implementa `Provider` em `billing_providers.py`. O que falta está em
  [assinaturas](../../operations/subscriptions.md).
- A sessão do banco vem de `DbSession`, em `backend/app/database/session.py`. Não declare outra: a gravação precisa
  terminar antes da resposta.

## Como países, conexões e implantação funcionam

- `country.py` guarda os perfis. Perfil mudado sobe `PROFILES_VERSION`. O país não escolhe idioma sozinho nem torna documento
  obrigatório.
- Regra de outro país entra em `coverage.not_evaluated` como `source_jurisdiction`. É isso que impede resultado favorável.
- Conexão nova passa por `connection_with(escopo, módulo)`. Escopo novo entra em `NEEDS`, com a permissão da pessoa. Nenhuma
  rota de conexão usa `current_user`.
- `scripts/simulate_ehr.py` e `scripts/smart_sandbox.py` são o outro lado nos testes. Mudou o contrato? Rode os dois. Para o
  validador oficial da HL7, use `simulate_ehr.py --save` e a versão 7.0.11.
- A transferência leva toda tabela com dono, menos `LEFT_BEHIND`, e o que está em `CATALOG`. Tabela nova já entra. Campo novo da
  organização que não valha em outra instalação precisa ser limpo em `receive`.
- `scripts/staging.sh drill` cria e apaga o próprio ambiente. Precisa de Docker e leva cerca de quatro minutos.
- Schema de leitura não confere o que está gravado. Uma linha ruim derruba a lista inteira (INT-26). Quem confere é a escrita,
  e o que chega por importação passa pelas mesmas regras, em `_as_typed`.
- Na CI, passo com `| tee` precisa de `shell: bash` escrito. Sem isso, a falha do primeiro comando se perde.

## Como o aplicativo, os avisos e os pacotes funcionam

- `sw.js` guarda só a página que diz que não há conexão. Não acrescente nada ali, nem leitura da API. `installable.spec.ts` lista
  tudo o que o navegador mantém.
- Ação pedida sem rede falha na hora, pela configuração de `network.ts`. Não use `networkMode` que espere a volta. ADR 052.
- Tela nova que mostra erro no lugar do conteúdo usa `nothingToShow`, de `network.ts`. Rede caída mantém o que já foi lido;
  recusa do servidor tira da tela.
- Aviso para outro sistema nasce na mesma transação da mudança, em `_queue`, e sai em outro processo, `app.cli.webhooks`. O envio
  acontece fora de qualquer transação, e o acesso é conferido de novo na hora de sair.
- Evento novo entra em `WebhookEvent` e declara o escopo em `SCOPE_FOR`; a permissão vem de `NEEDS`, das
  conexões. O aviso leva referência, nunca dado.
- Em `outbound_http.py`, `status_only=True` tem prazo total e não lê o corpo da resposta.
- Pacote de modelos é dado, nunca código. Campo novo passa pela mesma conferência do editor de modelos. ADR 053.

## O que começar na v2.0.0

Reler o mandato antes. É consolidação, não tela nova:

- ensaio de atualização desde a v1.3.1, com registros, cópia e restauração;
- código sem uso: adaptadores e portas FHIR antigos, `TimelineEventCreate`, `MockHospitalAdapter` e `CovariateDefinitionModel`.
  Conferir cada um antes de apagar;
- tabela de ambientes locais repetida em `safe_url.py` e `config.py`;
- resposta 500 não tratada sai sem cabeçalho CORS, e a interface a mostra como falha de rede;
- com SQLite, a API devolve alguns horários sem fuso. A interface já os lê como UTC; falta a própria API escrever o fuso;
- a tela de auditoria mostra códigos internos em Status, Recurso e Marcadores, e não diz quem entrou;
- matriz por implantação, perfil e país, com prova por teste ou commit;
- relatório final com os dez itens da seção 8.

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
