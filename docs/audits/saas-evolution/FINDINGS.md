# Achados

Cada linha foi reproduzida no código antes da correção. "1.3.1" na origem quer dizer que a versão publicada também tem o
problema. "Desta onda" quer dizer que apareceu no código novo e foi corrigido antes de publicar.

## v1.4.0

| ID | Sev. | Origem | O que foi encontrado | Situação e teste |
| --- | --- | --- | --- | --- |
| SAAS-01 | **crítica** | 1.3.1 | A administração de qualquer instituição mudava o teto de dose do catálogo usado por todas. | Corrigido na API e no banco. `test_a_clinic_cannot_change_the_catalog_that_everyone_uses`, `test_only_the_operator_writes_the_shared_catalog` |
| SAAS-02 | alta | 1.3.1 | A visão agregada de pesquisa lia com os direitos do dono e ignorava as políticas de linha. | Corrigido. `test_the_aggregate_view_follows_the_reader` |
| SAAS-03 | alta | 1.3.1 | Tabelas ligadas por outra tabela, auditoria, pesquisa e usuários dependiam só do filtro da aplicação. | Corrigido. `test_each_organization_sees_exactly_its_own_rows_in_every_table` |
| SAAS-04 | alta | 1.3.1 | A única pessoa administradora podia se desativar ou perder a permissão e deixar a instituição sem ninguém. | Corrigido. `test_the_organization_always_keeps_someone_to_manage_it` |
| SAAS-05 | média | 1.3.1 | O exercício de restauração conferia só uma tabela de prova. Uma cópia sem as políticas passaria. | Corrigido: compara todas as tabelas e políticas. Conferido com uma cópia sem políticas |
| SAAS-06 | alta | Desta onda | Pedir a exclusão e desfazer reativava uma organização suspensa. | Corrigido. `test_asking_and_undoing_deletion_does_not_lift_a_suspension` |
| SAAS-07 | alta | Desta onda | No PostgreSQL, a importação gravava o consentimento antes de o paciente existir e era recusada. | Corrigido: o consentimento tem dono próprio. A suíte de importação roda nos dois bancos |
| SAAS-08 | média | Desta onda | Depois de aceitar o convite, a tela relia o código já usado e piscava "Convite indisponível". | Corrigido. Teste de componente e E2E `organizations.spec.ts` |
| SAAS-09 | média | Desta onda | O painel inicial mostrava pendências e atalhos de medicamentos para clínica sem esse módulo. | Corrigido. Teste em `core-pages.test.tsx` |
| SAAS-10 | baixa | Desta onda | Uma mensagem mandava procurar um caminho que não existia para refazer o segundo fator de conta compartilhada. | Corrigido: comando `reset-mfa`. `test_the_database_owner_resets_a_second_factor_shared_by_clinics` |

## Aceitos e documentados

| Tema | Por que fica |
| --- | --- |
| Criar usuário com e-mail de outra organização responde 409 | Revela que a conta existe, só para quem administra. O caminho certo é o convite |
| Restrição de unicidade revela que um valor existe | O PostgreSQL confere unicidade sem olhar as políticas |
| Checagem e relatório recusados no modo de leitura | Os dois gravam auditoria |
| Exportação em um único ZIP, montado na memória | Bom para clínica pequena. Volume grande usa a linha de comando |
| Sem OIDC, sem envio de e-mail e sem acesso de suporte | ADR 028 e ADR 031 |
