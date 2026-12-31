# Leitura de documentos: o que foi medido

Quanto a leitura acerta em cada tipo de página, e onde ela erra. Os números saem de
`python -m tests.reading_report`, na pasta `backend`, e estão completos em
[document-reading-results.json](document-reading-results.json). Medição de 2026-12-31, com a v1.5.0.

**Não é avaliação clínica.** São textos inventados por quem escreveu as regras, transformados em imagem por programa.
Um digitalizador real tem carimbo, dobra, sombra e letra de mão, e o resultado será pior.

## Como foi medido

1. Cada texto do conjunto vira uma página de PDF, com o que se espera que a leitura proponha.
2. A página é usada como PDF com texto e como imagem, com um defeito por vez.
3. Ela passa pela mesma leitura e pelas mesmas regras da aplicação.
4. Precisão é quanto do proposto estava certo. Recuperação é quanto do esperado foi proposto.

São 87 páginas de uma coluna, 14 de duas colunas e 5 tabelas de exames, em português, inglês e espanhol. Elas incluem
negação, uso passado, dúvida e doença de parente.

## Resultado

Precisão / recuperação de todos os itens:

| Página | Uma coluna | Duas colunas | Tabela de exames |
| --- | --- | --- | --- |
| PDF com texto | 100% / 100% | 100% / 100% | 100% / 100% |
| Digitalizado a 300 ppp | 100% / 100% | 100% / 100% | 100% / 100% |
| 200 ppp | 100% / 100% | 100% / 100% | 100% / 100% |
| 200 ppp, com sujeira | 100% / 100% | 100% / 100% | 94% / 92% |
| 200 ppp, torto 2° | 100% / 99% | 98% / 98% | 96% / 96% |
| 200 ppp, de cabeça para baixo | 100% / 100% | 100% / 100% | 100% / 100% |
| 100 ppp | 98% / 98% | 98% / 98% | 94% / 94% |
| 60 ppp, com sujeira | ilegível | ilegível | ilegível |

As 44 páginas de 60 ppp foram declaradas ilegíveis, sem nenhum item proposto. É o resultado desejado: a pessoa abre o
original.

## O que passaria sem ser conferido

A tela deixa fora do "marcar todos" cada item de imagem com número ou palavra em dúvida. Dos 12 itens errados, dois não
teriam esse aviso:

| Página | Lido | Era |
| --- | --- | --- |
| 100 ppp | contraste lodado | contraste iodado |
| 100 ppp | DM | DM2 |

Por isso o item sempre mostra o trecho e a página, e alguém precisa aceitar. Todos os números errados pediram conferência
própria, como "41,2" no lugar de "11,2".

A primeira medição mostrou um erro pior: um cisco lido como "|" juntou as duas colunas, separou "No toma" de "ibuprofeno" e o
remédio negado apareceu como em uso. Cisco solto agora é descartado antes de montar as colunas.

## Formulário de pergunta e resposta

O leitor deixava de lado a coluna das respostas quando ela ficava longe das perguntas. Em 198 linhas de formulários
fictícios a 200 ppp, 94 perdiam a resposta sem aviso. Com uma segunda leitura de cada página, nenhuma perde. A 100 ppp,
16 das 198 linhas ainda saem com algum erro.

## Limites da medição

- Os 100% dizem que as regras cobrem os casos escritos aqui, não que cobrem um laudo qualquer.
- Parte dos textos foi separada para teste cego. Um erro visto nela mudou uma regra, então ela já não é cega.
- Há poucos exames nas páginas de duas colunas: um erro muda muito a porcentagem.
- Não foi testado com documento real, e não deve ser.
