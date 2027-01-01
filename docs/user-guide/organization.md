# Organização, convites e troca de clínica

Cada clínica ou consultório é uma organização. Pacientes, agenda, equipe e auditoria de uma não aparecem na outra,
mesmo para quem trabalha nas duas.

## Trocar de organização

Abra o menu do seu nome e escolha a outra organização. A página recarrega com o papel e as permissões que você tem lá.
Só aparecem as organizações em que você tem vínculo.

## Convidar alguém

1. Em **Acessos e perfis**, escolha **Convidar pessoa** e informe nome, e-mail e papel.
2. Copie o endereço que aparece. Ele só é mostrado uma vez.
3. Envie por um canal seguro. Se a instalação tiver servidor de e-mail, o convite também vai por e-mail.

O convite vale 7 dias e funciona uma vez. Um convite novo para o mesmo e-mail cancela o anterior.

Quem recebe abre o endereço e cria a senha. Se já tiver conta no Prescripta, usa a senha e o código que já tem.
Se a senha atual foi criada por outra pessoa, a tela pede uma nova, que passa a valer em todas as organizações.

## Ver módulos e limites

**Organização** mostra os módulos ativos e o uso de cada limite. Quem opera a instalação muda o plano. Passar do limite
só impede incluir mais; nada é apagado.

## Assinatura do Prescripta

Mostra o plano que a organização paga pelo sistema, a data de renovação e as faturas. **O pagamento é simulado:** nenhum
dinheiro se move e nenhum cartão é pedido.

- Escolher um plano abre a página de pagamento. O plano muda quando o pagamento é confirmado, não ao voltar dela.
- Plano mais caro vale na hora. Mais barato, no próximo período. Antes de trocar, a tela lista os módulos que deixam de
  aparecer e os limites que já estão acima.
- Se um pagamento falhar, dá para trabalhar por mais 10 dias. Depois, só consultar e exportar.
- Cancelar vale para o fim do período pago. Nada é apagado, e a exportação continua liberada.

O que a clínica cobra dos pacientes fica no [Financeiro](finance.md).

## Conectar outro sistema

1. Quem atende pede a conexão em **Segurança da conta**, com finalidade, prazo e o que o sistema poderá fazer. O código aparece uma
   vez.
2. A administração confere e aprova aqui, em **Organização**. Sem isso, o código não funciona.
3. Para encerrar, qualquer uma das duas pessoas escolhe **Encerrar**. Vale na hora.

O outro sistema vê só os pacientes de quem pediu. O que ele envia fica em **Importações clínicas** até alguém decidir item por
item. Detalhes para a equipe técnica em [conectar outro sistema](../interoperability/connecting.md).

## Levar os dados

Em **Organização**, **Exportar tudo** pede a sua senha e baixa um ZIP com todos os registros e documentos. Os registros restritos
da psicologia saem sem o texto. O arquivo não é cifrado. Guarde em local seguro.

Para mudar de instalação, existe outro arquivo, que só quem opera gera. Veja
[transferir uma organização](../operations/organizations.md).

## Encerrar a organização

O pedido deixa tudo em modo de leitura por 30 dias e pode ser desfeito. Depois do prazo, quem opera a instalação faz a
exclusão. **Exporte antes.** A lei exige guardar prontuário por muitos anos, e o prazo varia conforme a profissão. O
sistema não verifica essa obrigação.

## Mensagens comuns

| Mensagem | O que fazer |
| --- | --- |
| Este módulo não está ativo na organização | Peça a quem opera a instalação para ligar o módulo |
| A organização está em modo de leitura | O teste acabou, a assinatura terminou ou está sem pagamento, houve suspensão ou há um pedido de exclusão aberto |
| Convide outra pessoa para a administração antes desta mudança | A organização não pode ficar sem quem a administre |
