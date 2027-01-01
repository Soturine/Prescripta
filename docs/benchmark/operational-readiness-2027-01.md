# Prontidão para operar: o que outros produtos e usuários ensinam

Acesso a todas as fontes: 2027-01-01. Complementa o [panorama de plataformas](saas-platform-landscape.md), que não usou
fóruns nem sites de avaliação. O que já está lá não é repetido aqui.

## Como foi feito

- Foram lidas centrais de ajuda, notas de versão, repositórios, normas e avaliações públicas. Nada foi instalado nem testado.
- **Fato** vem de documento oficial, norma ou código público. Documento de fornecedor prova só o que ele declara.
- **Relato** é a experiência de uma pessoa. Não foi conferido e não mede frequência.
- **Trecho de busca** quer dizer que só o resumo do buscador foi lido, porque a página recusou o acesso.
- **Inferência** é conclusão deste documento.
- O estado do Prescripta foi lido no código da v2.0.0, sem executar.

**Não aberta:** Reddit (bloqueado para a ferramenta), Reclame Aqui, Capterra e central de ajuda do SimplePractice (HTTP 403),
página de incidentes da Jane (pede login), central de ajuda da Amplimed (HTTP 404) e Grafana Play (não carregou). G2 só
apareceu em resultado de busca e não foi usado. Por isso os relatos vêm quase todos do Trustpilot.

## Decisões

| Necessidade | O que se observa | Fonte | Aplicação ao Prescripta | Decisão | Como conferir |
| --- | --- | --- | --- | --- | --- |
| Começar a usar | Jane e Feegow publicam roteiro em ordem: cadastros, equipe, horários, modelos, importação. GOV.UK manda reduzir tarefas antes de listar | [S01] [S02] [S03] | Lista por clínica, em qualquer ordem, com estado lido dos dados e não de um clique | Fazer agora | E2E: clínica vazia chega à primeira consulta só pela lista; apagar o horário reabre a tarefa |
| Tela vazia | Deve dizer o que falta e levar à ação | [S04] | Agenda, pacientes e financeiro vazios com um botão | Fazer agora | E2E em clínica sem dados |
| E-mail real | OpenEMR criou teste de envio na tela e testa com Mailpit | [S05] [S06] | Canal SMTP, Mailpit local e botão "enviar teste" | Fazer agora | Teste contra Mailpit, com falha provocada pelo recurso Chaos |
| Envio sem repetir | O outbox pode entregar mais de uma vez. SMTP não tem chave de idempotência | [S07] | `dispatch` trata até 500 mensagens numa transação. Gravar uma a uma | Fazer agora, antes do SMTP | Matar o processo no meio do lote: no máximo uma mensagem repetida |
| Saber por que não chegou | Cliniko separa "enviado", "falhou" e "sem registro". Jane marca devolução | [S08] [S09] | Mostrar o motivo na consulta. "Enviado" não é "entregue" | Fazer agora | Um teste por motivo: sem e-mail, desligado, falhou, cancelada |
| E-mail reconhecível | Relato: pessoas acharam que a confirmação era golpe ou não sabiam de quem era | [S10] | Nome da clínica, motivo e contato; nenhum dado clínico | Fazer agora | Teste do texto nos três idiomas |
| E-mail confirmado | Conta só vale após a prova de posse. Link abre com GET e só o POST consome | [S11] [S12] | Confirmar equipe e paciente. Abrir o link não gasta o token | Fazer agora | GET duas vezes e depois POST funciona; segundo POST falha |
| Senha esquecida | Resposta igual para conta inexistente, uso único, prazo, sem login automático | [S12] | O portal já tem o fluxo no simulador. Falta para a equipe | Fazer agora | Mesmo texto e tempo parecido; sessões caem; segundo fator continua exigido |
| Troca de e-mail | OWASP pede aviso ao endereço antigo e confirmação no novo | [S13] | Hoje a recepção encerra o acesso e convida de novo | Depois do e-mail confirmado | Endereço antigo avisado; troca só vale após confirmar |
| Entrada com OIDC | Só `iss` com `sub` identifica a pessoa. Não ligar conta só por e-mail igual | [S13] [S14] [S15] [S16] | Código com PKCE, `state` e `nonce`. Ligar conta com sessão já aberta | Fazer agora, com biblioteca mantida | Provedor local e testes negativos da seção OIDC |
| Assinatura | `stripe-mock` não guarda estado nem simula erro. Modo de teste virou "legado"; o novo é sandbox | [S17] [S18] [S19] | Adaptador desligado por padrão. `stripe-mock` confere só o formato do pedido | Fazer agora, estado "Parcial" | `stripe-mock` no CI, erros montados à mão, avisos assinados fora de ordem |
| Sandbox real | A CLI cria sandbox sem conta por 7 dias, mas exige e-mail | [S20] | Envia dado pessoal a terceiro | Depois, só com aval do dono | Registro de um ciclo completo, sem chave no repositório |
| Filas | OpenEMR: trava presa após queda. Frappe: agendador parado segura os e-mails | [S21] [S22] [S23] | Um processo para mensagens, avisos e assinatura, com sinal de vida visível | Fazer agora | Matar e religar: a fila anda sem ajuda; tela acusa processo parado |
| Calendário | Cliniko, Jane e Zanda oferecem link só de leitura. Cliniko e Zanda permitem trocar o link | [S24] [S25] [S26] | Link secreto por profissional, sem nome do paciente por padrão | Fazer agora, como assinatura e não arquivo avulso | Link trocado dá 404; conteúdo sem nome; consulta cancelada some |
| Repetição mensal | Cliniko repete no mesmo dia do mês. Jane só mostra dias da semana | [S27] [S28] | Acrescentar mês ao plano da série | Fazer agora, prioridade baixa | Dia 31, fevereiro, horário de verão e prévia de conflito |
| Listas longas | OWASP pede teto no servidor. PostgreSQL avisa que `OFFSET` grande custa caro | [S29] [S30] | Só 5 arquivos de rota usam `PageParams` | Fazer agora onde a lista cresce; não em toda parte | Teste que falha se rota de lista não tiver teto ou justificativa |
| Sair levando dados | Cliniko cancelada fica só para leitura por um ano ou mais. Doctoralia libera arquivo por 7 dias | [S31] [S32] | A exportação existe. Mostrar o que entra e o que fica de fora | Fazer agora, só texto e teste | Clínica suspensa exporta; contagem confere com a origem |
| Atualizar sem perder | OpenEMR 8.1 escondeu consultas antigas após migração que "deu certo" | [S33] | Migrar banco com dados da versão anterior e comparar contagens | Fazer agora | Teste v2.0.x para v2.1 com agenda, série e cobrança |
| Importar de outro sistema | Jane importa pacientes e agenda, não cobrança | [S01] | Hoje só há importação clínica e transferência entre instalações | Depois: CSV de pacientes | Piloto com arquivo fictício e relatório de linhas recusadas |
| Lembrete de cadastro por e-mail | Relato: mensagens diárias pedindo passos já feitos | [S34] | Lista de primeiro uso fica na tela | Não fazer | Nenhum tipo de mensagem ligado à lista |
| Sincronizar nos dois sentidos | Os três produtos lidos tratam o link como só leitura | [S24] [S25] [S26] | Evita conflito e senha de calendário guardada | Não fazer | Documentação diz que é só leitura |

## Clínicas pequenas

### Primeiro uso

- A Jane recomenda terminar os cadastros antes de importar, para mudar de sistema logo depois da importação [S01].
- A Feegow mantém 7 artigos de implantação e 10 de passos iniciais [S02].
- O padrão do GOV.UK usa poucos estados, permite qualquer ordem e mostra a lista a cada retorno [S03].
- Relato: uma pessoa chamou o Cliniko de confuso em abril de 2026 e reclamou de não ter telefone de suporte [S10].

### Lembretes

- No Cliniko, lembrete ausente do registro tem quatro causas: local desligado, tipo de consulta sem modelo, preferência do
  paciente e falta de e-mail [S08]. São todas de configuração.
- O iClinic publica as quatro condições para a mensagem sair, entre elas a autorização no cadastro do paciente [S35].

### Calendário externo

- O Cliniko mostra o link uma vez, troca o endereço ao religar e tem opção anônima. A mudança pode levar 12 horas [S24].
- A Jane estima 24 horas para o Google e manda tratar o link como senha. A observação da consulta vai junto por padrão [S25].
- A Zanda retirou a opção de nome completo: mostra só iniciais e estado [S26].
- Inferência: o link leva dado a um terceiro. O padrão deve ser "Ocupado" ou iniciais, sem observação nem tipo.
- Arquivo `.ics` avulso não acompanha remarcação. Serve ao paciente para uma consulta, não à agenda do profissional.

### Portal

- Na Jane, a equipe não cria senha pelo paciente. Os problemas comuns são falta de convite, cadastro duplicado e sessão de
  outro familiar aberta [S36].
- No SimplePractice, o link de entrada vale 24 horas e uma vez (trecho de busca) [S37].
- Relato: em novembro de 2026, uma pessoa disse que "esqueci a senha" do SimplePractice não funcionava [S34].
- Aplicação: a recepção precisa ver se o convite foi aberto e poder reenviar, sem ver o link.

### Cobrança e saída

- Relato (trecho de busca): cliente do iClinic disse ter o prontuário bloqueado por dívida de centavos ligada a SMS [S38].
  O Prescripta já evita isso: a organização em atraso passa a só leitura.
- No Cliniko cancelado, só administradores entram, e agenda e evoluções somem do menu. Exportar continua possível [S31].

### Repetição mensal

- O SimplePractice oferece semana, mês e ano (trecho de busca) [S39]. Nenhum relato pedindo repetição mensal foi encontrado.
- Inferência: "mesma data" cai em fim de semana. "Segunda terça do mês" atende melhor a clínica. Oferecer as duas opções.
- Mês sem o dia 31: pular e avisar na prévia, como manda a RFC 5545, já citada no panorama.

## Código aberto

| Projeto | Licença | O que interessa | Fonte |
| --- | --- | --- | --- |
| OpenEMR | GPL-3.0 | Teste de e-mail, serviços por linha de comando e trava com prazo na 8.2 | [S05] [S21] [S40] |
| OpenMRS, módulo de login OAuth 2.0 | Não identificada | Reconhece a pessoa pelo nome de usuário e cria conta no primeiro acesso | [S41] |
| Bahmni (`bahmni-docker`) | MIT, segundo o panorama | Keycloak aparece como proposta; SMTP fica em `.env` (trecho de busca) | [S42] [S43] |
| Medplum | Apache-2.0 | Migração rápida antes de ligar, demorada depois; não permite pular versão menor | [S44] |
| HAPI FHIR | Apache-2.0 | Migração por linha de comando; pede cópia do banco antes | [S45] |
| GNU Health | GPL-3.0 ou posterior (trecho de busca) | Manda ensaiar a atualização em outro servidor; prevê horas em banco grande | [S46] |
| Marley, sobre o Frappe | GPL-3.0 e MIT | Fila de e-mail depende do agendador; 3 tentativas por padrão | [S22] |

- OpenEMR: se o processo morria, a marca "em execução" ficava para sempre. A correção trocou a marca por prazo [S21].
- Frappe: um relato de dezembro de 2025 descreve fila parada com todos os processos ligados e sem erro no registro [S23].
- OpenEMR 8.1: a migração informou sucesso sem mudar os dados, e consultas sem data final sumiram da agenda [S33].
- O `compose.yaml` da v2.0.0 tem processo para avisos a sistemas, mas não para mensagens. Sem alguém rodar o comando,
  lembrete não sai.

## Operação de SaaS

### Processo de filas

- O outbox grava a mensagem na mesma transação do fato. Quem envia pode repetir, e quem recebe precisa reconhecer [S07].
- `SKIP LOCKED` serve para tabela usada como fila, segundo o PostgreSQL [S47]. O projeto já usa; não falta broker.
- `webhook_service.py` já separa uma entrega por vez. `message_outbox.py` segura até 500 linhas enquanto envia.
- Inferência: com SMTP lento, isso prende linhas e repete o lote inteiro se a transação cair. Usar o desenho dos avisos.
- Um processo basta (inferência). Cada fila precisa de erro isolado, para que uma parada não segure as outras.

### OIDC

- A RFC 9700 pede endereço de retorno idêntico ao cadastrado e proteção contra CSRF [S15].
- PKCE é recomendado também para aplicação com segredo. Com mais de um provedor, a defesa contra troca de emissor é
  obrigatória [S15]. Se vier `iss` na resposta, conferir [S48].
- A Microsoft diz para nunca usar `email` ou `preferred_username` para decidir acesso [S16].
- O pedido de login por provedor externo no OpenEMR está aberto desde janeiro de 2024 [S49]. Um PR de 2026 foi fechado sem
  entrar, e o mantenedor preferia uma biblioteca a cerca de 1.500 linhas próprias [S50].
- No Frappe, um pedido aberto diz que o provedor genérico não usa PKCE nem `nonce` e não lê o token de identidade [S51].
- Testes negativos: `iss`, `aud`, `nonce` e `state` errados, token vencido, chave trocada, e-mail igual sem vínculo, conta
  desativada. O endereço do provedor é configurado por quem opera e passa pelo filtro de saída.
- Provedor local: Dex ou Keycloak, ambos Apache-2.0 [S52] [S53]. Dex é o menor dos dois em escopo (inferência).
- O login externo não cria conta nem dá papel. Decidir por escrito se ele dispensa o segundo fator local.

### Stripe

- O README do `stripe-mock` pede para testar mudanças contra a Stripe quando a necessidade for maior que o básico [S17].
- A Stripe também recomenda respostas simuladas no CI e poucas chamadas reais, por causa do limite de uso [S54].
- Novidade em relação ao panorama: pode haver dois eventos diferentes para o mesmo fato. Comparar também objeto e tipo [S55].
- A tolerância padrão do horário é de cinco minutos. Valor zero desliga a conferência [S55].
- Como a ordem não é garantida, o aviso deve acionar a releitura da assinatura no fornecedor.
- O sandbox temporário aceita 1.000 pedidos em três dias [S20].

## Página do produto e demonstração

- O Plausible (AGPL-3.0) abre com uma frase do que é e um botão de demonstração ao lado do cadastro [S56].
- O Medplum diz para quem é e oferece dois começos: um comando ou clonar o repositório [S57].
- O OpenEMR publica uma conta de demonstração por papel, apaga tudo às 8h UTC e mantém três cópias [S58].
- O Diátaxis separa aula, tarefa, referência e explicação. Misturar os quatro confunde o leitor [S59].
- Ideias para aqui: uma frase, a demonstração, os papéis para experimentar e os limites antes da instalação.

## Conferência regulatória

Isto não é parecer. Serve para conferir o texto de [limitações conhecidas](../product/known-limitations.md).

| Frase atual | O que a fonte diz | Situação |
| --- | --- | --- |
| Segunda edição, outubro de 2026 | A capa traz "Outubro de 2026" e "Versão 2". A notícia é de 2026-12-24 [S60] [S61] | Correta |
| Interação, bloqueio de dose e protocolo "podem ser enquadrados" | Interação "poderá" (p. 35). Bloqueio de dose e execução de protocolo são, salvo transparência (p. 59 a 61) [S61] | Correta, mas suave para dose e protocolo |
| Gratuidade ou piloto não dispensa | Seção 2, item 4.2, e seção 8, item 1.3 [S61] | Correta |
| Não se comunica com o SNCR | Transição vai até 2027-03-03 [S62] | Correta |

- Redação possível: "Bloqueio de dose e execução de protocolo são, em regra, software como dispositivo médico; análise
  automática de interações pode ser."
- As exceções para uso em pacientes são estreitas: produto regularizado, uso interno de classe I ou II pelo serviço que
  o desenvolveu e pesquisa clínica aprovada [S61]. Nenhuma se aplica ao projeto hoje.
- O documento orienta e não cria norma [S60]. A revisão da RDC 657/2022 é o tema 5.11 da agenda 2026-2027 [S63]. Nenhuma
  minuta foi encontrada.

## Debian 13 e a CVE-2026-146838

- O Debian 13.9 está marcado para 2027-01-16. A data era dia 9 e mudou. O 13.10 está previsto para 2027-03-13 [S64].
- O mantenedor da glibc pediu em 2026-12-29 a entrada da versão `2.41-12+deb13u7`, que corrige esta CVE e outras três [S65].
- Até a consulta, a equipe de versões não havia respondido. A versão proposta ainda era a `deb13u6`, vulnerável [S66] [S67].
- Entrar no 13.9 é possível, não certo. Depois disso a imagem distroless ainda precisa ser refeita.
- A exceção do projeto vence em 2027-01-31. Se a correção perder o 13.9, a próxima data fica depois do vencimento.

## Limites

- Relatos são poucos, em inglês e de quem quis reclamar. Não mostram qual problema é mais comum.
- Reddit e sites de avaliação fechados poderiam mudar as prioridades, sobretudo para iClinic, Feegow e Amplimed.
- Doctoralia e Feegow: nenhuma página aberta tratou de assinatura de calendário. Não quer dizer que não exista.
- Nenhuma fonte mediu o efeito de lista de primeiro uso em clínica. Números de fornecedores foram descartados.
- As decisões são propostas deste documento. Os critérios de conferência ainda não foram executados.

## Fontes

Acesso em 2027-01-01. S37, S38, S39 e S43 foram lidas só em trecho de busca.

| Código | URL | Código | URL |
| --- | --- | --- | --- |
| S01 | https://jane.app/guide/checklist-for-starting-with-jane | S02 | https://ajuda.feegow.com/support/solutions |
| S03 | https://design-system.service.gov.uk/patterns/complete-multiple-tasks/ | S04 | https://www.nngroup.com/articles/empty-state-interface-design/ |
| S05 | https://github.com/openemr/openemr/pull/11378 | S06 | https://github.com/axllent/mailpit |
| S07 | https://microservices.io/patterns/data/transactional-outbox | S08 | https://help.cliniko.com/en/articles/4913670-patients-aren-t-receiving-reminder-emails |
| S09 | https://jane.app/guide/category/notifications-reminders | S10 | https://www.trustpilot.com/review/cliniko.com |
| S11 | https://cheatsheetseries.owasp.org/cheatsheets/Email_Validation_and_Verification_Cheat_Sheet.html | S12 | https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html |
| S13 | https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html | S14 | https://openid.net/specs/openid-connect-core-1_0.html#ClaimStability |
| S15 | https://www.rfc-editor.org/rfc/rfc9700.txt | S16 | https://learn.microsoft.com/en-us/entra/identity-platform/claims-validation |
| S17 | https://raw.githubusercontent.com/stripe/stripe-mock/master/README.md | S18 | https://docs.stripe.com/testing-use-cases |
| S19 | https://docs.stripe.com/sandboxes | S20 | https://docs.stripe.com/cli/sandbox |
| S21 | https://github.com/openemr/openemr/pull/11678 | S22 | https://docs.frappe.io/framework/help/emails-are-stuck-in-the-email-queue-or-sent-late-how-do-i-retry-them |
| S23 | https://discuss.frappe.io/t/scheduler-not-processing-email-queue-automatically-manual-flush-works/157903 | S24 | https://help.cliniko.com/en/articles/1147106-connect-cliniko-to-an-external-calendar |
| S25 | https://jane.app/guide/subscribing-to-your-calendar-for-staff | S26 | https://zandahealth.com/support/integrations/ics-feed/ |
| S27 | https://help.cliniko.com/en/articles/1777286-book-repeating-appointments | S28 | https://jane.app/guide/recurring-appointments |
| S29 | https://api-security.owasp.org/editions/2023/en/0xa4-unrestricted-resource-consumption | S30 | https://www.postgresql.org/docs/current/queries-limit.html |
| S31 | https://help.cliniko.com/en/articles/12913151-cancel-your-cliniko-subscription | S32 | https://help.docplanner.com/s/article/How-to-Export-Your-Doctoralia-Online-Agenda-Data?language=es |
| S33 | https://github.com/openemr/openemr/pull/12519 | S34 | https://www.trustpilot.com/review/simplepractice.com |
| S35 | https://intercom.help/iclinic-bc30384852a6/pt-BR/articles/8650886-confira-as-4-premissas-da-mensageria-afya-iclinic-para-que-o-envio-de-mensagens-ocorra | S36 | https://jane.app/guide/helping-patients-log-in |
| S37 | https://support.simplepractice.com/hc/en-us/articles/6223859297421-Assisting-clients-with-signing-in-to-the-Client-Portal | S38 | https://www.reclameaqui.com.br/iclinic/bloqueio-injusto-de-prontuario-eletronico-por-pendencia-irrisoria-gera-insatisfacao-e-pedido-de-cancelamento-e-estorno_mlcgyNew6jZckIC2/ |
| S39 | https://support.simplepractice.com/hc/en-us/articles/41930568779021 | S40 | https://www.open-emr.org/release-notes/8.2.0/ |
| S41 | https://raw.githubusercontent.com/openmrs/openmrs-module-oauth2login/master/README.md | S42 | https://bahmni.atlassian.net/wiki/spaces/BAH/pages/3963682855 |
| S43 | https://bahmni.atlassian.net/wiki/spaces/BAH/pages/3739189264 | S44 | https://www.medplum.com/docs/self-hosting/upgrading-server |
| S45 | https://hapifhir.io/hapi-fhir/docs/server_jpa/upgrading.html | S46 | https://docs.gnuhealth.org/his/techguide/administration/upgrade.html |
| S47 | https://www.postgresql.org/docs/current/sql-select.html | S48 | https://www.rfc-editor.org/rfc/rfc9207.txt |
| S49 | https://github.com/openemr/openemr/issues/7169 | S50 | https://github.com/openemr/openemr/pull/10256 |
| S51 | https://github.com/frappe/frappe/issues/45772 | S52 | https://github.com/dexidp/dex |
| S53 | https://github.com/keycloak/keycloak | S54 | https://docs.stripe.com/automated-testing |
| S55 | https://docs.stripe.com/webhooks | S56 | https://plausible.io/ |
| S57 | https://www.medplum.com/ | S58 | https://www.open-emr.org/demo/ |
| S59 | https://diataxis.fr/ | S60 | https://www.gov.br/anvisa/pt-br/assuntos/noticias-anvisa/2026/anvisa-publica-nova-versao-de-perguntas-e-respostas-sobre-software-como-dispositivo-medico |
| S61 | https://www.gov.br/anvisa/pt-br/centraisdeconteudo/publicacoes/produtos-para-a-saude/manuais/p-r-software.pdf/@@download/file | S62 | https://site.cff.org.br/noticia/Noticias-gerais/30/10/2026/anvisa-prorroga-ate-3-3-2027-prazo-para-adaptacao-ao-sncr |
| S63 | https://www.gov.br/anvisa/pt-br/assuntos/regulamentacao/agenda-regulatoria/agenda-2026-2027/arquivos/portal_lista_final_ar_2026-2027.pdf/@@download/file | S64 | https://release.debian.org/ |
| S65 | https://bugs.debian.org/cgi-bin/bugreport.cgi?bug=1159631 | S66 | https://tracker.debian.org/pkg/glibc |
| S67 | https://security-tracker.debian.org/tracker/CVE-2026-146838 |  |  |
