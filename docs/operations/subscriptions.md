# Assinatura das organizações

O Prescripta sabe acompanhar a assinatura que cada organização paga a quem opera a instalação. **Não há cobrança real.** Há dois
fornecedores:

- o **simulador**, ligado por padrão no ambiente local, que segue o comportamento documentado pela Stripe: aviso assinado,
  entrega repetida, chave de idempotência e estados da assinatura;
- a **Stripe em modo de teste**, com a página de pagamento dela e cartões de teste.

Isto é separado do [Financeiro](../user-guide/finance.md), que trata do dinheiro entre a clínica e os pacientes. São
tabelas, permissões e telas diferentes.

## Ligar ou desligar

| `PRESCRIPTA_BILLING_PROVIDER` | Resultado |
| --- | --- |
| vazio | Simulador no ambiente local; desligado em qualquer outro |
| `simulated` | Simulador. A API não inicia com este valor fora do ambiente local, porque ele libera plano sem pagamento |
| `stripe` | Stripe em modo de teste, também só no ambiente local. Exige chave `sk_test_` ou `rk_test_` e o segredo dos avisos |
| `off` | Ninguém contrata pela tela. O plano é definido em **Plataforma**, como antes |

## Preços

O projeto não define preço. Quem opera cadastra em **Plataforma → Assinaturas e preços**: plano, mensal ou anual, moeda,
valor e dias de teste. Em banco de demonstração aparecem três valores inventados. **Retirar** tira o preço da venda e
não muda quem já assinou por ele.

## Como o estado muda

1. A administração da organização escolhe um plano em **Organização** e vai para a página de pagamento.
2. Voltar dessa página não prova nada. O plano só muda quando o fornecedor confirma.
3. O aviso do fornecedor diz apenas que algo mudou. O sistema então pergunta o estado atual e grava a resposta. Por isso
   aviso repetido, atrasado ou fora de ordem não estraga nada.

| Situação | O que a organização consegue |
| --- | --- |
| Período de teste ou em dia | Tudo o que o plano inclui |
| O período acabou e a renovação não foi confirmada | Tudo, por mais 10 dias. Depois, consultar e exportar |
| Pagamento atrasado | Tudo, por 10 dias. A tela mostra a data |
| Depois dos 10 dias | Consultar e exportar |
| Cancelada em dia | Tudo até o fim do período pago; depois, consultar e exportar |
| Cancelada com fatura em aberto | A assinatura encerra na hora e a fatura é anulada. Vale só o que resta dos 10 dias |

Trocar para um plano mais caro vale na hora, com a diferença proporcional. Para um mais barato, ou entre mensal e anual,
vale no próximo período, e até lá dá para desistir em **Continuar no plano atual**. Em nenhum caso há exclusão de dados.

- **Pagar a fatura em aberto** leva à página do fornecedor.
- **Já paguei, conferir** pergunta ao fornecedor na hora, sem esperar o aviso.
- Só organização ativa contrata. Suspender, arquivar ou pedir a exclusão fecha a página de pagamento aberta. Com
  assinatura correndo, a exclusão é recusada até alguém cancelar.
- Depois que a assinatura acaba, definir o plano em **Plataforma** devolve a gravação. O mesmo vale com a cobrança
  desligada.

## Conferência

**Conferir com o fornecedor**, em **Plataforma**, pergunta o estado de todas as assinaturas e das páginas de pagamento
abertas, e corrige o que um aviso perdido deixou para trás. A tela também lista os avisos recebidos, quantas vezes cada um se repetiu e o que não foi
reconhecido. O conteúdo do aviso não fica guardado.

Para conferir sem depender de ninguém, deixe este comando rodando na pasta `backend`, ou agende sem `--every`:

```bash
python -m app.cli.subscriptions --every 3600
```

Cada organização é conferida em uma transação própria. Repetir não muda nada.

## Aviso do fornecedor

`POST /api/billing/webhooks/{fornecedor}`, com `simulated` ou `stripe` no lugar do fornecedor e até 100 kB. A assinatura é conferida sobre o corpo exato, com horário de
até 5 minutos. Assinatura errada ou vencida recebe 401 e não é gravada.

## Experimentar com a Stripe

Precisa de uma conta de quem opera, em modo de teste, e da Stripe CLI. Não há custo.

1. Copie a chave de teste do painel e grave `PRESCRIPTA_BILLING_PROVIDER=stripe` e `PRESCRIPTA_BILLING_STRIPE_KEY=sk_test_…` no
   `.env`. Ele não entra no Git.
2. Rode `stripe listen --forward-to localhost:8000/api/billing/webhooks/stripe`. A CLI mostra um segredo `whsec_…`: grave em
   `PRESCRIPTA_BILLING_STRIPE_WEBHOOK_SECRET`.
3. Reinicie a API, cadastre um preço em **Plataforma** e contrate em **Organização** com o cartão de teste `4242 4242 4242 4242`.
4. Para testar atraso e renovação, use um relógio de teste da Stripe.

| Situação | O que o adaptador faz |
| --- | --- |
| Preço | Registra na Stripe na primeira contratação e o reencontra depois. Um preço criado à mão no painel não libera plano |
| Plano mais caro | Cobra a diferença na hora. Cartão recusado: a assinatura fica como estava |
| Plano mais barato ou outro intervalo | Agenda para o fim do período. Cancelar ou trocar de novo desfaz a agenda |
| Encerrar devendo | Cancela e anula as faturas em aberto, porque a Stripe sozinha só para de cobrá-las |
| Sem resposta, limite de pedidos ou formato inesperado | Nada muda, e a conferência tenta de novo |
| Chave, aviso ou resposta do modo de produção | Recusado |

Para a Stripe vão o plano, o valor e o endereço da instalação. Nome, e-mail e identificador da organização não vão; o e-mail
que ela pede na página de pagamento é digitado por quem paga.

**O que foi testado:** o caminho todo contra uma Stripe de mentira com estado, e o formato de cada pedido contra o
[`stripe-mock`](https://github.com/stripe/stripe-mock) oficial, na versão `2026-12-16.endive`. **Não foi executado** com uma conta
da Stripe, nem de teste: isso depende da conta de quem opera.

## Antes de cobrar de verdade

O código recusa a chave de produção de propósito. Antes de mudar isso:

1. conta e contrato de quem opera a instalação, com credencial de teste e depois de produção em cofre;
2. um ciclo completo em modo de teste: contratar, renovar, atrasar, trocar, cancelar e perder um aviso. O Mercado Pago ficou de
   fora porque a página oficial lida não define o texto assinado;
3. nota fiscal do serviço, cancelamento e reembolso conforme a lei do país;
4. preços definidos por quem opera.
