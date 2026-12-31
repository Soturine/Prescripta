# Histórico e documentos clínicos

Um laudo entra no prontuário sintético em três passos: o arquivo é guardado como chegou, os itens
citados são propostos com o trecho de origem, e uma pessoa aceita ou rejeita cada um.

## Formatos

| Formato | O que acontece |
| --- | --- |
| PDF com texto | Texto lido página a página |
| PDF digitalizado | A página é sinalizada. Se o servidor tiver a leitura de imagem, alguém pode pedir para lê-la |
| Texto colado | Até 20 mil caracteres |
| JSON estruturado pela API | Guardado com hash estável, sem depender da ordem das chaves |

O limite do arquivo é 10 MB. A leitura vai até 300 páginas ou 500 mil caracteres; o que passar disso
aparece na tela como não lido.

## Segurança do arquivo

- O tipo é conferido pelo conteúdo, não pela extensão.
- PDF com senha, com arquivo anexado ou malformado é recusado sem deixar registro parcial.
- A leitura roda em outro processo, com tempo máximo de 25 segundos. No Linux há também limite de
  memória, CPU e arquivos abertos.
- Scripts, links e formulários do PDF não são executados.
- O original fica no banco com SHA-256, isolado por instituição e por paciente.

Não há antivírus embutido. Uma implantação real precisa acrescentar um.

## Página digitalizada

A leitura de imagem roda no próprio servidor e só quando alguém escolhe **Ler páginas digitalizadas**. Ela aceita texto
impresso em português, inglês e espanhol, folha torta ou de cabeça para baixo.

- O texto lido vira proposta como qualquer outro, marcado como vindo de imagem.
- Item com número, ou com dúvida nele ou na palavra que o nega ou responde, precisa ser marcado um a um. O motor pode perder uma vírgula
  sem perceber: "1,2" vira "12".
- Página ilegível é declarada na tela. O texto dela não é aproveitado em parte.
- O pedido lê até 30 páginas em 40 segundos. O que não couber continua pendente e pode ser pedido de novo.
- Um item revisado antes não muda.

Quem instala precisa dos dados de idioma: `python -m app.cli.ocr_data`, na pasta `backend`. O `setup` e a imagem do
contêiner já fazem isso. Os acertos medidos estão em [leitura de documentos](../validation/document-reading.md).

## Avisos sobre o documento

Antes da lista de itens, a tela mostra o que pode indicar engano:

- o nome escrito no documento não bate com o do paciente;
- o documento nega algo que está no prontuário, ou afirma e nega a mesma coisa;
- outro documento do paciente tem o mesmo texto, mesmo que o arquivo seja diferente;
- a página foi lida como colunas ou veio de imagem.

Nenhum aviso aceita ou recusa item.

## Extração

A extração local usa regras e não depende de IA. Ela procura alergias, medicamentos, condições,
exames, reações adversas, gravidez e fatores de saúde mental em português, inglês e espanhol, e guarda
para cada item a página e o trecho. Frase cortada pela largura da coluna é lida inteira.

O texto em volta muda o significado, então cada item recebe uma leitura:

| No texto | Leitura | Proposto? |
| --- | --- | --- |
| "Alergia a dipirona" | afirmado | sim |
| "Alergias:" seguido de uma lista | afirmado, um por linha | sim |
| "Nega alergia a dipirona" | negado | não |
| "Mãe com diabetes" | familiar | não |
| "Usou sertralina em 2019" | passado | como uso anterior |
| "Suspeita de asma" | incerto | não |

O que não foi proposto continua visível em **Citados, mas não propostos**.

Exames mantêm o número e a unidade como estão no documento. Uma data ao lado do nome do exame não é
lida como resultado.

Se houver um provedor de IA local autorizado, ele pode propor itens. Cada proposta é conferida contra
o texto antes de aparecer. Texto de paciente não é enviado a provedor externo.

## Revisão

Nada vem marcado. Itens não marcados são registrados como rejeitados. O registro guarda autor, data,
observação e a lista dos dois lados.

Só o que foi aceito chega à checagem, aos relatórios e ao contexto da IA. Uma nova extração do mesmo
documento não apaga o que já foi aceito. Se duas pessoas revisarem ao mesmo tempo, a segunda recebe um
aviso de conflito.

## Limites

- Letra de mão, carimbo e tabela com células mescladas não são lidos.
- As regras reconhecem frases comuns nos três idiomas. Uma redação incomum pode não gerar proposta, por
  isso o original fica sempre disponível.
- As listas de termos são demonstrativas e não têm validação clínica.
