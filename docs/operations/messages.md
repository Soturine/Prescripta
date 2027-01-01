# E-mails e avisos

A API grava o que há para enviar em uma caixa de saída. Este comando envia:

```bash
cd backend
python -m app.cli.messages              # envia uma vez e termina
python -m app.cli.messages --every 60   # repete a cada 60 segundos, até ser parado
```

No Compose, ele é o serviço `messages`:

```bash
docker compose --profile mail up -d
```

Use o mesmo endereço de banco da aplicação. Dois processos ao mesmo tempo não repetem envio. A administração também pode
processar os avisos da própria organização em **Agenda → Configuração → Lembretes**.

## O que é enviado

| Mensagem | Para quem | Quando |
| --- | --- | --- |
| Convite da equipe | Quem foi convidado | Ao convidar. Vale sete dias |
| Senha nova da equipe | Quem pediu na tela de entrada | Vale uma hora e uma vez |
| Confirmação de e-mail | Quem pediu em **Segurança da conta** | Vale um dia e uma vez |
| Convite e avisos do portal | O paciente ou responsável | Convite, senha nova, horários, mensagens e documentos |

O texto sai em português, inglês ou espanhol, conforme o país e o idioma da organização. Nenhuma mensagem traz dado
clínico: ela diz que há algo para ver e leva à tela de entrada.

## Como ligar

| Variável | Para que serve |
| --- | --- |
| `PRESCRIPTA_MAIL_URL` | `smtp://usuario:senha@servidor:587` ou `smtps://usuario:senha@servidor:465` |
| `PRESCRIPTA_MAIL_FROM` | E-mail de quem envia, como `avisos@clinica.exemplo` |
| `PRESCRIPTA_PUBLIC_URL` | Endereço público da interface, usado nos endereços dos e-mails |
| `PRESCRIPTA_MESSAGE_WEBHOOK_SECRET` | Assina a confirmação de entrega. Ao menos 32 bytes. Vazio: toda confirmação é recusada |

Fora do ambiente local a API não inicia se faltar o remetente ou o endereço público, e o envio por `smtp://` exige
STARTTLS com certificado válido. Caracteres especiais na senha precisam do código de URL: `@` vira `%40`.

| Ambiente | `PRESCRIPTA_MAIL_URL` | O que acontece |
| --- | --- | --- |
| Local | vazio | O envio é simulado, e a tela diz isso |
| Local | preenchido | O e-mail sai de verdade |
| Fora do local | vazio | Não há e-mail. O convite aparece como endereço para copiar, e a senha nova é com a administração |
| Fora do local | preenchido | O e-mail sai de verdade |

SMS e WhatsApp continuam só simulados. Fora do ambiente local eles não são oferecidos.

### Ver os e-mails sem enviar nada

```bash
PRESCRIPTA_MAIL_URL=smtp://mailbox:1025 PRESCRIPTA_MAIL_FROM=avisos@prescripta.test \
  docker compose --profile mail --profile mailbox up -d
```

A caixa de correio abre em `http://localhost:8025`, só nesta máquina, e é apagada quando o serviço para.

## O que acontece com cada mensagem

| Situação | Significado |
| --- | --- |
| Na fila | Espera a hora, o fim do silêncio ou uma nova tentativa |
| Aceito pelo canal | O servidor de e-mail recebeu. Ainda não há confirmação de entrega |
| Entregue | O canal confirmou |
| Não saiu | Acabaram as tentativas, o prazo passou ou o endereço não existe |
| Descartado | A pessoa desligou o canal, perdeu o acesso, ou o assunto deixou de valer, como um horário que mudou |

Uma falha de rede no fim do envio pode repetir a mensagem. O `Message-ID` é o mesmo, e a maioria dos servidores descarta
a repetida.

**Tentar de novo** aparece para o que não saiu. Endereço inexistente não tem nova tentativa. Telefone, a pessoa troca no
portal. E-mail é o login: se ele estiver certo, a pessoa desliga e liga de novo o aviso por e-mail. Se mudou, a recepção encerra o
acesso e convida de novo.

Só a recusa do destinatário conta como endereço inexistente. Quando o servidor recusa o envio por outro motivo, como remetente
sem permissão, a mensagem é tentada de novo.

O SMTP aceita a mensagem e não conta se ela chegou à caixa da pessoa. Devoluções chegam ao remetente, e o Prescripta não
as lê.

## Confirmação de entrega

Um fornecedor que confirma entregas chama `POST /api/messages/receipts` com o corpo
`{"event_id": "...", "message_ref": "...", "status": "delivered"}`. O estado pode ser `delivered`, `failed` ou
`invalid_address`. Dois cabeçalhos são obrigatórios:

- `X-Message-Timestamp`: segundos desde 1970;
- `X-Message-Signature`: HMAC-SHA-256, em hexadecimal, de `<timestamp>.<corpo exato>` com o segredo.

Assinatura errada ou com mais de cinco minutos recebe 401. O mesmo `event_id` só conta uma vez.

## Antes de enviar a pessoas reais

Ligar o servidor é uma variável. Antes disso, quem opera precisa de:

1. domínio próprio com SPF, DKIM e DMARC, para o e-mail não cair no lixo nem ser imitado;
2. contrato com o fornecedor do servidor, com papéis de controlador e operador definidos;
3. senha do servidor em cofre, nunca no repositório;
4. textos revisados por quem responde pela privacidade da clínica;
5. teste com endereços da própria equipe, limite de envio e alguém que leia as devoluções.
