# Estoque de insumos

O **Estoque de insumos** cuida de luvas, gaze e outros materiais de uso da clínica, por lote e validade. O cadastro é
separado do de medicamentos: nada daqui entra na checagem de uma prescrição.

![Itens de estoque fictícios, um deles abaixo do mínimo](../assets/current/pt-BR/stock.webp)

| Quem | O que faz |
| --- | --- |
| Enfermagem | Vê os itens e registra a retirada |
| Farmácia e administração | Também cadastra, dá entrada, descarta, conta e desfaz |

## No dia a dia

1. **Novo item** cria o cadastro, com código, unidade e quantidade mínima.
2. **Entrada** soma um lote. Informe a validade quando houver.
3. **Retirar** tira primeiro do lote que vence antes. Lote vencido não sai para uso.
4. **Descartar** tira de um lote escolhido, com motivo. É assim que um lote vencido sai.
5. **Contagem** acerta o lote com o que foi contado na prateleira. A diferença fica no histórico.

O saldo nunca fica negativo. Se duas pessoas retiram ao mesmo tempo, a segunda recebe o aviso do que sobrou.

Um lançamento errado se corrige com **Desfazer**, que acrescenta o movimento contrário. Nada é apagado. Se o erro foi na
validade do lote, desfaça a entrada e dê entrada de novo, com o mesmo código e a data certa.

## O que não existe

Compras, fornecedores, custo por item, código de barras e baixa automática pelo atendimento.
