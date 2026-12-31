# Assinatura das organizações

O Prescripta sabe acompanhar a assinatura que cada organização paga a quem opera a instalação. **Não há cobrança real.** O único
fornecedor ligado é um simulador, que segue o comportamento documentado pela Stripe: aviso assinado, entrega repetida,
chave de idempotência e estados da assinatura.

Isto é separado do [Financeiro](../user-guide/finance.md), que trata do dinheiro entre a clínica e os pacientes. São
tabelas, permissões e telas diferentes.

## Ligar ou desligar

| `PRESCRIPTA_BILLING_PROVIDER` | Resultado |
| --- | --- |
| vazio | Simulador no ambiente local; desligado em qualquer outro |
| `simulated` | Simulador. A API não inicia com este valor fora do ambiente local, porque ele libera plano sem pagamento |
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

## Aviso do fornecedor

`POST /api/billing/webhooks/{fornecedor}`, com até 100 kB. A assinatura é conferida sobre o corpo exato, com horário de
até 5 minutos. Assinatura errada ou vencida recebe 401 e não é gravada.

## Antes de ligar um fornecedor real

O adaptador entra em `backend/app/services/billing_providers.py`. Antes dele:

1. conta e contrato de quem opera a instalação, com credencial de teste e depois de produção em cofre;
2. leitura da documentação vigente do fornecedor. A assinatura e os eventos da Stripe e do Asaas já têm teste com
   exemplos montados a partir da documentação oficial, sem chamada real. O caminho da fatura até a assinatura na
   Stripe não foi confirmado, e o Mercado Pago ficou de fora porque a página oficial lida não define o texto assinado;
3. nota fiscal do serviço, cancelamento e reembolso conforme a lei do país;
4. preços definidos por quem opera;
5. uma tarefa periódica que chame a conferência.
