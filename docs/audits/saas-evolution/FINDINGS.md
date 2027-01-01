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

## v1.5.0

Os achados vêm de duas revisões independentes, uma dos registros e da agenda e outra da leitura de documentos, do percurso
das jornadas no navegador (REC-22, entre outros) e, no REC-21, da medição da leitura.

| ID | Sev. | Origem | O que foi encontrado | Teste ou prova |
| --- | --- | --- | --- | --- |
| REC-01 | alta | 1.4.0 | Frase cortada pela margem perdia a negação: "nega" no fim da linha e "alergia a penicilina" na seguinte virava alergia proposta. | `test_breaking_lines_does_not_change_what_was_said` |
| REC-02 | alta | 1.4.0 | "Não é alérgico a dipirona", "nega HAS, DM e alergia a penicilina", resposta "Não" depois do termo e doença de parente viravam fatos do paciente. | `test_what_the_document_does_not_state_is_not_proposed` |
| REC-03 | média | 1.4.0 | Espaços a mais, comuns em texto justificado, faziam "uso prévio" virar remédio em uso. | `test_extra_spaces_do_not_change_what_was_said` |
| REC-04 | alta | 1.4.0 | PDF digitalizado em faixas, ou com a imagem dentro de um grupo, era dado como lido por inteiro. | `test_a_scan_is_recognized_however_the_scanner_wrote_it` |
| REC-05 | média | 1.4.0 | A linha do tempo seguia a ordem de digitação. Exame antigo importado hoje parecia novidade. | `test_a_fact_without_a_date_says_so_and_order_follows_the_fact` |
| REC-06 | alta | Desta onda | Formulário digitalizado com pergunta e resposta perdia a coluna das respostas em quase metade das linhas, sem aviso. | `test_the_answer_column_of_a_form_is_not_lost` |
| REC-07 | alta | Desta onda | "Nega" lido como "Mega" invertia o sentido, e a dúvida do motor não chegava ao item. | `test_doubt_about_the_word_that_denies_reaches_the_item` |
| REC-08 | média | Desta onda | A leitura de uma página segurava as gravações dos outros usuários no SQLite. | `test_other_people_can_save_while_a_page_is_being_read` |
| REC-09 | média | Desta onda | Depois da leitura de imagem, o resumo automático aparecia como revisado. | `test_an_unreviewed_line_never_becomes_the_reviewed_summary` |
| REC-10 | média | Desta onda | Uma página que derrubava o leitor impedia para sempre a leitura das seguintes. | `test_a_page_that_breaks_the_reader_does_not_hold_back_the_next_ones` |
| REC-11 | alta | Desta onda | Encerrar o atendimento podia devolver um acesso que a administração tinha retirado. | `test_clinic_operations.py`, código `access_revoked` |
| REC-12 | alta | Desta onda | O rascunho podia juntar texto antigo com versão nova, e perdia o que foi digitado quando a sessão terminava ou a rede voltava. | `records.test.tsx`, `records.spec.ts` |
| REC-13 | média | Desta onda | No campo numérico, digitar "1.05" perdia o zero no meio do caminho. | `records.spec.ts` |
| REC-14 | média | Desta onda | A auditoria dizia qual paciente tem registro restrito. | `test_the_audit_does_not_say_who_has_a_restricted_record` |
| REC-15 | média | Desta onda | Registros além dos primeiros da lista não podiam ser alcançados. | `test_older_records_stay_within_reach` |
| REC-16 | média | Desta onda | Duas pessoas editando o mesmo modelo de formulário: a segunda apagava o trabalho da primeira. | `test_an_editor_opened_before_does_not_erase_newer_work` |
| REC-17 | média | Desta onda | Quem guardava registros restritos e perdia a permissão deixava os registros sem ninguém que pudesse passá-los. | `test_custody_moves_when_the_keeper_can_no_longer_read` |
| REC-18 | média | Desta onda | Mover "esta e as próximas" a partir de uma data mudada à mão levava as outras a um dia da semana que ninguém escolheu. | `test_the_rest_follows_the_weekday_chosen_from_a_date_changed_by_hand` |
| REC-19 | baixa | Desta onda | Perder o horário para outra pessoa no último instante, ao mover uma série, respondia erro interno. | `test_a_place_taken_at_the_last_instant_refuses_the_move_by_name` |
| REC-20 | baixa | Desta onda | Duas leituras ao mesmo tempo podiam passar da memória do contêiner. | Pico com ruído caiu de 413 para 221 MB, e o limite do contêiner subiu para 1 GB |
| REC-21 | alta | Desta onda | Um cisco na folha, lido como "\|", juntava duas colunas e separava a negação do remédio. | `test_a_speck_does_not_join_two_columns` |
| REC-22 | baixa | Existente antes | Só no SQLite: duas consultas negadas ao mesmo tempo travavam uma à outra. Uma respondia erro 500, e a negação não ficava na auditoria. | `test_two_denials_at_the_same_time_are_both_answered_and_recorded` |

Dois erros eram dos próprios testes e só apareceram no PostgreSQL ou com conexões separadas: duas consultas no mesmo
horário e um banco em memória que confirma a transação antes da hora.

## v1.6.0

Todos são desta onda e foram corrigidos antes de publicar. POR-01 a POR-21 vêm de duas revisões independentes, uma de
segurança e outra do uso por pacientes e equipe. A de segurança não encontrou vazamento entre pacientes, entre
organizações nem de registro restrito. Os demais apareceram nos testes completos e nas jornadas no navegador.

| ID | Sev. | O que foi encontrado | Teste ou prova |
| --- | --- | --- | --- |
| POR-01 | **crítica** | Com um documento aberto, trocar de pessoa no alto da tela deixava o documento do filho sob o nome da mãe. | `portal.test.tsx`, "abre um documento já na pessoa a quem ele pertence" |
| POR-02 | **crítica** | Publicar um termo com título longo e parecido podia aposentar outro termo sem avisar. | `test_a_text_with_the_same_title_never_replaces_another_by_accident` |
| POR-03 | alta | Em telefone compartilhado, a aba antiga agia pela conta que entrou depois em outra aba. | `test_an_open_tab_never_acts_for_the_account_that_replaced_it` |
| POR-04 | alta | Link de senha antigo continuava valendo depois de a pessoa trocar a senha. | `test_changing_the_password_closes_every_link_made_before` |
| POR-05 | alta | Quem liberou um item errado não conseguia retirar depois do fim do atendimento. | `test_a_wrong_release_can_be_withdrawn_after_the_care_ends` |
| POR-06 | alta | Organização suspensa não conseguia encerrar um acesso, mas um convite antigo ainda abria acesso novo. | `test_a_stopped_clinic_can_still_end_an_access_but_not_open_one` |
| POR-07 | alta | Arquivo do paciente à espera de conferência ficava fora da cópia da organização. | `test_a_waiting_file_leaves_with_the_organization_copy` |
| POR-08 | alta | Pedido de horário sem resposta e já vencido contava no limite e impedia pedir outro. | `test_a_request_nobody_answered_in_time_is_over_and_frees_the_ceiling` |
| POR-09 | alta | A lista de horários era cortada, e "Datas seguintes" pulava os dias que ficaram de fora. | `test_free_times_continue_from_where_the_list_was_cut` |
| POR-10 | alta | A janela de liberar não dizia quem leria nem o que ficaria de fora. | `test_before_releasing_staff_see_who_will_read_and_what_stays_out` |
| POR-11 | alta | A recepção só achava um pedido abrindo o dia e a unidade certos. | `test_reception_finds_every_waiting_request_in_one_list` |
| POR-12 | média | Horário remarcado gerava dois lembretes, e item retirado ainda gerava aviso. | `test_a_moved_visit_brings_one_reminder_with_the_new_time`, `test_nobody_is_told_of_what_was_withdrawn` |
| POR-13 | média | Com o módulo do portal desligado, avisos ainda apontavam para ele. | `test_without_the_portal_nothing_points_to_it` |
| POR-14 | média | Tentar de novo depois de uma entrega recusada repetia a mesma chave, e o fornecedor ignoraria o envio. | `test_trying_again_after_a_failed_delivery_really_sends` |
| POR-15 | média | O paciente podia cancelar depois de já ter chegado à clínica. | `test_after_arrival_leaving_the_queue_is_with_reception` |
| POR-16 | média | Acesso encerrado durante o uso deixava a pessoa na lista, com um botão que nunca funcionava. | `portal/client.ts` relê a conta; `portal.test.tsx` |
| POR-17 | média | O paciente lia que o e-mail tinha sido enviado, mas o canal é simulado. | Aviso em **Conta** e em **Senha nova** |
| POR-18 | média | Para e-mail errado, cada lado mandava procurar o outro. | Texto da equipe e guia: encerrar o acesso e convidar de novo |
| POR-19 | média | A equipe não via quem aceitou ou desfez uma autorização. | `patient-portal.test.tsx`, "publica outra versão no lugar da atual e mostra quem respondeu" |
| POR-20 | média | Paciente só com responsável vinculado aparecia para a equipe como se ninguém tivesse acesso. | Texto separado em `Releases.tsx` |
| POR-21 | média | Telefone inválido e escondido impedia desligar os avisos. A cópia dos dados era oferecida a quem não podia gerá-la. O retorno sugerido podia já ter sido cumprido. | `portal.test.tsx` |
| POR-22 | baixa | Pedir a lista do que foi liberado de um paciente de outra organização respondia lista vazia, e não "não encontrado". Nenhum dado aparecia. | `test_only_a_current_relationship_reads_a_patient` |
| POR-23 | média | Na demonstração do navegador, o link para o portal abria uma página inexistente. | `frontend/demo/e2e/demo.spec.ts` |
| POR-24 | baixa | A varredura de segredos acusou o texto de um segredo fictício em um teste, antes do primeiro envio. | O teste monta o valor. Nada foi silenciado no varredor |

Fica registrado e não corrigido: "novo" e "aberto pela primeira vez" valem para a liberação, não para cada pessoa. Está
nas [limitações](../../product/known-limitations.md).

## v1.7.0

Todos foram corrigidos antes de publicar, cada um com um teste que falhava antes. Vêm de duas revisões independentes, uma
do financeiro e outra da assinatura e do estoque. Nenhuma achou vazamento entre organizações, aviso forjado aceito,
lançamento desequilibrado nem saldo negativo com pedidos simultâneos. FIN-15 veio da CI. Parte de FIN-11 apareceu antes, olhando as telas.

| ID | Sev. | Origem | O que foi encontrado | Teste ou prova |
| --- | --- | --- | --- | --- |
| FIN-01 | alta | Existente antes | A API respondia que tinha dado certo antes de confirmar a gravação. Se o banco recusasse no fim, ninguém ficava sabendo. Valia para todas as rotas do sistema. | `test_every_route_saves_before_it_answers`, `test_a_save_that_fails_is_not_announced_as_done` |
| FIN-02 | alta | Desta onda | Uma data como 31/12/9999 no extrato entrava, e a aba de conciliação passava a responder erro. | `test_a_file_with_a_problem_changes_nothing` |
| FIN-03 | alta | Desta onda | Trocar a moeda depois de cadastrar preços mantinha os números: 150,00 reais viravam 150,00 euros ou 15.000 pesos. | `test_the_currency_is_chosen_before_the_first_entry` |
| FIN-04 | média | Desta onda | CNPJ na descrição do banco podia ser tomado por cartão, e o extrato inteiro era recusado. | `test_a_common_reference_is_accepted`, `test_a_card_number_written_by_the_bank_is_hidden_and_the_file_still_comes_in` |
| FIN-05 | média | Desta onda | Extrato em Windows-1252, comum em bancos brasileiros, perdia os acentos e não era reconhecido. | `finance.test.tsx`, "aponta a linha do extrato que não entrou" |
| FIN-06 | média | Desta onda | Tarifas iguais, no mesmo dia, em duas contas do banco viravam uma só. | `test_each_bank_account_keeps_its_own_lines` |
| FIN-07 | média | Desta onda | Débito sem sinal, indicado só na coluna de tipo, entrava como recebimento. | `test_a_column_that_says_debit_gives_the_sign` |
| FIN-08 | média | Desta onda | O pacote que cobria a data do atendimento deixava de ser oferecido depois de vencer. | `test_a_package_that_covered_the_day_of_the_visit_is_offered_after_it_expires` |
| FIN-09 | média | Desta onda | A recepção podia usar um preço antigo escolhendo uma data de emissão antiga. | `test_the_desk_never_reaches_back_for_an_older_price` |
| FIN-10 | baixa | Desta onda | Crédito podia ser gasto com data anterior ao depósito. | `test_credit_is_never_spent_before_it_arrived` |
| FIN-11 | média | Desta onda | Conta ainda em aberto aparecia como despesa paga, e pagamento de conta entrava em "Recebido por". Os nomes agora dizem que o valor já desconta estornos. | `test_finance.py`, relatório |
| FIN-12 | baixa | Desta onda | Mais de 500 atendimentos no período: os demais sumiam sem aviso. Serviço gratuito ficava para sempre na lista. | `test_a_period_with_too_many_visits_says_so_instead_of_hiding_some`, `test_a_visit_that_costs_nothing_does_not_wait_to_be_charged` |
| FIN-13 | baixa | Desta onda | Número de cartão passava no motivo da reabertura e com separadores pouco comuns. | `test_a_closed_period_takes_no_more_entries_and_reopens_with_a_reason`, `test_a_card_number_is_never_kept` |
| FIN-14 | baixa | Desta onda | Profissional desligado sumia da lista de repasse com valor a receber. Resolver a última linha de uma página mostrava lista vazia. | `test_who_left_the_clinic_still_gets_the_last_payout`; `finance.test.tsx`, "volta para a última página" |
| FIN-15 | baixa | Desta onda | No SQLite, o dia do atendimento era lido no fuso do computador, e não no da unidade. Perto da meia-noite, o pacote e o preço podiam ser os do dia errado. A CI achou, por rodar em outro fuso. | `test_a_package_that_covered_the_day_of_the_visit_is_offered_after_it_expires` |
| ASS-01 | alta | Desta onda | Com o fornecedor fora do ar, dava para pagar duas vezes. A segunda assinatura continuava cobrando sem aparecer. | `test_a_page_already_paid_is_found_instead_of_opening_another` |
| ASS-02 | alta | Desta onda | A conferência não achava a assinatura cujo primeiro aviso se perdeu, embora a documentação dissesse que sim. | `test_the_reconciliation_finds_a_subscription_nobody_was_told_about` |
| ASS-03 | alta | Desta onda | Dava para contratar ou desfazer o cancelamento depois de pedir a exclusão, e a cobrança seguiria sem organização. | `test_leaving_the_system_needs_the_subscription_cancelled`, `test_asking_to_leave_closes_the_payment_page`, `test_nothing_is_erased_while_a_subscription_would_go_on` |
| ASS-04 | média | Desta onda | Depois de uma assinatura encerrada, a operação não conseguia devolver a gravação à organização. | `test_after_the_subscription_ends_the_operator_can_agree_a_plan_by_hand` |
| ASS-05 | média | Desta onda | Quem devia não tinha como pagar nem como recomeçar. | `test_who_owes_can_pay_the_open_invoice`, `test_cancelling_what_is_not_paid_ends_it_and_lets_start_again` |
| ASS-06 | média | Desta onda | Encerrar por falta de pagamento devolvia a gravação até o fim do ano que não foi pago. | `test_ending_for_lack_of_payment_does_not_give_the_unpaid_period` |
| ASS-07 | média | Desta onda | Se a renovação nunca fosse avisada, o acesso ficava aberto para sempre. | `test_until_when_the_organization_writes` |
| ASS-08 | baixa | Desta onda | Não dava para desistir de uma troca marcada, e a pergunta dizia a data errada ao passar de mensal para anual. | `test_a_downgrade_waiting_is_given_up_even_when_the_price_was_retired`; `stock-and-subscription.test.tsx` |
| EST-01 | média | Desta onda | Validade de lote digitada errado não tinha conserto: era preciso inventar outro código. | `test_a_wrong_expiry_is_corrected_once_the_lot_is_empty` |
| EST-02 | baixa | Desta onda | Lote zerado sumia da contagem. O teste da tela passava porque a resposta de mentira trazia o que a API não manda. | `test_an_empty_lot_can_be_counted_until_it_expires` |
| EST-03 | baixa | Desta onda | Item arquivado podia voltar a ter quantidade, fora da lista que todos veem. | `test_an_archived_item_never_gets_quantity_back` |
| EST-04 | baixa | Desta onda | Depois de uma retirada recusada, a janela mostrava o saldo antigo. | `stock-and-subscription.test.tsx`, "mostra o saldo novo" |

## v1.8.0

Todos foram corrigidos antes de publicar. INT-01 a INT-14 vêm de uma revisão independente, que não achou vazamento entre
organizações ou pacientes nem conexão com mais acesso do que a pessoa. Os outros apareceram no validador oficial do FHIR, no
ensaio de implantação, no contrato da API e nas telas.

| ID | Sev. | Origem | O que foi encontrado | Teste ou prova |
| --- | --- | --- | --- | --- |
| INT-01 | alta | Desta onda | Exportar para outra instalação com a clínica em uso podia deixar um registro sem o paciente dele, e a chegada apagava a ligação sem avisar. | `test_an_export_reads_a_single_moment`, `test_a_lost_link_is_never_erased_in_silence` |
| INT-02 | alta | Desta onda | A data da assinatura antiga ia junto e deixava a instalação nova só para leitura. | `test_the_old_subscription_does_not_close_the_new_installation` |
| INT-03 | alta | Desta onda | Com outra chave na instalação nova, o paciente deixava de ser reconhecido pelo documento, sem aviso. | `test_documents_that_will_not_be_recognized_are_announced`. O número não é guardado, então a pessoa digita de novo |
| INT-04 | alta | Desta onda | Dois medicamentos que interagem, pedidos juntos por outro sistema, não eram conferidos entre si. | `test_two_orders_in_the_same_call_are_checked_against_each_other` |
| INT-05 | alta | Existente antes | A validação final ficava verde mesmo se o exercício de restauração falhasse. | `pipefail` ligado em `qualification.yml` |
| INT-06 | média | Desta onda | Na busca por SMART, um aviso de "dado restrito" do outro prontuário sumia, e a lista parecia vazia. | `test_what_did_not_come_is_said`, `test_a_refusal_with_status_200_is_not_an_empty_list` |
| INT-07 | média | Desta onda | A transferência levava só 1 dos 40 medicamentos do catálogo. | `test_the_common_catalog_goes_whole` |
| INT-08 | média | Desta onda | Conexão com finalidade longa era aprovada e depois falhava em todo envio no PostgreSQL. | `test_the_purpose_fits_where_it_is_kept` |
| INT-09 | média | Desta onda | A chave do monitoramento não chegava à API pelo Compose. | `docker compose config` |
| INT-10 | média | Desta onda | Receber uma organização com muitos lançamentos levava minutos. Antes, 40 mil linhas pediam 73 s só para ordenar; agora 30 mil pedem menos de 3 s. | `test_many_linked_entries_do_not_take_minutes` |
| INT-11 | média | Existente antes | Dois envios iguais ao mesmo tempo: o segundo recebia erro interno. | `test_two_equal_sends_at_the_same_time_become_one_batch` |
| INT-12 | baixa | Desta onda | Redirecionar a saída gravava o prontuário inteiro sem cifra. | `test_not_even_when_the_shell_sends_the_output_to_a_file` |
| INT-13 | baixa | Existente antes | O nome do paciente se perdia quando o outro sistema mandava só o texto completo. | `test_the_name_survives_between_two_installations` |
| INT-14 | baixa | Desta onda | Horários vindos do SQLite chegariam três horas deslocados no PostgreSQL. | `test_a_time_without_zone_is_utc` |
| INT-15 | média | Desta onda | Os avisos dos pacotes FHIR não tinham endereço próprio, exigido pela norma. | Validador oficial da HL7 e `test_unknown_is_not_sent_as_none` |
| INT-16 | média | Desta onda | Um tipo novo mudou o nome de outro já publicado na API do portal. Clientes gerados quebrariam. | `openapi_contract.py compat` |
| INT-17 | alta | Desta onda | Voltar para a v1.7.0 trataria a regra brasileira como local em uma clínica de outro país. | `test_country_migration.py`: a volta é recusada |
| INT-18 | média | Existente antes | Cada método HTTP inventado criava um contador novo, sem limite. | `test_observability.py` |
| INT-19 | média | Existente antes | Quem trabalha sozinho não conseguia marcar a própria sessão. | `test_spanish_practice.py`. Permissão opcional de recepção |
| INT-20 | baixa | Existente antes | A tela dizia que a exportação leva as notas restritas. Elas saem sem o texto. | Texto corrigido nos três idiomas |
| INT-21 | baixa | Existente antes | Pix era oferecido em clínica que trabalha em euro. | `finance.test.tsx` |
| INT-22 | baixa | Desta onda | O alerta de entrada recusada observava uma rota que não existe nas medidas. | `alerts.test.yml`, com `promtool` |
| INT-23 | média | Desta onda | A mesma lista DCB nas duas instalações era vista como diferente, e a transferência era recusada. | `test_the_same_dcb_list_on_both_sides_is_not_a_difference` |
| INT-24 | média | Publicado antes | Na revisão de importações, o motivo da recusa não tinha nome para leitor de tela. Em 30 pontos do sistema, uma área com rolagem não recebia o teclado. Só aparecia com um lote esperando revisão, e nenhum teste abria a tela assim. | `connections.spec.ts` passa o axe na tela com lote; a regra de lint `scroll-requires-focus` cobre as próximas telas |
| INT-25 | média | Desta onda | `new-password` mostrava a senha provisória na tela, e ela podia ficar no registro do terminal ou do contêiner. Achado pelo CodeQL no PR. | `test_the_person_enters_with_a_password_given_by_the_operator`: quem opera digita a senha, e nada sai na tela |
| INT-26 | alta | Publicado antes | Paciente com idade e data de nascimento gravadas derrubava a lista inteira, com erro 500, assim que fazia aniversário. Os pacientes da demonstração tinham as duas, com nascimento em 1º de janeiro: toda instalação criada em 2026 quebraria em 2027. Aceitar uma data de nascimento importada quebrava na hora. Achado porque a suíte do PostgreSQL passou da meia-noite UTC de 2026-12-31. | `test_patient_reading.py`: a leitura mostra o que está gravado, e quem confere é a escrita |
| INT-27 | média | Publicado antes | O que vinha de uma importação aceita entrava no cadastro sem as regras do formulário: nascimento no futuro, nome de uma letra, telefone de 200 dígitos. | `test_an_imported_value_the_form_would_refuse_is_refused` e `test_accepting_everything_leaves_what_the_form_would_refuse` |

## v1.9.0

EXT-01 a EXT-06, EXT-20 e EXT-22 já estavam publicados. EXT-07 a EXT-19 e EXT-21 são desta onda e foram corrigidos antes de publicar; quase todos
vêm de uma revisão independente, que não achou vazamento entre organizações nem dado de saúde guardado no aparelho.

| ID | Sev. | Origem | O que foi encontrado | Teste ou prova |
| --- | --- | --- | --- | --- |
| EXT-01 | alta | Publicado antes | O que era pedido sem conexão ficava na memória e saía sozinho quando a rede voltava, até de outra tela. Valia para todas as ações, inclusive assinar. | `network.test.tsx`, `installable.spec.ts` |
| EXT-02 | média | Publicado antes | Se a rede caía no meio de uma ação, nove telas eram trocadas por um erro, com a janela aberta e o que estava sendo digitado. | `schedule.test.tsx`, `omnichannel.spec.ts` |
| EXT-03 | média | Publicado antes | Sem rede, o prontuário dizia que a pessoa não tinha acesso. | `records.test.tsx` |
| EXT-04 | média | Publicado antes | Uma tela que falhava ao carregar deixava a página em branco. | `ScreenFailure.test.tsx` |
| EXT-05 | média | Publicado antes | Os arquivos da interface saíam sem os cabeçalhos de segurança da página, e o script do tema ficava guardado por sete dias depois de uma atualização. | `scripts/container-smoke.sh` confere cada tipo de arquivo |
| EXT-06 | média | Publicado antes | Ao fechar uma janela, o teclado perdia o lugar. | `ui.test.tsx`, `omnichannel.spec.ts` |
| EXT-07 | alta | Desta onda | Um endereço com acento ou uma resposta malformada parava os avisos da organização inteira e repetia o mesmo aviso a cada rodada. | `test_a_strange_answer_never_stops_the_queue`, `test_what_nobody_foresaw_counts_as_a_failure` |
| EXT-08 | alta | Desta onda | A busca rápida saía de um registro sem salvar o que foi digitado. | `QuickOpen.test.tsx` |
| EXT-09 | alta | Desta onda | A transação do banco ficava aberta durante o envio. Quem lesse o paciente antes de responder travava o sistema local, e retirar os avisos esperava o outro lado. | `test_no_transaction_stays_open_while_the_other_side_thinks` |
| EXT-10 | média | Desta onda | O prazo de dez segundos recomeçava a cada byte. Uma resposta a conta-gotas segurava os avisos de todos, e uma comprimida crescia na memória. | `test_a_slow_answer_is_cut_and_the_others_do_not_wait`. O corpo não é mais lido |
| EXT-11 | média | Desta onda | Retirar os avisos no momento em que alguém salvava um paciente podia derrubar a gravação do paciente. | `test_removing_notices_never_costs_a_patient_change`, no PostgreSQL |
| EXT-12 | média | Desta onda | Uma chave de importação digitada como `connection:abc` impedia fechar o lote. | `test_a_key_that_looks_like_a_connection_is_refused_and_never_breaks_a_review` |
| EXT-13 | média | Desta onda | Retomar os avisos não reenviava o que tinha falhado, e o outro sistema nunca ficava sabendo. | `test_resuming_sends_again_what_had_failed` |
| EXT-14 | média | Desta onda | Salvar criava outro segredo mesmo sem mudar o endereço, e o outro lado passava a recusar tudo. | `test_the_same_address_keeps_the_same_secret` |
| EXT-15 | média | Desta onda | Um pacote malformado derrubava a tela de modelos. | `TemplatePacks.test.tsx` |
| EXT-16 | baixa | Desta onda | Um evento desligado ainda saía se já estivesse na fila. | `test_losing_access_ends_the_notice_too` |
| EXT-17 | baixa | Desta onda | A barra final do endereço sumia, e falha de nome aparecia como endereço proibido. | `test_the_address_is_used_as_written`, `test_a_name_that_does_not_answer_is_not_a_forbidden_address` |
| EXT-18 | baixa | Desta onda | A fila guardava tudo para sempre, inclusive de conexão encerrada. | `test_history_ends_and_an_ended_connection_stops_adding_to_it` |
| EXT-19 | baixa | Desta onda | Uma página de aviso nova não chegaria a quem já tinha instalado o aplicativo. | `installable.spec.ts` |
| EXT-20 | baixa | Publicado antes, só no teste | `records.spec.ts` abria o primeiro registro da tela. Ela tem duas listas, carregadas em separado, e às vezes o teste pegava um registro assinado de outro teste. Falhou na CI do `main`. | Repetido atrasando a lista de rascunhos. O teste agora procura só nela |
| EXT-21 | média | Desta onda | O prazo total do envio se perdia se ele acabasse antes de a conexão abrir: com prazo de 2 s, uma chamada levou 11,5 s. Cada endereço do mesmo destino também recomeçava o prazo. Apareceu ao conferir a documentação contra o código. | `test_outbound_deadline.py`, com e sem TLS |
| EXT-22 | média | Publicado antes | Com SQLite, relatórios, auditoria, usuários e prazos de conexão mostravam a hora UTC como se fosse local. Valia também para a demonstração do site. Com PostgreSQL a hora vem com fuso. Apareceu ao conferir as capturas. | `formatters.test.ts` |

## Consolidação (v2.0.0)

A v2.0.0 tirou o que só existia para versões anteriores e releu o sistema inteiro. Os defeitos abaixo já estavam publicados, salvo
onde está escrito outra coisa.

| ID | Sev. | Origem | O que foi encontrado | Teste ou prova |
| --- | --- | --- | --- | --- |
| CON-01 | alta | Publicado antes | A exceção clínica pedida na tela esperava um segundo revisor que não tinha onde responder. Só a API aceitava a resposta. | `OverrideReviews.test.tsx`, `test_decision_override.py`, `clinical-dose.spec.ts` |
| CON-02 | alta | Publicado antes | Exportar a auditoria com filtro de data dava erro interno, e a exportação ignorava parte dos filtros da tela. | `test_the_export_takes_every_filter_of_the_screen` |
| CON-03 | média | Publicado antes | O último dia do filtro da auditoria ficava de fora, e o dia seguia o relógio UTC. | `test_the_last_day_counts_whole_and_follows_the_clock_of_the_clinic` |
| CON-04 | média | Publicado antes | A auditoria nunca mostrava quem fez, e guardava cópia do nome e do e-mail em cada evento. | `test_the_reader_sees_and_finds_who_did_it_without_copying_names_into_the_event` |
| CON-05 | média | Publicado antes | Cerca de 190 ações, recursos e estados da auditoria apareciam como código interno, e um estado desconhecido saía com o mesmo verde de uma prescrição liberada. | A suíte reprova evento sem nome nos três idiomas: `audited_codes_have_a_label`, em `conftest.py`; `common-components.test.tsx` |
| CON-06 | média | Publicado antes | Com SQLite, um horário escrito em outro fuso era gravado como se fosse UTC. | `test_sqlite_time.py` |
| CON-07 | média | Publicado antes | Um erro não previsto saía sem cabeçalho CORS, e a interface o mostrava como falha de rede. | `test_unexpected_error.py` |
| CON-08 | média | Publicado antes | Ligar a demonstração de novo regravava os campos clínicos de pacientes que já existiam. | `test_a_second_start_leaves_what_someone_wrote_about_a_patient` |
| CON-09 | média | Publicado antes | O Docker Compose ignorava a chave de criptografia e a duração da sessão definidas no `.env`. | `compose.yaml`; conferido com `docker compose config` |
| CON-10 | baixa | Publicado antes | A página do convite abria no dia seguinte para quem entrava depois das 21h no Brasil. | `schedule.test.tsx` |
| CON-11 | média | Desta onda | Ao tirar o formato antigo de coorte, o rascunho sem IA continuou a usá-lo e passaria a falhar na tela. | `test_research_copilot_acceptance_creates_an_unreviewed_draft[texto-padrao]` |
| CON-12 | baixa | Publicado antes, só no teste | Testes que guardavam a data de hoje ao carregar reprovavam se a execução passasse da meia-noite. Aconteceu na CI da v1.9.0. | `today()` em `test_finance.py`, `test_stock.py` e `test_subscriptions.py` |
| CON-13 | alta | Publicado antes | Com 2.000 checagens, o painel levava cerca de 1,6 s porque lia cada checagem inteira só para contar alertas. Os relatórios financeiros, a conferência e os liberados no portal tinham o mesmo tipo de defeito: leitura excessiva ou uma consulta por item. | `test_query_growth.py`; [medidas](../../performance/server-queries.md) |
| CON-14 | média | Publicado antes | Faltavam índices para os registros de cada pessoa, as checagens por paciente e a auditoria recente, e 36 índices repetiam a chave primária. | Modelos e migração; [medidas](../../performance/server-queries.md) |
| CON-15 | alta | Desta onda | A recusa do banco de outra versão só via coluna que falta. Um banco da 1.x com colunas a mais era aceito, e a primeira gravação falharia. Revisão independente. | `test_a_local_file_from_another_version_is_refused_and_left_as_it_was` |
| CON-16 | média | Publicado antes | Dois revisores que respondiam juntos à mesma exceção recebiam "deu certo", e a última resposta apagava a primeira. Revisão independente. | `test_two_reviewers_at_once_leave_one_answer`, no PostgreSQL |
| CON-17 | média | Publicado antes | O aviso de uso prolongado, a dose acumulada do resumo e o limite de dias do protocolo só entendiam duração em dias inteiros: 1.440 horas não avisava, e o protocolo recusava. Nenhum limite mudou. Revisão independente. | `test_a_long_use_is_noticed_in_any_unit` |
| CON-18 | baixa | Publicado antes | Uma duração absurda, como três bilhões de dias, terminava em erro interno. Agora acima de dez anos é recusada com explicação. É um limite contra erro de digitação, não uma regra clínica. Revisão independente. | `test_a_duration_of_more_than_ten_years_is_refused` |
| CON-19 | média | Desta onda | Numa fila longa, pedidos destinados a outro perfil ocupavam o lugar dos que a pessoa podia responder, e a resposta ao pedido dela não aparecia. Revisão independente. | `test_a_long_queue_hides_neither_what_i_can_answer_nor_what_i_asked` |
| CON-20 | baixa | Desta onda | Quando outra pessoa respondia antes, o cartão sumia da tela e levava o aviso junto. Revisão independente. | `OverrideReviews.test.tsx` |
| CON-21 | baixa | Publicado antes | O perfil do segundo revisor era texto livre: um nome errado deixava o pedido sem quem pudesse responder. Revisão independente. | `test_the_second_reviewer_must_be_a_role_that_exists` |
| CON-22 | baixa | Desta onda | Uma data extrema no filtro da auditoria, como 9999-12-31, terminava em erro interno. Revisão independente. | `test_a_date_that_does_not_exist_is_refused` |
| CON-23 | baixa | Publicado antes | Desenho do estudo, tipo de fonte, motivo da farmácia e ferramentas do assistente apareciam em inglês ou sem acento em qualquer idioma. Apareceu ao conferir as capturas. | `test_screen_labels.py`, `research-professional.test.tsx` |

## Aceitos e documentados

| Tema | Por que fica |
| --- | --- |
| Criar usuário com e-mail de outra organização responde 409 | Revela que a conta existe, só para quem administra. O caminho certo é o convite |
| Restrição de unicidade revela que um valor existe | O PostgreSQL confere unicidade sem olhar as políticas |
| Checagem e relatório recusados no modo de leitura | Os dois gravam auditoria |
| Exportação em um único ZIP, montado na memória | Bom para clínica pequena. Volume grande usa a linha de comando |
| Sem OIDC, sem envio de e-mail e sem acesso de suporte | ADR 028 e ADR 031 |
| Quem administra usuários pode dar a si a permissão de exportar | Administrar usuários já é a permissão mais alta da organização. A concessão fica na auditoria |
| Rascunho restrito de quem saiu fica fechado | Ninguém além da autora leu esse texto. A guarda só passa registro assinado |
| Leitura de imagem ainda pode trocar letra sem perceber | Item com número ou dúvida é conferido um a um, com o original ao lado |
| Quem recebe o endereço do convite cria a conta daquele e-mail | Sem envio de e-mail, o endereço é a única prova de posse. O segundo fator protege a conta depois |
