# Levar os dados da v1.9.0 para a v2

A v2 começa em um banco novo e recusa o da 1.x. Para não perder o que já foi registrado, `scripts/transfer_from_1_9.py` lê o
banco da v1.9.0 e grava em um banco vazio da v2. A aplicação não tem código para a 1.x; tudo está neste comando.

- Só aceita PostgreSQL e só a **v1.9.0**. Banco 1.x mais antigo precisa antes chegar à v1.9.0, com as migrações daquela versão.
- A origem é aberta só para leitura. No destino, tudo acontece em uma transação: chega inteiro e conferido, ou nada muda e
  basta repetir.
- SQLite é só da demonstração e não é transferido.

Foi testado com um banco fictício da v1.9.0. Nenhuma clínica real usou este caminho: faça o ensaio com `--check` antes.

## Passo a passo

1. Pare a API da 1.x. O que for gravado depois do início da leitura não é levado.
2. Faça uma [cópia cifrada](backup-and-restore.md) e confirme que ela restaura.
3. Crie um banco vazio, no mesmo servidor ou em outro, e prepare-o com o código da v2. No mesmo servidor, use a mesma senha de
   `prescripta_app` da 1.x, porque o usuário é um só:

   ```bash
   createdb prescripta_v2
   cd backend
   PRESCRIPTA_DATABASE_URL=postgresql+psycopg://dono:senha@servidor/prescripta_v2 \
   PRESCRIPTA_RUNTIME_DATABASE_PASSWORD=... python -m app.cli.database
   cd ..
   ```

4. Ensaie. O comando faz e confere tudo, e desfaz no fim. Entre com o dono das tabelas nos dois bancos: com o usuário comum, as
   políticas de linha impediriam a leitura, e o comando para:

   ```bash
   export PRESCRIPTA_TRANSFER_SOURCE_URL=postgresql://dono:senha@servidor/prescripta
   export PRESCRIPTA_TRANSFER_TARGET_URL=postgresql://dono:senha@servidor/prescripta_v2
   python scripts/transfer_from_1_9.py --check --report conferencia.json
   ```

5. Se houver recusa, veja [o que pode parar a transferência](#o-que-pode-parar-a-transferência).
6. Transfira: o mesmo comando, sem `--check`.
7. Ligue a v2 ao banco novo com a **mesma** `PRESCRIPTA_SECRET_KEY`, a mesma `PRESCRIPTA_CONFIG_ENCRYPTION_KEY` e
   `PRESCRIPTA_AUTO_SEED=false`. Confira `row_security: active` em `/api/readiness`, entre com uma conta e abra um paciente.
8. Guarde o banco antigo e o relatório. Não ligue as duas versões ao mesmo tempo: avisos a outros sistemas e mensagens na fila
   sairiam duas vezes.

O relatório traz versões, contagens, resumos de conteúdo e o que ficou de fora. Não traz nome, conteúdo de linha nem senha.

### Com Docker Compose

Com o código da v2 na pasta e o volume da 1.x:

```bash
docker compose stop backend frontend
docker compose exec postgres createdb -U prescripta prescripta_v2
export PRESCRIPTA_POSTGRES_DB=prescripta_v2              # grave também no .env
docker compose run --rm --build migrate
docker compose run --rm -v "$PWD:/repo:ro" \
  -e PRESCRIPTA_TRANSFER_SOURCE_URL=postgresql://prescripta:SENHA@postgres/prescripta \
  -e PRESCRIPTA_TRANSFER_TARGET_URL=postgresql://prescripta:SENHA@postgres/prescripta_v2 \
  migrate python /repo/scripts/transfer_from_1_9.py --check
```

Repita o último comando sem `--check` e ligue com `PRESCRIPTA_AUTO_SEED=false docker compose up -d`.

## O que é conferido

Antes de gravar: versões, destino vazio em todas as tabelas, colunas obrigatórias e valores sem lugar na v2. Depois, ainda na
mesma transação: contagem e resumo do conteúdo de cada tabela, chaves estrangeiras, regras, índices únicos e as políticas de
linha vistas pelo usuário `prescripta_app`. Qualquer diferença desfaz tudo. A numeração continua de onde a 1.x parou, sem
reaproveitar número de registro apagado.

## O que continua valendo

- **Senhas:** mesmo método (Argon2). Ninguém precisa trocar.
- **Segundo fator, chave de IA e segredo de webhook:** mesma cifra. Dependem das duas chaves do passo 7. Sem elas, não abrem, e
  nenhum paciente é reconhecido pelo documento.
- **Documentos:** ficam no banco e vão junto.
- **Checagens de prescrição:** o resultado muda de nome dentro do registro, porque a v2 não abriria o relatório. O resumo de
  integridade é refeito, e o antigo fica guardado em `converted_from`. Registro cujo resumo já não conferia na origem vai sem
  alteração e continua recusado. Nas checagens anteriores à 1.3.0, "não" em hipertensão e diabetes vira "não informado", como a
  1.9.0 já mostrava.

## O que a v2 não guarda

| Na v1.9.0 | Decisão |
| --- | --- |
| `audit_events` e `prescription_audits`: `user_name`, `user_email` | A v2 mostra o nome atual, pelo cadastro. Se o valor antigo é igual ao do cadastro, nada se perde. Se é diferente, ou se não há pessoa ligada, o comando para |
| `prescription_audits`: `dose_mg`, `frequency_per_day` | Repetiam `dose_input`, que vai junto. Se não estiverem lá, o comando para |
| `data_quality_runs.scope_status` | `scoped` é o único caso da v2. Outro valor para |
| Tabela `covariate_definitions` | Nenhuma tela gravava nela. Se tiver linhas, o comando para |

Coluna ou tabela desconhecida com conteúdo também para. Depois de ler a lista, `--accept-dropped` segue sem esses valores. Eles
continuam só no banco antigo: guarde-o pelo prazo que a clínica precisar.

Ficam guardados, mas a v2 não os executa: coortes no formato anterior à 0.9.0, que pedem uma versão nova, e pacotes de pesquisa
emitidos pela 1.x, que a verificação da v2 não reconhece. O comando diz quantos são.

## O que pode parar a transferência

"Vazio na origem e obrigatório na v2" quer dizer que a 1.x aceitava um campo vazio que a v2 exige. O comando não inventa valor.
Corrija em uma **cópia** da origem, nunca no banco original, e use a cópia em `PRESCRIPTA_TRANSFER_SOURCE_URL`.

**`medication_counseling_summaries.source_hash`.** Resumos anteriores à 1.3.0, e os três da demonstração, não registravam de que
texto saíram. Isto declara a falta, e o resumo revisado continua visível:

```sql
UPDATE medication_counseling_summaries SET source_hash = 'sem registro' WHERE source_hash IS NULL;
```

**`data_quality_runs` e `data_quality_findings`.** Checagens de qualidade sem estudo não têm lugar na v2. Isto as apaga da
cópia, e só elas:

```sql
DELETE FROM data_quality_findings WHERE run_id IS NULL
  OR run_id IN (SELECT id FROM data_quality_runs WHERE scope_status = 'legacy_unscoped');
DELETE FROM data_quality_runs WHERE scope_status = 'legacy_unscoped';
```

**`analysis_plans.data_quality_run_id` e `research_analysis_runs.data_quality_run_id`.** Análises sem checagem de qualidade não
têm conversão pronta: ligá-las a uma checagem que não fizeram seria falso. Consulte-as na 1.9.0 e decida com quem responde pela
pesquisa.

Outras recusas dizem o que fazer. Se aparecer o nome de uma regra (`ck_...`, `uq_...`), a v2 tem uma exigência que o dado antigo
não cumpre; a mensagem dá a tabela e a regra, sem mostrar a linha.

## Limites

- Pedido de CDS repetido com a chave usada na 1.x recebe `409`: o formato do pedido mudou. Use uma chave nova.
- Nomes comerciais do catálogo antigo vão como estavam. Na 1.x, Dorflex, Lisador e Neosaldina contavam como dipirona pura:
  [confira essas prescrições](https://github.com/Soturine/Prescripta/releases/tag/v2.0.1).
- Eventos antigos da auditoria vão sem alteração, inclusive os que guardavam o valor do campo alterado no cadastro do paciente.
- O destino fica bloqueado do início ao fim. O comando lê cada tabela uma vez e confere linha por linha: meça o tempo no ensaio.
