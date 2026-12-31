# Panorama de referência: plataformas clínicas multi-tenant

Data de acesso de todas as fontes: 2026-12-31.

## (a) Método e limites

- Foram lidas páginas públicas: documentação oficial, repositórios, feeds de release, especificações e normas. Nenhum código de terceiros foi instalado ou executado.
- Cada afirmação traz um código [Fnn]. A seção (e) liga o código à URL aberta. O backlog traz as URLs por extenso.
- "não verificado" significa que a página não abriu, que o fato não está publicado ou que não foi procurado a fundo. Não significa que o recurso não existe.
- Trechos marcados com "Inferência" são conclusão deste documento, não da fonte.
- Critérios mensuráveis do backlog são propostas deste documento. Não vêm das fontes.
- Documentação comercial descreve o que o fornecedor declara. Nada foi testado em conta real.
- Nenhum fórum ou site de avaliação foi usado como fonte.
- As normas são descritas como fatos, com número de artigo. O texto não conclui conformidade nem substitui parecer jurídico ou regulatório.

## (b) Comparação por produto

### Código aberto: licença e versão

| Produto | Licença | Versão observada | Fonte |
|---|---|---|---|
| OpenMRS (core e O3) | MPL 2.0; o README de um módulo cita "MPL 2.0 w/ HD" | core 2.8.10 (2026-10-06); aplicação de referência O3 3.8.0 (2026-10-20) | F01, F02, F03, F08 |
| OpenEMR | GPL v3 | 8.6.0 (2026-12-09) | F04, F05 |
| Bahmni | bahmni-docker: MIT; bahmni-core: MPL 2.0 | bahmni-docker 2.0.0-lite (2026-09-24) | F06, F07, F09 |
| Medplum | Apache 2.0 | 5.3.2 (2026-12-30) | F10, F11 |
| HAPI FHIR | Apache 2.0 | 9.0.1 (2026-12-10); a linha 8.12.2 saiu em 2026-12-18 | F12, F13 |
| Marley Health (antigo Frappe/ERPNext Healthcare) | GPL v3 | 16.13.1 (2026-12-27) | F14, F15 |
| PsicoDesk ("Healthly") | AGPL 3.0 ou posterior | versão: não verificado; atividade em 2026-12-20 | F16, F17 |
| saas-fala-atipica | nenhuma licença localizada; `LICENSE` na raiz retorna 404 | versão: não verificado; atividade em 2026-12-27 | F18 |
| saas-nova-crm | README declara MIT, mas `LICENSE` na raiz retorna 404 | 0.1.0 no `package.json`; atividade em 2026-09-25 | F19, F20 |
| Cal.diy (repositório `calcom/cal.com`) | MIT, sem os recursos corporativos | 6.2.0 (2026-03-01) | F21, F22 |

GNU Health não foi pesquisado; o Marley Health cobriu a opção do escopo.

### Código aberto: mecanismos

| Produto | Tenancy | Perfil e permissão | Agenda | Modelos de prontuário | Portal | Financeiro | API |
|---|---|---|---|---|---|---|---|
| OpenMRS O3 | Tenancy: não verificado. Há módulo separado de filtro de dados [F23] e projeto de acesso por local [F24] | Detalhe: não verificado (página pública de papéis não abriu) | Módulos de agendamento e filas [F25] | Esquema JSON com validação, condição, subformulário e tradução; construtor visual [F26] | não verificado | não verificado | não verificado |
| OpenEMR | Várias unidades na mesma instalação [F27]; isolamento por cliente: não verificado | ACL por área e ação: distingue "minhas consultas" de "quaisquer consultas" e tem nível de sensibilidade [F28] | Repetição de consultas; `wsome` impede marcação dupla e fora do modelo do profissional [F27, F28] | Formulários configuráveis por layout [F28] | Sim [F27] | Faturamento, com foco nos EUA (X12, UB-04) [F27] | REST, FHIR R4 e SMART on FHIR 2.2.0 [F29] |
| Bahmni | não verificado | Papel `Appointments:FullAccess` e privilégio separado para administrar serviços [F08] | Módulo próprio desde a versão 0.90 [F30] | não verificado | não verificado | O site descreve faturamento no conjunto [F31] | não verificado |
| Medplum | Projeto como contêiner isolado, ou vários clientes num projeto separados por política [F32, F33] | `ProjectMembership` liga usuário, projeto, perfil e políticas; política filtra por recurso, campo e interação [F34, F35] | FHIR `Schedule`, `Slot`, `Appointment`; o módulo de agenda inteiro está em beta [F36] | FHIR `Questionnaire` com construtor [F37] | Paciente é um tipo de perfil do vínculo [F34, F38] | não verificado em detalhe | FHIR R4 [F36] |
| HAPI FHIR | Identificação do tenant pela URL [F39] e partições no servidor JPA [F40] | Interceptadores definem a partição de leitura e escrita [F40] | Não é aplicação clínica pronta | Não se aplica | Não se aplica | Não se aplica | FHIR |
| Marley Health | O framework é multi-tenant com um banco por site [F41] | Papéis por tipo de documento, níveis por campo e restrição por valor [F42] | Atendimento ambulatorial; recorrência: não verificado | Metadados do framework; detalhe: não verificado | Citado no README [F43] | Integra contabilidade do ERPNext [F43] | REST [F43] |
| PsicoDesk | Separação entre clínicas; unidades são só cadastro administrativo [F44] | Cargo da clínica mais escopo por vínculo com o paciente [F45] | Recorrência consta como entrega futura [F44] | 83 modelos em 14 áreas, segundo o README [F16] | Conta própria; não mostra o prontuário integral [F46] | Saldo, repasse manual, pacotes; guia TISS de consulta [F44, F46] | HTTP com Swagger [F44] |
| saas-fala-atipica | Vínculos por criança, família, profissional e instituição [F18] | Vínculo consultado dentro da transação, em HTTP e Socket.IO [F47] | não verificado | não verificado | Aplicativo próprio da família [F18] | não verificado | HTTP v1 e Socket.IO [F47] |
| saas-nova-crm | RLS por organização, segundo o README [F19] | Visibilidade por papel aplicada em política SQL [F48] | não verificado | Não é produto clínico | não verificado | Funil comercial [F19] | não verificado |

### Comercial: o que a documentação pública declara

| Produto | Tenancy | Perfil e permissão | Agenda | Modelos de prontuário | Portal | Financeiro | API | Licença | Fonte |
|---|---|---|---|---|---|---|---|---|---|
| Cliniko | Conta por clínica, em "shards" regionais na URL da API | Seis papéis fixos; o administrador que não é profissional lê, mas não escreve evolução | Edição pode ser aplicada a toda a série de repetição | Modelo de evolução é recurso da API | Marcação on-line existe; portal completo: não verificado | Fatura, pagamento, despesa; papel contábil sem acesso ao formulário do paciente | Pública, chave com as permissões do usuário, 200 requisições por minuto | Proprietária | F49, F50, F51 |
| Jane | Conta com vários locais | Níveis de acesso mais restrições por pessoa | Série com data final; lista cada data como livre, conflito ou indisponível | Modelos de prontuário | "My Account" do paciente | Recebimento e relatórios por nível | não verificado | Proprietária | F52, F53, F54, F55 |
| SimplePractice | não verificado | não verificado (a central de ajuda recusou o acesso, HTTP 403) | não verificado | não verificado | Página comercial do portal abriu; regras de acesso não verificadas | Assinatura por plano, com acréscimo por clínico | não verificado | Proprietária | F56, F57 |
| Feegow | Licença com unidades | Quatro ações por permissão; regras reutilizáveis; só o usuário mestre configura | API cria, remarca e cancela; recorrência de consulta: não verificado | Cinco tipos de formulário; formulário com registros não pode ser editado nem excluído | não verificado | Contas, repasses, centro de custo, guias, NFS-e na API | REST v1.0 pública | Proprietária | F58, F59, F60, F61 |
| iClinic | Conta com várias clínicas | Recepção vê agenda, cadastro e faturamento; administrador ganha configuração e gestão | Vínculo recepção-profissional define agendas visíveis; recorrência: não verificado | Seções e campos editáveis pelo profissional | não verificado | Finanças e lotes TISS na central de ajuda | não verificado | Proprietária | F62, F63, F64, F65 |
| Amplimed | Vários profissionais e unidades | não verificado (nenhuma central de ajuda pública abriu) | Agenda on-line e controle de recursos | Prontuário por especialidade | Aplicativo do paciente citado | Repasse, TISS e nota fiscal | não verificado | Proprietária; termos de uso públicos | F66, F67 |

### Observações que a tabela não comporta

- Feegow: a permissão alterada só vale depois que o usuário sai e entra de novo [F59]. O ASVS 5.0.0, requisito 8.3.2 (nível 3), pede aplicação imediata ou controle compensatório [F88].
- Feegow: trocar o e-mail anula o convite anterior. O próprio usuário define a senha, e o convite tem prazo de expiração visível [F60].
- iClinic: em outro fluxo, o administrador define a senha inicial da recepcionista [F63].
- Jane: a nota de psicoterapia é visível só para o autor, e essa privacidade não pode ser alterada. O recurso é restrito a clínicas dos EUA [F53, F55].
- Jane: mudar a privacidade padrão afeta só prontuários novos. Acesso total não abre automaticamente notas de terceiros [F53].
- Amplimed: os termos colocam o cliente como controlador e a empresa como operadora (LGPD). Após rescisão por falta de pagamento, o cliente tem até 30 dias para pedir os dados; depois eles são removidos [F67].
- PsicoDesk: nenhum plano comercial bloqueia prontuários nem controla permissão clínica [F68].
- PsicoDesk: revogar acesso no servidor não recolhe dados já sincronizados em dispositivos [F45].

## (c) Achados por mecanismo

### 1. PostgreSQL RLS

Fatos da documentação do PostgreSQL 19, versão atual em 2026-12-31:

- Superusuário e papel com `BYPASSRLS` sempre ignoram RLS. O dono da tabela também ignora, salvo com `FORCE ROW LEVEL SECURITY` [F69].
- RLS habilitado sem política nega tudo. `TRUNCATE` e `REFERENCES` não passam por RLS [F69].
- Políticas permissivas se combinam com OR; políticas restritivas, com AND [F69].
- Verificação de unicidade, chave primária e chave estrangeira sempre ignora RLS. Um erro de duplicidade pode revelar que o valor existe em outro tenant [F69, F70].
- View comum aplica as políticas do dono da view. Com `security_invoker = true`, aplica as de quem consulta [F71].
- Política que consulta outra tabela pode ter condição de corrida e ler permissão antiga [F69].
- `row_security = off` não ignora RLS; gera erro se a consulta fosse filtrada. Serve para backup que não pode omitir linhas em silêncio [F69].
- `SET LOCAL` e `set_config(..., true)` valem só até o fim da transação [F72, F73].
- No PgBouncer em modo transação, `SET`/`RESET` de sessão e advisory lock de sessão não funcionam [F74].

Armadilha prática registrada em repositório público: uma política permissiva `FOR ALL` criada para escrita também libera leitura e anula uma política de `SELECT` mais estreita. A correção foi separar políticas por comando [F48]. O mesmo repositório revogou `EXECUTE` de `PUBLIC` em funções `SECURITY DEFINER` [F75].

Trade-offs:

- RLS protege contra filtro esquecido, mas não substitui a autorização por papel e por vínculo clínico.
- Contexto por transação é compatível com pooling, mas obriga toda consulta a rodar dentro de transação. Inferência a partir de F72 e F74.
- Chave única e estrangeira com `tenant_id` reduz o canal lateral e impede referência cruzada. Custa índices maiores e migração de chaves. Inferência a partir de F69 e F70.

### 2. Fronteira de tenancy

- Medplum documenta dois modelos. Um projeto por cliente dá fronteira externa, mas exige hospedagem própria. Vários clientes num projeto dependem de política correta [F32, F33].
- Um projeto por cliente não implica banco separado, e o operador do servidor mantém superpoderes [F32].
- Frappe usa um banco por site [F41]. HAPI usa partição lógica com um único espaço de IDs, em que o cliente pode deduzir IDs de outra partição [F40].
- Medplum compartilha catálogos por projeto ligado, somente leitura, com lista explícita de tipos exportados. A partir da v6, omitir a lista não exporta nada [F32]. A documentação já descreve a v6, embora a última release vista seja 5.3.2.
- Hierarquia organizacional não concede acesso por si. O acesso regional é expandido em uma concessão por clínica [F33].
- A mesma página avisa que concessões separadas se somam: uma concessão por equipe não estreita uma concessão ampla por clínica [F33].

Trade-off: banco por tenant simplifica backup, restauração e saída do cliente, mas multiplica migrações. Banco compartilhado simplifica operação e catálogos, mas exige prova contínua de isolamento. Inferência.

### 3. Vínculo e convite

- Medplum, WorkOS e Auth0 separam a identidade do vínculo com a organização. Uma pessoa pode ter vários vínculos [F34, F76, F79].
- O papel concedido por convite no Auth0 vale só no login por aquela organização [F80].
- WorkOS usa três estados: `pending`, `active` e `inactive`. Desativar revoga todas as sessões ativas, e reativar mantém o papel anterior [F76].
- Medplum recomenda desativar o vínculo em vez de apagar, para preservar a trilha e o histórico [F34].
- O convite é ligado a um e-mail e a uma organização. Só convite pendente pode ser revogado. Quem tem vários convites entra apenas na organização cujo link usou [F77].
- WorkOS alerta: convite permite entrar na organização, não assumir uma conta existente. Quem já tem conta deve autenticar-se [F77].
- Auth0 exige que o convidado entre com o e-mail convidado [F80]. No Clerk, por padrão só administradores convidam [F78].
- Medplum: o login seleciona um vínculo, que define perfil e permissões da sessão [F38].
- Para acesso emergencial, Medplum recomenda escopo mínimo, prazo curto e registro de quem pediu, quem aprovou, motivo e revogação [F35].

Trade-off: sessão com um vínculo ativo é mais simples de auditar e combina com `SET LOCAL`. Sessão com vários vínculos dá visão conjunta, mas amplia o raio de um erro. Inferência.

### 4. Plano, permissão e feature flag

- Stripe define entitlement como o acesso do cliente a uma funcionalidade comprada. Avisa o sistema para liberar ou retirar conforme a assinatura [F81].
- Mudança de funcionalidade no produto vale para assinaturas existentes só no próximo período de cobrança. Funcionalidade arquivada continua gerando entitlement se ligada a produto [F81].
- Fowler distingue flag de release, de curta duração, de flag de permissão, que pode durar anos e é avaliada por requisição [F82].
- No ASVS, autorização trata de função, dado e campo (8.2.1 a 8.2.3), controle entre tenants (8.4.1, nível 2) e camada de serviço confiável (8.3.1) [F88].

Modelo decorrente (inferência): a decisão é a conjunção de quatro perguntas, avaliadas no backend.

1. O tenant contratou a funcionalidade?
2. O papel do vínculo permite a ação?
3. O vínculo com o paciente ou o registro permite este dado?
4. A flag operacional está ligada?

Trade-off: a separação gera mais tabelas e mais casos de teste. Em troca, inadimplência não vira perda de acesso ao prontuário.

### 5. Recorrência

- `RRULE` sem `COUNT` nem `UNTIL` repete para sempre. `COUNT` inclui a ocorrência de `DTSTART` [F83, seção 3.3.10].
- Ocorrência em data inválida ou hora local inexistente deve ser ignorada e não contada [F83, seção 3.3.10].
- `EXDATE` remove datas (3.8.5.1). `RECURRENCE-ID` identifica a ocorrência pela data original, mesmo após remarcação (3.8.4.4) [F83].
- `THISANDFUTURE` desloca todas as ocorrências seguintes pela mesma diferença. A norma avisa que isso não serve para séries complexas e sugere truncar a série original [F83, seção 3.8.4.4].
- Cal.com limita a série a 32 ocorrências e verifica disponibilidade só nos três primeiros meses. Datas posteriores podem conflitar [F84].
- Cal.com não combina recorrência com vagas múltiplas nem com pagamento [F84].
- Jane mostra cada data como livre, conflito ou indisponível antes de gravar, e envia uma única notificação [F54].
- Medplum calcula horários livres sob demanda e grava só os ocupados ou bloqueados [F36].

Trade-off: materializar ocorrências permite restrição de conflito no banco e status por sessão, mas exige horizonte limitado. Expandir em leitura economiza linhas, mas complica conflito, cobrança e auditoria. Inferência.

### 6. Webhook e idempotência

- A assinatura é calculada sobre o corpo bruto. Alterar o corpo antes da verificação quebra a validação [F85].
- A Stripe pode entregar o mesmo evento mais de uma vez e não garante ordem. Recomenda registrar o ID do evento e não usar `created` para ordenar [F85].
- Em produção, a Stripe tenta entregar por até três dias, com atraso exponencial [F85].
- A recomendação é responder 2xx rapidamente e processar em fila assíncrona [F85].
- Chave de idempotência na API v1 guarda o primeiro resultado, inclusive erro 500. Pode ser removida após pelo menos 24 horas. Parâmetros diferentes com a mesma chave geram erro [F86].
- A chave não deve conter dado sensível, como e-mail [F86].

Trade-off: caixa de entrada persistida com ID único acrescenta tabela e worker, mas torna a duplicata inofensiva. Um banco PostgreSQL basta para começar, sem broker. Inferência.

### 7. Anvisa: Perguntas e Respostas de SaMD, versão 2

Documento de outubro de 2026, noticiado em 2026-12-24. É orientativo, sem caráter vinculante, e trata da RDC 657/2022 e da RDC 751/2022 [F89, F90].

| Tema | O que o documento afirma | Item |
|---|---|---|
| Agenda e prontuário | Não são SaMD, salvo função automática de diagnóstico, triagem ou sugestão de tratamento | Seção 1, 2.9 |
| Módulo de recomendação no prontuário | Enquadra-se na Regra 11. Se for separável, regulariza-se o módulo; se não, pode ser o sistema todo | Seção 1, 3.9 |
| Base de interações | Consulta não é SaMD. Análise automática da prescrição de um paciente pode ser, se for além de cruzar informações da bula | Seção 1, 2.22 |
| Cálculo transparente | Só sai do enquadramento se mostrar etapas, valores intermediários, fonte, acesso à fonte e se basear em método consolidado ou bula. Falta de um elemento basta para ser "caixa preta" | Seção 1, 5.1 a 5.3 |
| Protocolo no prontuário | Toda a árvore de decisão visível funciona como consulta. Etapa oculta pode torná-lo SaMD | Seção 1, 5.4 |
| Software configurável | Enquadra-se pela configuração de maior risco que o sistema aceita. Mostrar a fórmula ou o protocolo e quem o definiu pode afastar o enquadramento | Seção 1, 5.5, 5.6 e 5.10 |
| Bloqueio de dose | É SaMD. Pode ficar fora se reproduzir só a bula, indicar a fonte e não fizer processamento adicional | Seção 1, 5.8 |
| Alerta e bloqueio | Recomendação tem o mesmo peso regulatório de um bloqueio | Seção 1, 5.9 |
| Código aberto e gratuidade | Não dispensam regularização. Termo de uso não transfere a responsabilidade | Seção 4, 4.1; Seção 8, 1.3 |
| LLM de terceiros | Função clínica não pode depender de API sobre a qual o fabricante não tem controle, salvo se o terceiro estiver regularizado. RAG e guardrails não suprem isso | Seção 4, 5.7 |

O enquadramento de um produto concreto depende da finalidade declarada e da função exercida. Este documento não o determina.

### 8. LGPD (Lei 13.709/2018) e incidentes

- Art. 5º, II: dado de saúde é dado pessoal sensível [F91].
- Art. 11: bases para tratar dado sensível. O inciso II, "f", trata da tutela da saúde por profissionais, serviços de saúde ou autoridade sanitária [F91].
- Art. 13: estudos em saúde pública. Dados ficam no órgão de pesquisa, em ambiente controlado, com anonimização ou pseudonimização sempre que possível [F91].
- Art. 14: dados de crianças e adolescentes, no seu melhor interesse [F91].
- Arts. 15 e 16: término e eliminação. O art. 16, I, autoriza conservar para cumprir obrigação legal ou regulatória [F91].
- Art. 18: direitos do titular, como acesso, correção e portabilidade. O inciso VI ressalva as hipóteses do art. 16 [F91].
- Art. 20: revisão de decisão tomada unicamente por tratamento automatizado [F91].
- Art. 37: controlador e operador mantêm registro das operações. Art. 46: medidas de segurança desde a concepção [F91].
- Art. 48: comunicação de incidente. A Resolução CD/ANPD 15/2024 fixa três dias úteis para o controlador, ressalvada legislação específica [F91, F92].

### 9. Guarda e acesso ao prontuário

| Norma | Prazo mínimo | Detalhe |
|---|---|---|
| Lei 13.787/2018, art. 6º | 20 anos do último registro | O § 5º inclui prontuários nativos digitais. O § 1º admite prazos diferentes em regulamento. O § 2º permite devolver ao paciente [F93] |
| Resolução CFM 1.821/2007, arts. 7º e 8º | Guarda permanente para arquivado eletronicamente; 20 anos para papel não digitalizado | O art. 3º condiciona sistema sem papel ao nível NGS2. O art. 10 foi revogado pela Resolução 2.218/2018 [F94] |
| Parecer CFM 19/2026 | Descarte após 20 anos | Exige termo com paciente, número, data do último registro e método, guardado permanentemente. Trata de prontuário em papel [F95] |
| Resolução CFP 001/2009, art. 4º, § 1º | 5 anos | Ampliável por lei, ordem judicial ou caso específico [F96] |
| Manual CFP (2025) | 5 anos para registro documental; 20 anos para prontuário em serviço de saúde, pela Lei 13.787/2018 | Não recomenda usar 5 anos como parâmetro para crianças e adolescentes [F97] |
| Resolução COFFITO 414/2012, art. 6º, I | 5 anos do último registro | A relação com os 20 anos da Lei 13.787/2018 não foi verificada em fonte do COFFITO [F98] |

Psicologia, partes restritas:

- Há dois registros. O prontuário é de acesso integral do usuário ou representante (art. 5º, II). O registro documental serve para o que não pode ser compartilhado (art. 1º) [F96].
- Resultado de instrumento de avaliação psicológica fica em pasta de acesso exclusivo do psicólogo (art. 2º). No texto original é o inciso V; na redação da Resolução 5/2010 é o VI [F96, F99].
- Essa troca importa: o art. 5º, I, manda o prontuário conter os incisos I a V. Na redação atual, o material de teste fica fora [F99].
- A Resolução CFP 5/2025, sobre estágio, diz expressamente que esses documentos não integram o prontuário (art. 14) [F100].
- O manual indica o registro documental para hipóteses diagnósticas e interpretações não compartilhadas [F97].
- Em serviço multiprofissional há prontuário único, só com o necessário aos objetivos do trabalho (art. 6º) [F96].
- O acesso do Sistema Conselhos vale para os dois registros [F97].

### 10. Acessibilidade e segurança

- WCAG 2.2 é Recomendação do W3C de 5 de outubro de 2023, atualizada em 12 de dezembro de 2024. Acrescenta nove critérios e remove o 4.1.1 [F101, F102].
- Critérios novos de nível A e AA: 2.4.11 foco não encoberto, 2.5.7 alternativa ao arraste, 2.5.8 alvo de 24 por 24 pixels CSS, 3.2.6 ajuda consistente, 3.3.7 entrada redundante e 3.3.8 autenticação acessível [F101, F102].
- Uma agenda com arrastar e soltar é afetada pelo 2.5.7. Um login com desafio cognitivo é afetado pelo 3.3.8. Inferência.
- OWASP ASVS: versão estável 5.0.0, de 2025-05-30. O projeto recomenda citar no formato `v5.0.0-8.4.1`, porque os números mudam entre versões [F87, F103].

### 11. Interoperabilidade brasileira

- A RNDS usa FHIR R4, com autenticação por certificado digital em TLS mútuo, credenciamento e ambiente de homologação separado [F104].
- PsicoDesk limita seu conector à homologação e a dados sintéticos, com verificação local antes do envio [F46].

## (d) Backlog priorizado de oportunidades

A tabela está agrupada por onda. A coluna P indica a prioridade dentro da onda: P1 vem antes.

| P | Onda | Oportunidade | Fonte (URL) | O que foi observado | Trade-off | Decisão sugerida | Critério mensurável |
|---|---|---|---|---|---|---|---|
| P1 | v1.4 tenancy | RLS forçado com papel de aplicação sem privilégio | https://www.postgresql.org/docs/current/ddl-rowsecurity.html | Dono e `BYPASSRLS` ignoram RLS | Migração passa a usar papel separado | implementar | Teste de catálogo: 100% das tabelas com `tenant_id` têm RLS e `FORCE`; o papel da aplicação não é dono nem tem `BYPASSRLS` |
| P1 | v1.4 tenancy | Contexto de tenant por transação | https://www.postgresql.org/docs/current/functions-admin.html e https://www.pgbouncer.org/features.html | `is_local` vale só na transação; `SET` de sessão falha em pooling por transação | Exige transação em toda consulta | implementar | Teste com conexão reutilizada entre dois tenants: zero linhas do outro; sem contexto, zero linhas |
| P1 | v1.4 tenancy | Chaves únicas e estrangeiras com `tenant_id` | https://www.postgresql.org/docs/current/sql-createpolicy.html | Integridade referencial ignora RLS e revela existência | Índices maiores, migração de chaves | implementar | Mesmo identificador aceito em dois tenants; referência cruzada recusada pelo banco |
| P1 | v1.4 tenancy | Views com `security_invoker` e políticas por comando | https://www.postgresql.org/docs/current/sql-createview.html e https://raw.githubusercontent.com/PedroReoli/saas-nova-crm/main/supabase/migrations/20260717200000_0035_visibility_mode_conversation_rls.sql | View usa políticas do dono; `FOR ALL` também libera leitura | Mais políticas para manter | adaptar | CI falha se houver view sobre tabela com RLS sem `security_invoker`, ou `FOR ALL` permissivo não justificado |
| P1 | v1.4 tenancy | Identidade separada do vínculo, com estados | https://workos.com/docs/authkit/users-organizations e https://www.medplum.com/docs/user-management | `pending`, `active`, `inactive`; desativar revoga sessões e preserva histórico | Mais uma junção em cada requisição | implementar | Após desativar, a próxima requisição da sessão existente é negada; a autoria antiga continua legível |
| P1 | v1.4 tenancy | Convite de uso único, por e-mail e tenant | https://workos.com/docs/authkit/invitations e https://auth0.com/docs/manage-users/organizations/configure-organizations/invite-members | Convite não pode assumir conta existente; só pendente é revogável | Depende de envio de e-mail; modo auto-hospedado precisa de link manual | adaptar | Testes negativos para token expirado, revogado, reutilizado, de outro e-mail e de conta existente sem login |
| P1 | v1.4 tenancy | Permissão reavaliada a cada requisição | https://raw.githubusercontent.com/OWASP/ASVS/v5.0.0/5.0/en/0x17-V8-Authorization.md e https://ajuda.feegow.com/support/solutions/articles/67000750559 | ASVS 8.3.2 pede efeito imediato; um produto exige novo login | Consulta extra ou cache com invalidação | implementar | Mudança de papel vale na requisição seguinte, sem novo login |
| P1 | v1.4 tenancy | Inventário de funções clínicas frente ao documento da Anvisa | https://www.gov.br/anvisa/pt-br/centraisdeconteudo/publicacoes/produtos-para-a-saude/manuais/p-r-software.pdf/@@download/file | Bloqueio, alerta, dose, protocolo configurável e LLM têm orientação específica | Pode limitar funções oferecidas em produção | implementar | Cada função de risco registrada com item citado, fonte exibida e situação; módulo desligável por tenant |
| P1 | v1.5 agenda+prontuário | Dois registros em psicologia: prontuário e registro restrito | https://www.crpsp.org/uploads/impresso/343561/rR8gsC7_c6JCNIuHjWFzM3m1w_moPlFs.pdf e https://site.cfp.org.br/wp-content/uploads/2025/11/Manual_Orientativo.pdf | Material de teste é exclusivo do psicólogo; prontuário é acessível ao usuário | Exige sucessão de custódia quando o autor sai | implementar | Administrador, outra profissão, portal, busca, exportação e IA não obtêm conteúdo nem contagem do restrito |
| P1 | v1.5 agenda+prontuário | Retenção por classe de registro | https://www2.camara.leg.br/legin/fed/lei/2018/lei-13787-27-dezembro-2018-787543-publicacaooriginal-157119-pl.html e https://site.cfp.org.br/wp-content/uploads/2025/11/Manual_Orientativo.pdf | 5 e 20 anos convivem; menores exigem regra própria | Prazo depende de revisão jurídica da clínica | implementar | Prazo configurável por classe; eliminação bloqueada antes do prazo ou com retenção legal; termo gerado e preservado |
| P1 | v1.5 agenda+prontuário | Modelo de prontuário versionado e imutável após uso | https://ajuda.feegow.com/support/solutions/articles/67000168703 | Formulário com registro não pode ser editado nem excluído | Duplicação de versões | adaptar | Registro antigo renderiza na versão original; publicar nova versão não altera nenhum registro |
| P2 | v1.5 agenda+prontuário | Modelo em JSON com validação e condição | https://raw.githubusercontent.com/openmrs/openmrs-esm-form-engine-lib/main/README.md e https://www.medplum.com/docs/questionnaires | Esquema declarativo com condição, subformulário e tradução | Motor completo é caro; expressão livre amplia o risco | adaptar | Subconjunto fechado de tipos; validação no backend; nenhum código executável no esquema |
| P2 | v1.5 agenda+prontuário | Recorrência com subconjunto de RRULE e ocorrências materializadas | https://www.rfc-editor.org/rfc/rfc5545.txt | Regras para fuso, `EXDATE`, `RECURRENCE-ID` e limite | Horizonte máximo e rotina de extensão | adaptar | Testes para dia 31, fuso, exceção, "só esta", "esta e seguintes" e "todas" |
| P2 | v1.5 agenda+prontuário | Prévia de conflitos da série inteira | https://jane.app/guide/recurring-appointments e https://cal.com/help/event-types/create-recurring | Jane classifica cada data; Cal.com só garante três meses | Consulta maior no momento da marcação | implementar | Toda ocorrência gravada foi verificada; duas gravações concorrentes não ocupam o mesmo horário |
| P2 | v1.5 agenda+prontuário | Escopo por vínculo com o paciente, além do papel | https://raw.githubusercontent.com/PedroReoli/PsicoDesk/main/.docs/cuidado-multiprofissional.md e https://www.medplum.com/docs/access/multi-tenant-access-policy | Cargo e vínculo são combinados; concessões separadas se somam | Mais manutenção de vínculos | adaptar | Profissional sem vínculo recebe negação auditada; teste prova conjunção, não soma |
| P2 | v1.5 agenda+prontuário | Acesso emergencial temporário | https://www.medplum.com/docs/access/access-policies | Escopo mínimo, prazo curto, motivo e aprovador registrados | Exige revisão humana posterior | implementar | Concessão expira sozinha; 100% dos acessos têm motivo e entram em fila de revisão |
| P2 | v1.6 portal | Conta do paciente separada da conta da equipe | https://www.medplum.com/docs/access/tenant-selector e https://raw.githubusercontent.com/PedroReoli/PsicoDesk/main/.docs/portal-e-integracoes.md | O vínculo seleciona perfil e permissão; sessão da equipe não autentica paciente | Quem é funcionário e paciente troca de contexto | implementar | Token de equipe é recusado no portal e vice-versa |
| P2 | v1.6 portal | Liberação explícita de documento e pedido de acesso ao prontuário | https://www2.camara.leg.br/legin/fed/lei/2018/lei-13709-14-agosto-2018-787077-normaatualizada-pl.html | LGPD, art. 18, dá acesso; a Resolução CFP 001/2009, art. 5º, II, garante acesso integral ao prontuário (https://site.cfp.org.br/wp-content/uploads/2009/04/resolucao2009_01.pdf) | Liberação item a item não substitui o atendimento ao pedido integral | implementar | Todo pedido tem protocolo, prazo e resposta; a exportação do prontuário não inclui o registro restrito |
| P2 | v1.6 portal | Representação de menor com vínculo próprio | https://www2.camara.leg.br/legin/fed/lei/2018/lei-13709-14-agosto-2018-787077-normaatualizada-pl.html | Art. 14 trata de crianças e adolescentes | Conflito entre responsáveis precisa de decisão humana | implementar | Responsável acessa só o dependente vinculado; a revogação tem efeito imediato |
| P2 | v1.6 portal | Requisitos WCAG 2.2 na agenda e no login | https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/ | Alternativa ao arraste, alvo mínimo e autenticação acessível | Teste manual continua necessário | implementar | Remarcação feita só com teclado e só com cliques; colar senha permitido; alvos de 24 por 24 ou exceção registrada |
| P1 | v1.7 financeiro | Quatro decisões separadas: plano, papel, vínculo e flag | https://docs.stripe.com/billing/entitlements e https://martinfowler.com/articles/feature-toggles.html | Entitlement é compra; flag de permissão é outra categoria | Mais combinações de teste | implementar | Tabela de decisão coberta por testes; plano nunca concede acesso a dado clínico |
| P1 | v1.7 financeiro | Inadimplência sem perda do prontuário | https://www.amplimed.com.br/wp-content/uploads/2025/12/2025.12.01-Termos-e-Condicoes-Gerais-de-Uso-.pdf e https://raw.githubusercontent.com/PedroReoli/PsicoDesk/main/.docs/comercial.md | Um fornecedor remove dados 30 dias após rescisão; outro nunca bloqueia prontuário | Custo de armazenar conta suspensa | implementar | Tenant suspenso mantém leitura e exportação; nenhuma rotina de cobrança elimina registro clínico |
| P2 | v1.7 financeiro | Caixa de entrada de webhooks | https://docs.stripe.com/webhooks | Entrega duplicada e fora de ordem; assinatura no corpo bruto | Tabela e worker adicionais | implementar | Mesmo evento enviado dez vezes gera um efeito; ordem invertida chega ao mesmo estado; assinatura inválida não grava |
| P2 | v1.7 financeiro | Chave de idempotência nas rotas de escrita financeira | https://docs.stripe.com/api/idempotent_requests | Mesma chave com parâmetros diferentes gera erro | Guarda e expiração de respostas | adaptar | Repetição concorrente cria um lançamento; chave única por tenant e sem dado pessoal |
| P3 | v1.7 financeiro | Guia TISS | https://raw.githubusercontent.com/PedroReoli/PsicoDesk/main/.docs/portal-e-integracoes.md | Projeto aberto exporta uma guia de consulta e lista as lacunas | Regras por operadora e versões da ANS | adiar | Retomar com caso de uso definido e validação contra o esquema oficial vigente |
| P2 | v1.8 i18n+interop | Fachada FHIR R4 em vez de armazenamento FHIR | https://hapifhir.io/hapi-fhir/docs/server_jpa_partitioning/partitioning.html e https://fhir.saude.gov.br/pt-BR/integracao.html | RNDS usa FHIR R4; partições do HAPI têm limitações listadas | Mapeamento manual por recurso | adaptar | Recursos exportados validam no perfil escolhido; nenhum recurso cruza tenant |
| P2 | v1.8 i18n+interop | Catálogo global somente leitura, separado do tenant | https://www.medplum.com/docs/access/projects | Compartilhamento com lista explícita de tipos exportados | Personalização local precisa de sobreposição | adaptar | Tenant lê o catálogo, não escreve; dado clínico nunca aparece no espaço global |
| P3 | v1.8 i18n+interop | Conector RNDS restrito à homologação | https://fhir.saude.gov.br/pt-BR/integracao.html | Exige certificado e credenciamento | Depende de estabelecimento habilitado | adiar | Só iniciar com credencial de homologação e dados sintéticos |
| P2 | v1.9 mobile | Cache mínimo, cifrado e com expiração | https://raw.githubusercontent.com/PedroReoli/PsicoDesk/main/.docs/cuidado-multiprofissional.md | Revogar no servidor não recolhe cópia offline | Menos uso sem conexão | implementar | Registro restrito nunca vai ao dispositivo; cache expira sem contato com o servidor |
| P3 | v1.9 mobile | Sincronização bidirecional com criptografia de ponta a ponta | https://raw.githubusercontent.com/PedroReoli/PsicoDesk/main/README.md | Lotes cifrados, confirmação idempotente e fila offline | Conflito clínico, perda de chave e busca no servidor | adiar | Reavaliar após medir necessidade real de escrita offline |
| — | qualquer | Copiar código de repositório sem licença localizada | https://github.com/PedroReoli/saas-fala-atipica | Nenhuma licença encontrada | Não há permissão de uso verificada | rejeitar | Nenhum trecho incorporado; só ideias descritas com fonte |
| — | qualquer | Incorporar código AGPL ou GPL sem análise | https://raw.githubusercontent.com/PedroReoli/PsicoDesk/main/LICENSE e https://raw.githubusercontent.com/openemr/openemr/master/LICENSE | AGPL v3 e GPL v3 | Compatibilidade depende da licença do projeto receptor | rejeitar por padrão | Toda dependência nova tem licença registrada antes do merge |
| — | v1.5 agenda+prontuário | Adotar Cal.diy como módulo de agenda | https://raw.githubusercontent.com/calcom/cal.com/main/README.md | MIT, mas o README recomenda uso pessoal e não produtivo; Teams e Organizations foram removidos | Segunda pilha e segundo modelo de tenant | rejeitar | Agenda usa o mesmo banco e as mesmas políticas de tenant |

## (e) Fontes

Todas abertas em 2026-12-31. URLs no formato `releases.atom` são o feed oficial de releases do GitHub; as datas de versão são as do campo `updated`.

| Código | URL | Código | URL |
|---|---|---|---|
| F01 | https://raw.githubusercontent.com/openmrs/openmrs-core/master/LICENSE | F02 | https://github.com/openmrs/openmrs-core/releases.atom |
| F03 | https://github.com/openmrs/openmrs-distro-referenceapplication/releases.atom | F04 | https://raw.githubusercontent.com/openemr/openemr/master/LICENSE |
| F05 | https://github.com/openemr/openemr/releases.atom | F06 | https://raw.githubusercontent.com/Bahmni/bahmni-docker/master/LICENSE |
| F07 | https://raw.githubusercontent.com/Bahmni/bahmni-core/master/LICENSE | F08 | https://raw.githubusercontent.com/Bahmni/openmrs-module-appointments/master/README.md |
| F09 | https://github.com/Bahmni/bahmni-docker/releases.atom | F10 | https://raw.githubusercontent.com/medplum/medplum/main/LICENSE.txt |
| F11 | https://github.com/medplum/medplum/releases.atom | F12 | https://hapifhir.io/hapi-fhir/license.html |
| F13 | https://github.com/hapifhir/hapi-fhir/releases.atom | F14 | https://raw.githubusercontent.com/frappe/health/develop/license.txt |
| F15 | https://github.com/earthians/marley/releases/tag/v16.13.1 | F16 | https://raw.githubusercontent.com/PedroReoli/PsicoDesk/main/README.md |
| F17 | https://raw.githubusercontent.com/PedroReoli/PsicoDesk/main/LICENSE | F18 | https://github.com/PedroReoli/saas-fala-atipica |
| F19 | https://github.com/PedroReoli/saas-nova-crm | F20 | https://raw.githubusercontent.com/PedroReoli/saas-nova-crm/main/package.json |
| F21 | https://raw.githubusercontent.com/calcom/cal.com/main/README.md | F22 | https://github.com/calcom/cal.com/releases.atom |
| F23 | https://raw.githubusercontent.com/openmrs/openmrs-module-datafilter/master/README.md | F24 | https://openmrs.atlassian.net/wiki/spaces/projects/pages/26936199 |
| F25 | https://raw.githubusercontent.com/openmrs/openmrs-esm-patient-management/main/README.md | F26 | https://raw.githubusercontent.com/openmrs/openmrs-esm-form-engine-lib/main/README.md |
| F27 | https://www.open-emr.org/wiki/index.php/OpenEMR_Features | F28 | https://www.open-emr.org/wiki/index.php/Access_Controls_Listing |
| F29 | https://raw.githubusercontent.com/openemr/openemr/master/API_README.md | F30 | https://bahmni.atlassian.net/wiki/spaces/BAH/pages/32604198/Appointment+Scheduling |
| F31 | https://www.bahmni.org/ | F32 | https://www.medplum.com/docs/access/projects |
| F33 | https://www.medplum.com/docs/access/multi-tenant-access-policy | F34 | https://www.medplum.com/docs/user-management |
| F35 | https://www.medplum.com/docs/access/access-policies | F36 | https://www.medplum.com/docs/scheduling |
| F37 | https://www.medplum.com/docs/questionnaires | F38 | https://www.medplum.com/docs/access/tenant-selector |
| F39 | https://hapifhir.io/hapi-fhir/docs/server_plain/multitenancy.html | F40 | https://hapifhir.io/hapi-fhir/docs/server_jpa_partitioning/partitioning.html |
| F41 | https://docs.frappe.io/framework/user/en/basics/sites | F42 | https://docs.frappe.io/framework/user/en/basics/users-and-permissions |
| F43 | https://raw.githubusercontent.com/frappe/health/develop/README.md | F44 | https://raw.githubusercontent.com/PedroReoli/PsicoDesk/main/.docs/gestao-e-privacidade.md |
| F45 | https://raw.githubusercontent.com/PedroReoli/PsicoDesk/main/.docs/cuidado-multiprofissional.md | F46 | https://raw.githubusercontent.com/PedroReoli/PsicoDesk/main/.docs/portal-e-integracoes.md |
| F47 | https://raw.githubusercontent.com/PedroReoli/saas-fala-atipica/main/.docs/engineering/architecture.md | F48 | https://raw.githubusercontent.com/PedroReoli/saas-nova-crm/main/supabase/migrations/20260717200000_0035_visibility_mode_conversation_rls.sql |
| F49 | https://help.cliniko.com/en/articles/1087327-user-security-roles e https://help.cliniko.com/en/ | F50 | https://help.cliniko.com/en/articles/9143638-edit-an-appointment-on-the-calendar |
| F51 | https://docs.api.cliniko.com/ | F52 | https://jane.app/guide/staff-access-levels |
| F53 | https://jane.app/guide/charting-privacy-options | F54 | https://jane.app/guide/recurring-appointments |
| F55 | https://jane.app/guide/psychotherapy-notes e https://jane.app/guide/category/charting | F56 | https://www.simplepractice.com/features/client-portal/ |
| F57 | https://www.simplepractice.com/pricing/ | F58 | https://ajuda.feegow.com/support/solutions/articles/67000741348 e https://docs.feegow.com/ |
| F59 | https://ajuda.feegow.com/support/solutions/articles/67000750559 | F60 | https://ajuda.feegow.com/support/solutions/articles/67000754999 |
| F61 | https://ajuda.feegow.com/support/solutions/articles/67000168703 | F62 | https://intercom.help/iclinic-bc30384852a6/pt-BR/articles/5188489-como-adicionar-usuarios-no-iclinic |
| F63 | https://intercom.help/iclinic-bc30384852a6/pt-BR/articles/5215499-adicionar-recepcionista | F64 | https://intercom.help/iclinic-bc30384852a6/pt-BR/articles/5189815-personalizacao-do-prontuario |
| F65 | https://intercom.help/iclinic-bc30384852a6/pt-BR/ | F66 | https://www.amplimed.com.br/ |
| F67 | https://www.amplimed.com.br/wp-content/uploads/2025/12/2025.12.01-Termos-e-Condicoes-Gerais-de-Uso-.pdf | F68 | https://raw.githubusercontent.com/PedroReoli/PsicoDesk/main/.docs/comercial.md |
| F69 | https://www.postgresql.org/docs/current/ddl-rowsecurity.html | F70 | https://www.postgresql.org/docs/current/sql-createpolicy.html |
| F71 | https://www.postgresql.org/docs/current/sql-createview.html | F72 | https://www.postgresql.org/docs/current/sql-set.html |
| F73 | https://www.postgresql.org/docs/current/functions-admin.html | F74 | https://www.pgbouncer.org/features.html |
| F75 | https://raw.githubusercontent.com/PedroReoli/saas-nova-crm/main/supabase/migrations/20260717190000_0034_hardening_revoke_anon_definer.sql | F76 | https://workos.com/docs/authkit/users-organizations |
| F77 | https://workos.com/docs/authkit/invitations | F78 | https://clerk.com/docs/guides/organizations/add-members/invitations |
| F79 | https://auth0.com/docs/manage-users/organizations/organizations-overview | F80 | https://auth0.com/docs/manage-users/organizations/configure-organizations/invite-members |
| F81 | https://docs.stripe.com/billing/entitlements | F82 | https://martinfowler.com/articles/feature-toggles.html |
| F83 | https://www.rfc-editor.org/rfc/rfc5545.txt | F84 | https://cal.com/help/event-types/create-recurring |
| F85 | https://docs.stripe.com/webhooks | F86 | https://docs.stripe.com/api/idempotent_requests |
| F87 | https://asvs.owasp.org/ | F88 | https://raw.githubusercontent.com/OWASP/ASVS/v5.0.0/5.0/en/0x17-V8-Authorization.md |
| F89 | https://www.gov.br/anvisa/pt-br/assuntos/noticias-anvisa/2026/anvisa-publica-nova-versao-de-perguntas-e-respostas-sobre-software-como-dispositivo-medico | F90 | https://www.gov.br/anvisa/pt-br/centraisdeconteudo/publicacoes/produtos-para-a-saude/manuais/p-r-software.pdf/@@download/file |
| F91 | https://www2.camara.leg.br/legin/fed/lei/2018/lei-13709-14-agosto-2018-787077-normaatualizada-pl.html | F92 | https://www.gov.br/anpd/pt-br/canais_atendimento/agente-de-tratamento/comunicado-de-incidente-de-seguranca-cis |
| F93 | https://www2.camara.leg.br/legin/fed/lei/2018/lei-13787-27-dezembro-2018-787543-publicacaooriginal-157119-pl.html | F94 | https://sistemas.cfm.org.br/normas/arquivos/resolucoes/BR/2007/1821_2007.pdf |
| F95 | https://portal.cfm.org.br/wp-content/uploads/2026/06/19_2026.pdf | F96 | https://site.cfp.org.br/wp-content/uploads/2009/04/resolucao2009_01.pdf |
| F97 | https://site.cfp.org.br/wp-content/uploads/2025/11/Manual_Orientativo.pdf | F98 | https://www.coffito.gov.br/nsite/?p=3177 |
| F99 | https://www.crpsp.org/uploads/impresso/343561/rR8gsC7_c6JCNIuHjWFzM3m1w_moPlFs.pdf | F100 | https://abmes.org.br/arquivos/legislacoes/Resolucao-cfp-005-2025-02-03.pdf |
| F101 | https://www.w3.org/TR/WCAG22/ | F102 | https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/ e https://www.w3.org/WAI/standards-guidelines/wcag/ |
| F103 | https://github.com/OWASP/ASVS/releases.atom | F104 | https://fhir.saude.gov.br/pt-BR/integracao.html |

### Não verificado

- SimplePractice: papéis, notas de psicoterapia e regras do portal. A central de ajuda devolveu HTTP 403.
- Amplimed: permissões, recorrência e API. Nenhuma central de ajuda pública foi encontrada.
- Feegow e iClinic: recorrência de consultas. Feegow: site institucional não respondeu.
- OpenMRS e Bahmni: matriz completa de papéis e privilégios.
- Planalto não respondeu. LGPD e Lei 13.787/2018 foram lidas no site da Câmara; a segunda, na publicação original.
- Vigência atual das resoluções CFM 1.821/2007, CFP 001/2009 e COFFITO 414/2012 em lista oficial consolidada. As duas primeiras são citadas como aplicáveis em documentos de 2026 e 2025 [F95, F97].
- Texto da Resolução CFP 5/2010 na fonte do CFP. A redação alterada foi lida no manual do CRP-SP [F99].
- Normas específicas de farmácia e números de adoção: não pesquisados.
