# Laudos e documentos

Em **Pacientes**, abra uma pessoa e vá até **Documentos clínicos**. Ali você anexa um laudo, lê os itens
encontrados e decide o que entra no prontuário sintético. Os limites técnicos estão em
[histórico e documentos](../product/patient-history-and-documents.md).

![Revisão de um laudo fictício com o trecho de origem de cada item](../assets/current/pt-BR/document-review.webp)

## Anexar e extrair

1. Escolha **Arquivo PDF** ou **Texto**.
2. Dê um título e escolha **Anexar documento**.
3. Escolha **Extrair itens**.

A extração usa regras, sem IA. Cada item mostra o trecho e a página de onde saiu.

## Ler uma página digitalizada

Página que é só imagem aparece como não lida. Se o botão **Ler páginas digitalizadas** estiver na tela, use-o: a leitura
leva alguns segundos por página e os itens são extraídos em seguida.

Compare com o original. A leitura troca letras e perde vírgulas, e o sistema nem sempre percebe. Item com número ou com
palavra duvidosa traz um aviso e só pode ser marcado sozinho.

## Revisar

1. Leia os avisos do alto. Nome diferente do paciente vem em vermelho: confirme de quem é o documento.
2. Leia o trecho de cada item.
3. Marque só o que o documento confirma sobre o paciente hoje. Tudo começa desmarcado.
4. Escolha **Registrar**. O botão informa quantos itens serão aceitos.

O que ficar desmarcado é registrado como rejeitado e não entra em checagens, relatórios nem no contexto
do paciente.

**Citados, mas não propostos** lista o que o texto nega, atribui a um familiar ou descreve como passado.
Por exemplo, "nega alergia a dipirona" não vira alergia.

## Depois do aceite

Um item aceito passa a valer na próxima checagem. Uma alergia aceita pode bloquear uma prescrição, e o
resultado mostra a regra e a origem.

Extrair de novo não muda o que já foi aceito.

## Quando o sistema não lê

- Página ilegível, escrita à mão ou com carimbo por cima: é sinalizada e precisa ser lida por você.
- Servidor sem a leitura de imagem: a tela avisa quantas páginas não foram lidas.
- PDF protegido por senha ou danificado: recusado, com o motivo.
- Linha que as regras não reconhecem: aparece como observação para você decidir.

Use somente documentos fictícios.
