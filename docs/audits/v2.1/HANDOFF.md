# Ponto de retomada

O ciclo da v2.0.1 à v2.1.0 termina na v2.1.0. O estado de cada critério está em [pedido, prova e estado](README.md). Como as partes
anteriores funcionam continua descrito no [ponto de retomada da v2.0.0](../saas-evolution/HANDOFF.md).

## O que mudou no funcionamento

- **E-mail.** Tudo passa por uma caixa de saída gravada no banco e sai por `python -m app.cli.messages`. Convite e senha usam
  `account_mail.py`; portal usa `message_outbox.py`. O segredo do endereço fica só como resumo, e abrir não gasta
  ([ADR 055](../../architecture/decisions.md)).
- **Conta externa.** `identity_provider.py` liga pelo emissor e identificador, nunca pelo e-mail (ADR 054). O teste usa um provedor
  de mentira em `backend/tests/identity_provider.py`.
- **Calendário.** `calendar_feed.py` responde a quem tem o endereço secreto, sem sessão. Nunca inclua ali nome de paciente nem motivo.
  Ao nascer um jeito novo de entrar ou ler sem senha, feche-o também em `AccountSecurityService.close_entries`: é o que trocar,
  recuperar e receber senha chamam.
- **Assinatura.** `billing_providers.py` é a porta e o simulador; `stripe_billing.py` é a Stripe em modo de teste (ADR 056). Mudou um
  pedido à Stripe? Rode o teste com o `stripe-mock` (`PRESCRIPTA_TEST_STRIPE_MOCK`). Ao trocar a versão da API, troque também o digest
  da imagem na CI, porque o `stripe-mock` só conhece a versão mais nova.
- **Dados de demonstração.** Os textos ficam em `seed_texts.py`, nos três idiomas. Texto novo na carga sem tradução reprova em
  `test_seed_language.py`. Uma consulta que se sobreponha a outra só falha no PostgreSQL; `test_seed_content.py` confere nos dois.
- **Roteiros da demonstração.** `frontend/demo/tours.ts`. O teste percorre todos.
- **Site.** `scripts/build_site.py` monta as três páginas. `--publish` baixa os vídeos da release de mídia e confere o sha256.
- **Vídeo.** O programa fica em [`media/`](../../../media/README.md). Mudou a tela? Monte a demonstração, `app`, `capture`, `render`,
  `validate`, e olhe a folha de quadros antes de `publish`.

## Datas e decisões que esperam o dono

| Assunto | Até quando | O que decidir |
| --- | --- | --- |
| `CVE-2026-146838` (glibc) | 2027-01-31 | Se o Debian 13 publicar o pacote, atualizar a imagem e apagar a exceção. Se não, o dono decide: a exceção não se renova sozinha, e a CI passa a reprovar |
| Uma pessoa com os dois papéis | Sem prazo | Se quem trabalha sozinho pode administrar e atender com a mesma conta |
| Conta de teste da Stripe | Sem prazo | Criar e rodar um ciclo completo. Nada é cobrado |
| Provedor de identidade de verdade | Sem prazo | Registrar o Prescripta em um provedor e repetir os testes negativos |
| Cobrança do GitHub na conta | Sem prazo | O CI da Derivanta-Engine não inicia, e o [PR 35](https://github.com/Soturine/Derivanta-Engine/pull/35) espera por ele |

## O que não fazer sozinho

- Não renovar a exceção da glibc nem desligar um gate.
- Não aceitar chave de produção da Stripe.
- Não mudar limite, dose ou gravidade de regra clínica sem fonte e revisão profissional.
- Não apagar banco de quem usa. Um banco 1.x é recusado e fica intacto; o caminho é a [transferência](../../operations/upgrade-from-1-9.md).
- Não mexer em tags e releases antigas.
