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
| SAAS-11 | **crítica** | Desta onda | Quem opera a plataforma podia se convidar para a administração de uma clínica em uso e exportar tudo. | Corrigido: o console só repete o primeiro convite. `test_the_operator_cannot_invite_someone_into_an_organization_in_use` |
| SAAS-12 | **crítica** | Desta onda | Quem criou a conta de alguém conhecia a senha, que passava a abrir também as outras clínicas da pessoa. Não havia troca de senha. | Corrigido: troca de senha, e senha nova obrigatória ao entrar em outra organização. `test_a_password_chosen_by_someone_else_does_not_reach_another_organization` |
| SAAS-13 | média | Desta onda | Depois de esperar pela trava, a sessão decidia com o estado antigo. Uma suspensão ou um cancelamento no meio do pedido podia ser ignorado. | Corrigido. `test_a_suspension_during_the_deletion_request_is_not_undone`, `test_an_invitation_revoked_while_being_accepted_is_refused` |
| SAAS-14 | média | Desta onda | Desligar o módulo de IA fechava só uma rota. Protocolos, relatórios e documentos ainda chamavam o modelo. | Corrigido no ponto único de configuração. `test_no_content_reaches_the_ai_when_the_module_is_off` |
| SAAS-15 | média | Desta onda | A exclusão definitiva falhava, sem apagar nada, quando uma tabela passava do limite de parâmetros do banco. | Corrigido: apaga em lotes. `test_a_long_history_can_be_erased` |
| SAAS-16 | baixa | Desta onda | Na volta para a 1.3.1, eventos sem autoria ficavam sem dona e apareceriam para todas as instituições. | Corrigido. `test_upgrade_keeps_accounts_and_audit_and_downgrade_restores_them` |
| SAAS-17 | média | Desta onda | No arquivo SQLite local aberto direto na versão nova, as contas antigas não ficavam marcadas para trocar a senha ao entrar em outra organização. A migração do PostgreSQL já marcava. | Corrigido. `test_an_old_local_file_opens_in_the_new_version` |
| SAAS-18 | baixa | Desta onda | A varredura de segredos da CI acusou o vetor público da RFC 6238 escrito por extenso em um teste. Não é credencial. | O teste deriva o valor, como `test_mfa_totp.py`. Os commits foram refeitos em ramo novo, sem supressão no scanner e sem reescrever o ramo publicado |

SAAS-11 a SAAS-16 vieram de uma revisão independente do código, feita por outro agente depois dos controles negativos.
Os testes e os controles não tinham feito essas perguntas. SAAS-17 apareceu ao atualizar a cópia de um banco local em uso.

## Aceitos e documentados

| Tema | Por que fica |
| --- | --- |
| Criar usuário com e-mail de outra organização responde 409 | Revela que a conta existe, só para quem administra. O caminho certo é o convite |
| Restrição de unicidade revela que um valor existe | O PostgreSQL confere unicidade sem olhar as políticas |
| Checagem e relatório recusados no modo de leitura | Os dois gravam auditoria |
| Exportação em um único ZIP, montado na memória | Bom para clínica pequena. Volume grande usa a linha de comando |
| Sem OIDC, sem envio de e-mail e sem acesso de suporte | ADR 028 e ADR 031 |
| Quem administra usuários pode dar a si a permissão de exportar | Administrar usuários já é a permissão mais alta da organização. A concessão fica na auditoria |
| Quem recebe o endereço do convite cria a conta daquele e-mail | Sem envio de e-mail, o endereço é a única prova de posse. O segundo fator protege a conta depois |
