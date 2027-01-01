# Operar várias organizações

Uma instalação atende várias clínicas. Uma delas, a operadora, cuida do que é comum a todas. O identificador dela vai em
`PRESCRIPTA_PLATFORM_INSTITUTION_ID`; o padrão é `demo`. Vazio, ninguém opera: não há console nem mudança no catálogo.

## Instalação nova

Fora do modo local não existem contas prontas. Com o banco migrado e a conexão do dono do banco em
`PRESCRIPTA_DATABASE_URL`, rode em `backend`:

```bash
python -m app.cli.organization create central --name "Clínica Central" \
  --admin-name "Nome da pessoa" --admin-email pessoa@exemplo.org
```

O comando mostra o código do convite uma única vez. Abra `/invite#CODIGO` na interface, crie a senha e ative o segundo
fator. Para esta ser a operadora, defina `PRESCRIPTA_PLATFORM_INSTITUTION_ID=central` e reinicie a API.

Com Compose:

```bash
docker compose run --rm migrate python -m app.cli.organization create central --name "Clínica Central" \
  --admin-name "Nome da pessoa" --admin-email pessoa@exemplo.org
```

## Dia a dia

As demais organizações são criadas em **Plataforma**, junto com o convite da primeira pessoa da administração. Ali
também ficam plano, módulos, limites, período de teste e estado.

| Estado | O que a organização consegue |
| --- | --- |
| Ativa | Tudo o que o plano inclui |
| Teste encerrado ou suspensa | Consultar e exportar |
| Exclusão pedida | Consultar, exportar e desfazer o pedido |
| Arquivada | Ninguém entra |

A última pessoa da administração não consegue sair nem perder a permissão: convide outra antes. A operadora não consegue suspender a si mesma.

Se o primeiro convite vencer antes de alguém entrar, **Gerenciar** emite outro. Depois que há gente na organização, a
Plataforma não convida ninguém, porque quem opera não pode ganhar acesso ao conteúdo. Se ninguém mais conseguir entrar,
confirme o pedido por outro canal e rode no servidor:

```bash
python -m app.cli.organization invite-admin central --name "Pessoa" --email pessoa@exemplo.org --confirm central
```

O convite aparece na auditoria da organização.

## Segundo fator perdido

A administração redefine o segundo fator de quem só trabalha ali. Quem trabalha em mais de uma organização depende de
quem mantém o servidor. Confirme a identidade por outro canal e rode:

```bash
python -m app.cli.organization reset-mfa pessoa@exemplo.org --confirm pessoa@exemplo.org
```

As sessões da pessoa são encerradas, e cada organização dela recebe o registro na auditoria.

## Exportar

A administração usa **Organização > Exportar tudo**. Sem acesso à interface:

```bash
python -m app.cli.organization export central --output central.zip
```

O ZIP traz `manifest.json`, um arquivo JSONL por tabela em `data/` e os documentos em `files/`. O manifesto tem o SHA-256
e a contagem de cada arquivo. Senhas, segredos e códigos não entram. O arquivo contém o prontuário inteiro e não é
cifrado: proteja o destino. Ele serve para levar os dados a outro sistema. Para mudar de instalação do Prescripta, use a
transferência.

## Transferir

Leva a organização inteira para **outra instalação vazia**, da mesma versão. É o caminho da compartilhada para a dedicada.

```bash
# Na instalação antiga. A saída vai direto para a cifra; o comando recusa gravar um arquivo aberto.
python -m app.cli.organization export central --transfer --output - | gpg -c -o central.gpg
# Na nova, com o banco migrado e sem nenhuma organização.
gpg -d central.gpg | python -m app.cli.organization import -
```

- Vai tudo da organização, inclusive o texto restrito da psicologia, que a exportação comum esconde, e o catálogo comum. Trate
  o arquivo como o próprio banco.
- No PostgreSQL, a exportação lê um único momento. O que for gravado depois do início fica na antiga: ponha a organização em
  leitura antes, ou exporte fora do horário.
- Os números dos registros continuam os mesmos, e por isso só uma instalação vazia aceita.
- O arquivo é conferido por inteiro antes de gravar. Catálogo diferente do de lá é recusado, nunca sobrescrito.
- Não vão: senhas, segundo fator, convites, conexões de outros sistemas e assinatura. Dê uma senha provisória a cada pessoa com
  `new-password`, por um canal seguro. Pacientes pedem outra pelo portal.
- Documentos de pacientes são guardados como um resumo feito com `PRESCRIPTA_SECRET_KEY`. Se a chave da instalação nova for outra,
  o comando avisa que precisam ser digitados de novo. Até lá, uma importação não reconhece a pessoa pelo documento.
- Confira a organização nova antes de encerrar a antiga. A antiga não é apagada por este comando.

## Senha perdida

Confirme por outro canal que é a própria pessoa e rode:

```bash
python -m app.cli.organization new-password pessoa@exemplo.org --confirm pessoa@exemplo.org
```

O comando pede a senha provisória, que não aparece na tela. As sessões são encerradas e cada organização da pessoa recebe o registro na auditoria.

## Apagar

1. A administração pede em **Organização > Encerrar a organização**.
2. Durante 30 dias tudo fica em leitura e o pedido pode ser desfeito.
3. Depois do prazo, quem opera confere a exportação e a guarda legal do prontuário e roda:

```bash
python -m app.cli.organization purge central --confirm central
```

Não há como desfazer. Contas de quem também trabalha em outra organização continuam. Cópias de segurança antigas ainda
contêm os dados até vencerem. Restaurar uma delas traz a organização de volta: repita o passo 3.

## Atualizar da 1.3.1

`python -m app.cli.database` aplica a migração e recria as permissões. Cada instituição existente vira uma organização
ativa no plano completo, com o identificador como nome. Contas, senhas, segundo fator e códigos de recuperação
continuam valendo. Sessões abertas também. Como as senhas da 1.3.1 foram escolhidas por quem administrava, cada pessoa
cria uma nova ao entrar em uma segunda organização, ou antes, em **Segurança da conta**.

A volta para a 1.3.1 funciona enquanto ninguém tiver vínculo com duas organizações. Se alguém tiver, ela para antes de
mudar qualquer coisa. Convites, planos e estados se perdem na volta.
