# Financeiro da clínica

O **Financeiro** registra o que a clínica cobra dos pacientes, o que recebe e o que paga. Nenhum dinheiro passa pelo
sistema: ele anota o que já aconteceu no banco, no caixa ou na maquininha.

Não confunda com a **Assinatura do Prescripta**, em **Organização**: lá está o que a clínica paga pelo sistema.

![Cobrança fictícia paga em parte, com o histórico](../assets/current/pt-BR/finance-charge.webp)

| Aba | Para quê | Quem vê |
| --- | --- | --- |
| A cobrar | Atendimentos da agenda que ainda não viraram cobrança | Recepção e administração |
| Cobranças | Receber, ver recibo, acompanhar vencidas | Recepção e administração |
| Crédito | Dinheiro deixado adiantado | Recepção e administração |
| Pacotes | Várias sessões em uma cobrança só | Recepção e administração |
| A pagar | Despesas e repasse a quem atendeu | Administração |
| Conciliação | Conferir com o extrato do banco | Administração |
| Preços | Tabela por serviço, com data de início | Administração |
| Relatório e fechamento | Totais, arquivo para o contador e fechamento | Administração |

## Antes de começar

1. Em **Preços**, escolha a moeda. Trocar a moeda apaga os preços e o extrato já trazidos, porque eles eram da moeda
   anterior. Depois do primeiro lançamento ela não muda mais.
2. Dê um preço a cada serviço. O preço novo vale a partir da data escolhida e não altera o que já foi cobrado.

## Cobrar e receber

1. Em **A cobrar**, marque os atendimentos de uma pessoa e escolha **Criar cobrança**.
2. Na cobrança, informe valor, forma e data e escolha **Registrar recebimento**. Pode receber em partes.
3. **Ver recibo** abre o comprovante para imprimir. É um recibo interno. **Não é nota fiscal.**

A recepção cobra sempre pelo preço da tabela. Desconto, item avulso e outro valor dependem da administração.

No campo **Referência** cabe o código da transação. Número de cartão é recusado.

Serviço com preço zero não aparece em **A cobrar**.

## Corrigir um erro

Nada se apaga. Cada correção entra como uma linha nova, com motivo, e a original continua no histórico.

| O que aconteceu | O que fazer |
| --- | --- |
| Devolvi dinheiro ao paciente | **Estornar** no recebimento, no todo ou em parte. A cobrança reabre nesse valor |
| Quero perdoar uma parte | **Dar abatimento** na cobrança |
| Abatimento, crédito ou pagamento lançado errado | **Desfazer** na própria linha |
| Cobrança errada, sem recebimento | **Cancelar cobrança**. O atendimento volta para **A cobrar** |
| Cobrança errada, com recebimento | Estorne antes e cancele depois |

## Pacotes

**Vender pacote** gera uma cobrança com o total das sessões. Quando o paciente é atendido, use **Usar pacote** em
**A cobrar**, no lugar de cobrar de novo. **Devolver sessão** desfaz o uso.

## Repasse

Defina o percentual de cada profissional em **A pagar → Percentuais de repasse**. **Calcular** mostra, atendimento por
atendimento, o que entra. Só contam atendimentos realizados e pagos por inteiro. Se um pagamento for estornado depois do
repasse, o valor é descontado no próximo. Quem saiu da clínica continua na lista enquanto houver atendimento registrado.

## Conferir com o banco

Em **Conciliação**, traga o extrato em CSV com data, valor e descrição. O sistema sugere lançamentos de mesmo valor em
datas próximas, e uma pessoa confirma. Nada é ligado sozinho. Trazer o mesmo arquivo outra vez não duplica linhas.

- Com mais de uma conta no banco, preencha **Conta do banco** com o mesmo nome todas as vezes.
- Se o arquivo tem uma coluna que diz débito ou crédito, ela define o sinal do valor. Linha que não dá para entender
  recusa o arquivo inteiro e diz qual é.
- Número de cartão que o banco escreveu na descrição aparece como `••••`.

## Fechar o mês

**Fechar período** impede lançamentos com data dentro dele. Antes, o sistema soma o livro inteiro e só fecha se tudo
conferir. Depois de fechar, uma correção entra com data posterior. **Reabrir último período** pede motivo.

**Baixar para o contador** traz data, contas, valor, forma e nome de quem pagou. Não traz o serviço nem os motivos
escritos, porque eles diriam algo da saúde da pessoa. O download fica na auditoria.

## O que não existe

- nota fiscal, guia de convênio, cálculo de imposto e contabilidade fiscal;
- cobrança automática, boleto, link de pagamento e leitura direta da conta do banco;
- mais de uma moeda na mesma organização.
