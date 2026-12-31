# Mensagens do portal

A API grava os avisos em uma caixa de saída. Este comando envia o que está nela:

```bash
cd backend
python -m app.cli.messages              # envia uma vez e termina
python -m app.cli.messages --every 60   # repete a cada 60 segundos, até ser parado
```

Use o mesmo endereço de banco da aplicação. Dois processos ao mesmo tempo não repetem envio. Organização suspensa ou sem
o módulo do portal é pulada. A administração também pode processar os avisos da própria organização em
**Agenda → Configuração → Lembretes**.

Hoje o único canal é um simulador: nada sai da máquina. Por isso o Compose não inicia este comando.

## Configuração

| Variável | Para que serve |
| --- | --- |
| `PRESCRIPTA_PUBLIC_URL` | Endereço público da interface, usado no link de senha nova. Fora do ambiente local, precisa ser `https`. Vazio: usa a primeira origem de `PRESCRIPTA_CORS_ORIGINS` |
| `PRESCRIPTA_MESSAGE_WEBHOOK_SECRET` | Assina a confirmação de entrega. Ao menos 32 bytes. Vazio: toda confirmação é recusada |

## O que acontece com cada aviso

| Situação | Significado |
| --- | --- |
| Na fila | Espera a hora, o fim do silêncio ou uma nova tentativa |
| Aceito pelo canal | O canal recebeu. Ainda não há confirmação de entrega |
| Entregue | O canal confirmou |
| Não saiu | Acabaram as cinco tentativas, passaram três dias ou o endereço não existe |
| Descartado | A pessoa desligou o canal, perdeu o acesso, ou o assunto deixou de valer, como um horário que mudou |

**Tentar de novo** aparece para o que não saiu. Endereço inexistente não tem nova tentativa. Telefone, a pessoa troca no
portal. E-mail é o login: a recepção encerra o acesso e convida de novo.

## Confirmação de entrega

O fornecedor chama `POST /api/messages/receipts` com o corpo
`{"event_id": "...", "message_ref": "...", "status": "delivered"}`. O estado pode ser `delivered`, `failed` ou
`invalid_address`. Dois cabeçalhos são obrigatórios:

- `X-Message-Timestamp`: segundos desde 1970;
- `X-Message-Signature`: HMAC-SHA-256, em hexadecimal, de `<timestamp>.<corpo exato>` com o segredo.

Assinatura errada ou com mais de cinco minutos recebe 401. O mesmo `event_id` só conta uma vez.

## Antes de ligar um canal real

O adaptador é uma classe com um método, `send`, em `backend/app/services/message_channels.py`. Escrever a classe é a
parte fácil. Antes disso são necessários:

1. contrato com fornecedor que ofereça API oficial, e papéis de controlador e operador definidos;
2. credencial em cofre, nunca no banco nem no repositório;
3. repasse da chave de idempotência do Prescripta, para o fornecedor não repetir envio;
4. prova de posse do e-mail e do telefone, que o sistema ainda não faz;
5. modelo de mensagem aprovado, no caso do WhatsApp, e descadastro no próprio SMS;
6. texto revisado por quem responde pela privacidade da clínica;
7. teste com aparelhos da própria equipe, limite de envio e alerta de custo;
8. retirada do aviso de que os envios são simulados, que hoje aparece ao paciente em **Conta** e em **Senha nova**
   (`portal.messages.simulated` e `portal.forgot.simulated` nos catálogos).
