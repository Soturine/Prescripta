# Portal do paciente, lado da clínica

O portal é um endereço separado em que o paciente pede horário, lê o que foi liberado, manda exames e faz pedidos sobre
os próprios dados. A tela **Portal do paciente** é onde a equipe cuida disso. Cada pessoa vê só as abas do seu perfil.

![Acessos de um paciente fictício ao portal](../assets/current/pt-BR/portal-access.webp)

| Aba | Quem usa |
| --- | --- |
| Acessos | Recepção |
| Pedidos sobre dados | Recepção e quem atende |
| Avisos enviados | Recepção e administração |
| Arquivos recebidos | Quem atende |
| Regras e termos | Administração |

## Convidar alguém

1. Em **Acessos**, procure o paciente. O cadastro precisa da data de nascimento.
2. Diga quem vai entrar: o próprio paciente, um responsável legal ou uma pessoa autorizada por ele.
3. Para outra pessoa, escreva em que o acesso se baseia, até quando vale (no máximo um ano) e o que ela vê.
4. **Criar convite** mostra um link. Ele aparece uma vez, vale 7 dias e o sistema não envia: entregue à pessoa.

Parentesco sozinho não basta. Confira o documento. Quando o motivo do acesso acabar, use **Encerrar acesso**: vale na
hora, em todos os aparelhos.

**Criar link de senha** ajuda quem esqueceu a senha e não recebe e-mail. Confirme quem é antes de entregar. O paciente
vê, na conta dele, que a senha foi trocada com um link da clínica. Esse aviso continua ali mesmo se a senha mudar de novo.
O e-mail do acesso não muda: se estiver errado, encerre o acesso e convide de novo.

## Aprovar um pedido de horário

Em **Agenda → Pedidos** estão todos os pedidos que esperam resposta, de qualquer unidade e data. Cada um já segura a
vaga. Toque em **Responder** e escolha **Aprovar pedido** ou **Cancelar horário**. Um pedido que ninguém respondeu até a
hora marcada sai da lista, e o paciente lê que ficou sem resposta. A administração escolhe em **Regras e termos** quais serviços podem ser pedidos.

## Liberar conteúdo

![Janela que mostra quem vai ler antes de liberar um documento fictício](../assets/current/pt-BR/portal-release.webp)

Nada vai para o portal sozinho. Quem atende libera de três lugares:

- **Registro assinado:** botão **Liberar no portal** no alto do registro.
- **Documento:** o mesmo botão na linha do documento, na ficha do paciente.
- **Orientação:** em **No portal do paciente**, na ficha, escreva um texto próprio para ele.

Antes de confirmar, decida se responsáveis e pessoas autorizadas também veem. O padrão é não. Um adolescente pode ter
contado algo em sigilo. A janela diz o nome de quem vai ler e quais campos ficam de fora. Quem ganhar acesso depois
também encontra o que já estiver liberado para o seu tipo de acesso.

A lista **No portal do paciente** mostra quem vê cada item, se já foi aberto, quais campos reservados ficaram de fora e
se o registro ganhou complemento depois. Nesse caso, **Liberar a versão atual**, no alto do registro, troca a antiga pela
nova. **Retirar** impede novas leituras. Não apaga o que já foi baixado.

Quem liberou pode retirar mesmo depois que o atendimento termina. A recepção também retira, em **Acessos → O que está
liberado**. Ali o título não aparece, porque ele pode revelar algo de saúde.

Registro restrito da psicologia não pode ser liberado. Escreva uma orientação no lugar.

## Conferir arquivos recebidos

Abra o PDF antes de guardar. Confira se é da pessoa certa e se o nome ajuda a achar depois. Ao guardar, ele vira um
documento do prontuário, ainda sem nenhum dado extraído. Quem só lê o prontuário pode abrir e recusar, mas não guardar.
Ao recusar, o motivo que você escreve aparece para o paciente.

## Responder pedidos sobre dados

Escolha um responsável e responda. Responder não muda nem apaga dado: faça a mudança antes, no lugar certo. Pedido de
exclusão precisa respeitar o prazo de guarda do prontuário, que é uma decisão jurídica da clínica.

## Avisos e autorizações

Um **aviso** precisa ser lido antes de a pessoa ver os dados. Uma **autorização** pode ser recusada ou desfeita sem perda
de acesso. Publicar outra versão guarda a anterior e pede nova resposta. **Quem respondeu** mostra cada nome e data. O texto é da clínica e precisa de revisão
jurídica. Marcar "li" registra ciência; não é assinatura com validade legal.

## Limites

- O e-mail só sai com servidor configurado. SMS e WhatsApp são simulados. Veja [mensagens](../operations/messages.md).
- A posse do e-mail só é confirmada quando o convite é aberto pelo endereço recebido por e-mail. Sem isso, a data de nascimento e a
  entrega em mãos fazem esse papel.
- O sistema não confere documento de responsável e não encerra o acesso quando o paciente faz 18 anos. Use o prazo.
- O portal não serve para urgência, e ele diz isso ao paciente.

Decisões: [ADR 038 a 041](../architecture/decisions.md#adr-038--o-paciente-tem-conta-própria-fora-das-contas-da-equipe).
