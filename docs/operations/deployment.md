# Formas de instalar

O mesmo código roda de três formas. O que muda é quem opera e quantas organizações existem. Continua sendo uma
demonstração técnica com dados fictícios: nenhuma destas formas torna o sistema apto a atender pacientes.

| Forma | Quem opera | Organizações | Para quem |
| --- | --- | --- | --- |
| Compartilhada | Uma equipe para todas | Várias no mesmo banco, isoladas por política de linha | Muitas clínicas pequenas |
| Dedicada | Uma equipe, para um cliente | Uma, com banco, segredos e endereço próprios | Rede ou instituição que exige separação física |
| Própria | A instituição | Uma ou várias | Quem tem equipe de infraestrutura |

Passar da compartilhada para a dedicada, ou para a própria, usa a [transferência](organizations.md#transferir).

## Ensaiar nesta máquina

```bash
bash scripts/staging.sh drill
```

O ensaio sobe o stack com HTTPS e segredos sorteados, cria uma organização fictícia, entra, faz uma cópia cifrada, apaga o
banco, restaura e confere tudo de novo. Ele usa projeto, volume e pasta próprios e apaga só o que criou. Na máquina de
desenvolvimento, em 2026-12-31, a cópia levou 2 segundos e a volta, 26, com um banco quase vazio. Meça com o seu volume:
esse é o seu tempo de recuperação.

`staging.sh up` deixa o mesmo ambiente no ar. Aponte `prescripta.test` para `127.0.0.1` no arquivo de hosts e abra
`https://prescripta.test:8443`. Fora do modo local a API recusa `localhost`, segredo de exemplo, SQLite, contas prontas,
pagamento simulado e SMART de teste.

## O que o proxy precisa garantir

[O exemplo](../../deploy/staging/nginx.conf) usa Nginx. Outro serve, se fizer o mesmo:

- HTTPS com certificado válido, TLS 1.2 ou mais novo e `Strict-Transport-Security`;
- `X-Forwarded-For` **sobrescrito** com o endereço de quem conectou. Repassar o que o cliente mandou deixaria alguém
  escapar do limite de tentativas;
- só `/api/` vai para a API. `/metrics` não sai da rede interna;
- nenhuma porta da API, da interface ou do banco publicada além da do proxy;
- sem registro do endereço pedido, que pode trazer o número de um paciente.

## Avisos para outros sistemas

Só funcionam se você ligar. `PRESCRIPTA_WEBHOOK_HOSTS` lista os endereços para onde a instalação pode enviar, e um processo à parte
faz a entrega:

```bash
PRESCRIPTA_WEBHOOK_HOSTS=ehr.exemplo.org docker compose --profile webhooks up -d
```

Esse processo precisa sair para a internet; a API não precisa. Libere na rede só os mesmos endereços. Se ele parar, a fila espera no
banco por até sete dias. Aviso mais velho do que isso não sai mais. [Como quem recebe confere a assinatura](../interoperability/connecting.md).

## O que a interface serve

O Nginx da imagem manda os cabeçalhos de segurança em todos os arquivos e deixa guardar por um ano só o que tem o conteúdo no nome, em
`/assets/`. Os ícones ficam guardados por um dia. O resto é conferido a cada visita, e por isso uma versão nova aparece no próximo carregamento. Se você puser outro
servidor ou uma CDN na frente, mantenha o `Cache-Control` que vem da imagem, principalmente em `/sw.js`.

## Configuração

Tudo entra por variável de ambiente; [.env.example](../../.env.example) lista cada uma. Fora do modo local são obrigatórias
`PRESCRIPTA_ENV`, `PRESCRIPTA_SECRET_KEY`, `PRESCRIPTA_DATABASE_URL` em PostgreSQL, `PRESCRIPTA_CORS_ORIGINS` e
`PRESCRIPTA_AUTO_SEED=false`. A API não inicia com valor inseguro e diz qual é.

Guarde os segredos no cofre da sua infraestrutura, com uma cópia fora dela. Sem `PRESCRIPTA_SECRET_KEY`, o segundo fator de
todas as pessoas precisa ser refeito, e nenhum paciente é mais reconhecido pelo documento.

Documentos ficam no próprio banco, até 10 MB cada. Assim a cópia do banco é a cópia de tudo. Armazenamento de objetos
externo não existe: ele traria outra permissão, outra cópia e outra exclusão para manter em acordo com o banco.

## Imagem leve

A análise comparativa de pesquisa usa uma biblioteca estatística grande. Quem não faz pesquisa pode deixá-la fora:

```bash
PRESCRIPTA_RESEARCH=false docker compose build
```

A imagem da API cai de 716 para 445 MB. O resto funciona igual, e a análise responde que não está instalada.

## Atualizar e voltar

1. Leia as notas da versão no [CHANGELOG](../../CHANGELOG.md).
2. Faça uma [cópia cifrada](backup-and-restore.md) e restaure-a em outro banco.
3. Confira a imagem: as versões publicadas trazem SBOM e atestado de origem.
4. Pare a API, rode `python -m app.cli.database` com a versão nova e ligue de novo. A API responde `503` em `/ready` enquanto
   o banco não estiver na versão dela.
5. Para voltar, restaure a cópia e ligue a versão anterior. Desfazer migrações com dados novos pode perdê-los; por isso o
   caminho de volta é a cópia.

Da 1.x para a v2 o caminho é outro: [levar os dados da v1.9.0](upgrade-from-1-9.md) para um banco novo.

## Monitorar

Defina `PRESCRIPTA_METRICS_TOKEN` com ao menos 32 caracteres e leia `/metrics` por dentro da rede, com
`Authorization: Bearer`. Sem a chave, o endereço não existe. As medidas são contagem, tempo e estado do banco por rota
modelo. Nunca há nome, número de paciente ou organização.

[As regras de alerta](../../deploy/monitoring/alerts.yml) cobrem API fora, banco fora, erros, lentidão e muitas entradas
recusadas. Elas têm teste próprio: `promtool test rules deploy/monitoring/alerts.test.yml`. Avise também quando a cópia do dia
não terminar; o sistema não tem como saber disso.

## Perto do atendimento, sem internet

Uma instalação na própria clínica já existe: é a forma própria. O que **não** existe é uma cópia que funcione desligada e depois
se junte à central. Antes de construí-la, isto precisaria de resposta:

| Risco | O que seria preciso |
| --- | --- |
| Aparelho roubado com prontuários | Disco cifrado, chave fora do aparelho e apagamento remoto |
| Alergia registrada em um lado e não no outro | Conferência bloqueada enquanto o dado estiver velho; nunca juntar sozinho |
| Pessoa desligada da equipe continua entrando | Acesso com prazo curto e renovação só com a central |
| Auditoria com buraco | Registro local encadeado, enviado inteiro antes de qualquer outro dado |
| Regra clínica antiga em uso | Prazo de validade do catálogo, com bloqueio depois dele |

Enquanto isso não existir, sem conexão o sistema fica indisponível, e diz isso. É a escolha mais segura.

## Para outra equipe assumir

Entregue: esta página, [cópias](backup-and-restore.md), [organizações](organizations.md), [incidentes](incident-response.md),
o cofre com os segredos, o resultado do último ensaio e quem responde por cada parte. Faça a equipe nova executar o ensaio
antes da troca.
