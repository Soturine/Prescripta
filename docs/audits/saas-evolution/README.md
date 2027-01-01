# Evolução para várias organizações (v1.4 → v2.0)

Registro das ondas que levam o Prescripta de uma instituição para várias. Cada onda acrescenta uma seção aqui e atualiza
o ponto de retomada.

| Documento | Para quê |
| --- | --- |
| [HANDOFF](HANDOFF.md) | Onde parou, o que falta e o que não fazer sozinho |
| [Achados](FINDINGS.md) | Problemas confirmados e como cada um foi fechado |
| [Como cada onda é testada](QA_STRATEGY.md) | Perguntas e provas |
| [Uso das ferramentas](DOGFOOD.md) | O que Assertiva e Derivanta Engine mostraram |
| [Controles negativos](negative-controls.json) | Proteções quebradas de propósito e o teste que percebeu |
| [Além do pedido](BEYOND_THE_REQUEST.md) | O que não foi pedido e apareceu no caminho: defeitos, lacunas e decisões |
| [Manifesto](RUN_MANIFEST.json) | Comandos, versões e resultados |
| [Comparação com outros produtos](../../benchmark/saas-platform-landscape.md) | O que foi aproveitado como ideia |

As decisões estão nas ADR 028 a 049 em [decisões](../../architecture/decisions.md).

## v1.4.0: pedido e entrega

| Pedido | Situação | Onde está |
| --- | --- | --- |
| Decisão de isolamento | Entregue | ADR 028 e 029: mesmo banco, com política de linha em toda tabela com dono |
| Organização, pessoa e vínculo separados | Entregue | `institutions`, `identities`, `users` |
| Criação transacional e repetível | Entregue | `python -m app.cli.organization create` e console |
| Fuso, idioma e ciclo de vida | Entregue | Tela Organização; ativa, suspensa, arquivada, exclusão pedida, apagada |
| Fuso na agenda | Entregue | A unidade nova começa com o fuso da organização e pode ter o seu |
| Transferir a administração | Entregue | Dar a permissão a outra pessoa e retirar a própria. A última administração não sai |
| Convites e início por profissão | Entregue | Uso único, sete dias. Sem envio de e-mail |
| Verificação de CRM ou outro conselho | Não existe | Não há consulta oficial integrada. O sistema não afirma ter verificado |
| Console da plataforma sem dados de pacientes | Entregue | `/platform` |
| Troca de organização conferida no servidor | Entregue | Emite sessão nova e encerra a anterior |
| Permissões ajustáveis | Entregue por pessoa | Cada vínculo tem suas capacidades. Modelos de papel com nome próprio ficam para depois |
| Senha, sessões e segundo fator | Entregue | Segurança da conta; `reset-mfa` na linha de comando |
| Entrada por provedor externo (OIDC) | Adiado | ADR 028: exige um provedor real para ser testado |
| Unidade, sala e equipe | Já existia | Agenda, aba Configuração, e equipe de atendimento do paciente |
| Plano separado de permissão, limites e uso | Entregue | ADR 030. O uso é contado na hora, sem histórico mensal |
| Baixar o plano não apaga nem impede exportar | Entregue | Testado pela API |
| Política de linha em todas as tabelas com dono | Entregue | Ver achados SAAS-01 a SAAS-03 |
| Exportar, apagar, repetir e restaurar | Entregue | [Operar várias organizações](../../operations/organizations.md) |
| Operação: conferência, saúde, segredos e registros | Já existia | Mantido. As métricas só têm método, rota e código, sem organização nem paciente |
| Demonstração com duas clínicas | Entregue | `frontend/e2e/organizations.spec.ts` e contas fictícias |
| Demonstração no navegador preservada | Entregue | Mesmos testes, agora com a tela da organização |

## v1.5.0: pedido e entrega

| Pedido | Situação | Onde está |
| --- | --- | --- |
| Formulários por profissão, sem um aplicativo para cada uma | Entregue | ADR 032. Modelos versionados, condição por campo e campo reservado por profissão |
| Rascunho, assinatura, adendo e correção | Entregue | O texto assinado não muda. Não é assinatura com certificado |
| Notas de psicologia separadas | Entregue | Registro restrito, lido só por quem o guarda. Nenhum escore ou diagnóstico automático |
| Revisão dos modelos por especialistas | Pendente | A tela diz que não foram revisados |
| Agenda com repetição, exceções, fuso e horário de verão | Entregue | ADR 034. Disputa real testada no PostgreSQL |
| Férias, feriados e bloqueios | Entregue | A recusa diz o motivo |
| Convite externo para escolher horário | Já existia | Endereço com código e limite de tentativas |
| Página pública para pedir horário | Já existia | Desligada por padrão, com limite por endereço de origem |
| Atendimento ligado a registro, documento e retorno | Entregue | Encerrar o atendimento, com retorno sugerido e ADR 037 |
| Linha do tempo única, com fonte | Entregue | ADR 035. Lida das tabelas de origem, sem cópia |
| Leitura de imagem local e isolada | Entregue | ADR 036 |
| Tabelas, colunas e três idiomas | Entregue | Tabela com células mescladas e letra de mão ficam fora |
| Acertos medidos | Entregue | [Leitura de documentos](../../validation/document-reading.md) |
| Avisos de pessoa errada, contradição e repetição | Entregue | Na revisão do documento |
| IA para ler documentos | Não ampliada | Texto de imagem nunca vai a provedor externo |
| Consultório de psicologia sem medicamentos | Entregue | `frontend/e2e/practice-journey.spec.ts` |
| Clínica com várias profissões dividindo sala | Entregue | Mesmo arquivo |

## v1.6.0: pedido e entrega

| Pedido | Situação | Onde está |
| --- | --- | --- |
| Portal separado da área da equipe | Entregue | ADR 038. `/portal/<organização>`, com conta, sessão e endereço próprios |
| Convite, senha, aparelhos conectados | Entregue | Uso único, sete dias e data de nascimento. Sem segundo fator |
| Responsável e pessoa autorizada | Entregue | ADR 039. Base escrita, recorte e prazo de até um ano. Parentesco sozinho não abre nada |
| Agenda, pedido de horário e retorno | Entregue | Recepção responde em **Agenda → Pedidos** |
| Documentos liberados | Entregue | ADR 040. Documento, registro assinado ou orientação, um de cada vez |
| Envio de arquivo com conferência | Entregue | Nada entra no prontuário antes de alguém abrir e guardar |
| Termos com versão, ciência e autorização | Entregue | Não é assinatura com validade legal |
| Integração com assinatura externa | Não existe | Exige fornecedor validado |
| Correção, exclusão e cópia dos dados | Entregue | Cada pedido tem responsável e resposta. Nada é apagado sozinho |
| Mensagens com escolha, silêncio, nova tentativa e confirmação assinada | Entregue em canal simulado | ADR 041 e [mensagens](../../operations/messages.md) |
| E-mail, SMS ou WhatsApp reais | Não ligado | Exige contrato, credencial e prova de posse do endereço |
| Calendário | Entregue como arquivo | O paciente salva o horário no telefone. Não há sincronização |
| Fluxo completo, com tentativa de acesso trocado | Entregue | `frontend/e2e/patient-portal.spec.ts` e `test_portal_content.py` |
| Portal na demonstração do navegador | Entregue | Mesma aba e mesmo banco |

## v1.7.0: pedido e entrega

| Pedido | Situação | Onde está |
| --- | --- | --- |
| Separar dinheiro da clínica e dinheiro do sistema | Entregue | ADR 042. Tabelas, permissões e telas próprias |
| Preços, contas a receber e a pagar, recibo interno | Entregue | [Financeiro](../../user-guide/finance.md) |
| Pagamento em partes, estorno, crédito, pacotes e repasses | Entregue | ADR 043. Correção só por lançamento novo |
| Conciliação e fechamento | Entregue | Extrato em CSV, confirmado por uma pessoa |
| Moeda e valor inteiro, saldo nunca negativo, sem baixa dupla | Entregue | Serviço e restrição do banco, com pagamentos simultâneos nos testes do PostgreSQL |
| Indicadores e exportação auditável | Entregue | Totais saem do livro. O arquivo do contador não diz o serviço |
| Plano, assinatura, teste, fatura, troca e cancelamento | Entregue com fornecedor simulado | ADR 044 e [assinatura](../../operations/subscriptions.md) |
| Aviso assinado, repetido, atrasado e fora de ordem | Entregue | `test_subscriptions.py` |
| Integração real com Stripe, Asaas ou Mercado Pago | Não ligada | Não havia credencial de teste autorizada. Stripe e Asaas têm conferência de aviso por documentação |
| Nota fiscal, guia de convênio e imposto | Não existe | ADR 045. Exige fonte oficial e credencial por país |
| Estoque por lote e validade | Entregue | [Estoque](../../user-guide/stock.md), separado dos medicamentos |
| Duas organizações, plano limitado e amplo, do teste ao cancelamento sem perda | Entregue | `frontend/e2e/finance.spec.ts` |
| Demonstração do navegador | Entregue | `frontend/demo/e2e/demo.spec.ts` |

## v1.8.0: pedido e entrega

| Pedido | Situação | Onde está |
| --- | --- | --- |
| Espanhol na interface, no site e nos guias essenciais | Entregue | `es-ES` com as mesmas 3.951 chaves dos outros idiomas, [guias](../../es/README.md) e site |
| Plural, datas, moeda, fuso e volta ao português | Entregue | `check_i18n_catalogs.mjs` e `i18n.test.tsx` |
| País separado de idioma, sem exigir CPF | Entregue | ADR 046. Perfis de Brasil, Espanha e Estados Unidos, e um genérico |
| Regra brasileira não vale como estrangeira | Entregue | Fora do Brasil, nenhum resultado sai favorável |
| Relatórios e textos das regras em outros idiomas | Não entregue | Só em português, com aviso na tela. Traduzir regra de segurança exige revisão clínica |
| Legendas jurídicas e revisão por país | Pendente | Depende de profissional e advogado de cada país |
| FHIR R4, com validador oficial | Entregue | [Conectar outro sistema](../../interoperability/connecting.md). 12 respostas sem erro |
| CDS Hooks com cliente simulado | Entregue | `scripts/simulate_ehr.py`, o mesmo que os testes rodam |
| SMART App Launch em teste | Entregue | ADR 048. Só no modo local |
| Escopos, páginas, repetição segura e revisão humana | Entregue | ADR 047 |
| OMOP 5.5, DQD, Achilles e ATLAS | Não feito | O adaptador continua 5.4 parcial. A 5.5 não muda as sete tabelas usadas |
| RNDS, TISS, HL7 v2 e DICOM | Não existe | Exigem parceria. Está escrito o que falta para cada um |
| SaaS, dedicada e própria | Entregue | [Implantação](../../operations/deployment.md) |
| Edge e híbrido | Só analisado | Tabela de ameaças, sem código |
| Storage S3 | Não feito | Documentos ficam no banco. Uma cópia só, uma permissão só |
| HTTPS, cópia cifrada, restauração medida e alertas | Entregue | `scripts/staging.sh drill` e `deploy/monitoring` |
| Mudar uma organização de instalação | Entregue | ADR 049 |
| Imagem menor sem a pesquisa | Entregue | De 716 para 445 MB |
| Consultório de psicologia na Espanha | Entregue | `test_spanish_practice.py`, com a mudança de hora de outubro |
| Clínica brasileira com catálogo oficial e revisão | Já existia | Importação da DCB, da v1.3.1 |
| Sistema externo simulado | Entregue | `frontend/e2e/connections.spec.ts` |

## v1.9.0: pedido e entrega

| Pedido | Situação | Onde está |
| --- | --- | --- |
| Página instalável, de 320 a 1440 px | Entregue | `installable.spec.ts` e `omnichannel.spec.ts`, com sete larguras |
| Decisão sobre Expo, Tauri e offline | Entregue | ADR 051, com valor e custo de cada um |
| Sem dado de saúde no navegador nem sessão em `localStorage` | Entregue | `installable.spec.ts` lista tudo o que fica guardado |
| Nenhuma decisão com dado velho | Entregue | Sem rede, nenhuma ação sai, nem depois. ADR 052 |
| Perda de rede, nova tentativa, atualização e limpeza | Entregue | Os mesmos testes, mais `network.test.tsx` |
| API, pacotes com contrato, capacidades e avisos assinados | Entregue | [Estender o Prescripta](../../interoperability/extending.md) |
| Biblioteca cliente (SDK) | Não feito | O OpenAPI gera em qualquer linguagem. Uma nossa seria mais um contrato para manter |
| Pacotes por especialidade | Entregue o formato e um exemplo | Conteúdo clínico pronto depende de revisão por profissional |
| Busca por comandos, com permissões | Entregue | Ctrl+K |
| Início por função e preferências | Entregue | Quadro **Ainda hoje**. Filtro e busca nunca são lembrados |
| Notificações | Só dentro do sistema | Aviso no aparelho passaria por terceiros |
| Atalhos de uma tecla | Não feito | Atrapalham leitor de tela e comando de voz (WCAG 2.1.4) |
| Recepção e paciente no telefone, clínica no computador | Entregue | `omnichannel.spec.ts` e `patient-portal.spec.ts` |
| Aparelho físico | Não testado | Só telas e toque simulados |

## v2.0.0: pedido e entrega

| Pedido | Situação | Onde está |
| --- | --- | --- |
| Reler o sistema inteiro, com limite | Entregue | 14 achados corrigidos, de CON-01 a CON-14, nos [achados](FINDINGS.md) |
| Tirar repetição de dado, configuração, código e documento | Entregue | Uma migração no lugar de 31, um formato de dose e de coorte, cerca de 60 documentos e 130 MB a menos |
| Ensaio de atualização desde a v1.3.1 | Trocado por decisão de quem mantém | Ninguém usa as versões antigas. O banco delas é recusado, sem alteração, e a nota diz como recomeçar. `test_migrations.py` |
| Corrigir P0 e P1 antes de publicar | Entregue | Nenhum aberto |
| Medir depois da evolução | Entregue | [Servidor](../../performance/http-benchmark.md) e [consultas com histórico grande](../../performance/server-queries.md) |
| Matriz por implantação, perfil e país, com prova | Entregue | [Matriz de capacidades](../../product/capability-matrix.md) |
| Site, demonstração, capturas, vídeo e guias | Entregue | Refeitos na versão 2.0.0 |
| Operação com clientes, validação clínica e homologação | Não existe | Exige contrato, credencial e avaliação independente. [Caminho](../../ROADMAP.md) |

## O que esta evidência não prova

Não houve revisão clínica, teste de invasão independente nem avaliação jurídica. Os planos são exemplos e não têm preço.
O resultado é uma plataforma demonstrativa com dados fictícios.
