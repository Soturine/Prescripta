# Como cada onda é testada

| Pergunta | Como é respondida |
| --- | --- |
| Uma organização alcança algo de outra? | Matriz gerada com cada operação da API por perfil, varredura de leituras com pessoa de fora e, no PostgreSQL, consulta sem filtro em cada tabela |
| O banco protege se a aplicação falhar? | Teste que retira o filtro da aplicação e repete o pedido |
| Tabela nova fica sem dono? | Teste compara os modelos, a lista de donos e as políticas da migração |
| A versão anterior atualiza sem perda? | Migração com dados da 1.3.1 nos dois bancos, ida e volta, e arquivo SQLite local antigo |
| A cópia de segurança restaura o isolamento? | Restauração em base vazia, com comparação de contagens e políticas |
| O fluxo funciona para uma pessoa? | E2E com duas clínicas fictícias, em tela larga e em 320 px, com axe |
| A leitura de documentos acerta quanto? | Corpus sintético em oito condições de página, com o erro que passaria em bloco contado à parte |
| O que foi digitado se perde? | Teste de queda de rede, sessão vencida e duas janelas |
| O paciente alcança o que não foi liberado? | Troca de identificadores, códigos e sessões pela API, por pessoa de fora, responsável e conta com acesso encerrado |
| Uma mensagem sai duas vezes ou na hora errada? | Relógio controlado, falha do canal, repetição da confirmação e assinatura adulterada |
| Um centavo some ou é contado duas vezes? | Divisões conferidas contra a soma, pagamentos simultâneos, pedido repetido e o livro inteiro somado antes de fechar |
| Falta de pagamento prende os dados? | Assinatura vencida e cancelada, com leitura e exportação pela tela |
| Os testes percebem um erro? | Cada proteção é quebrada em cópia descartável. Quebra não percebida vira teste |

Um teste passa a valer depois de falhar pelo motivo certo. O PostgreSQL roda a suíte inteira com o usuário comum da
aplicação. O SQLite não tem políticas de linha e não prova isolamento no banco.

Os dados são fictícios. Teste aprovado não é validação clínica nem teste de invasão independente.
