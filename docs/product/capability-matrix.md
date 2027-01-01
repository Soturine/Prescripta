# Matriz de capacidades

Esta é a única tabela mantida sobre o que existe no Prescripta. Outras páginas apontam para cá.

**Como ler o estado**

- **Disponível:** funciona de ponta a ponta, com teste automatizado.
- **Experimental:** funciona, mas o método ou a cobertura ainda limita o uso do resultado.
- **Parcial:** cobre só um recorte, descrito na coluna de limite.
- **Desligada:** existe e só liga por configuração.
- **Fora do escopo:** decisão de não fazer.
- **Planejada** ou **Externa:** não existe aqui. "Externa" depende de terceiros.

Nenhuma linha tem validação clínica, epidemiológica ou regulatória. Os testes mostram que o software
faz o que foi especificado, não que a especificação é adequada para cuidar de pessoas.

## Segurança de medicamentos

| Capacidade | Estado | Limite | Evidência |
| --- | --- | --- | --- |
| Checagem com cobertura e abstenção | Disponível | Regras e catálogo demonstrativos | `test_risk_engine.py`, `test_clinical_decision_orchestrator.py` |
| Presente, ausente, desconhecido e em conflito | Disponível | Dado que ninguém informou continua desconhecido | `test_clinical_unknown_states.py`, ADR 024 |
| Reconhecimento de marca, sal, combinação e classe | Disponível | Lista de nomes curada à mão | `test_clinical_terms.py` |
| Dose com unidade, concentração, taxa e intervalo | Disponível | Tetos não aprovados clinicamente | `test_dose_dimensions.py`, com testes de propriedade |
| Psicotrópicos e fatores reprodutivos | Disponível | Regras pendentes de revisão por especialista | `test_clinical_decision_orchestrator.py` |
| Alternativas como candidatas à revisão | Disponível | Sem dose; nunca "liberado" | ADR 011 |
| Exceção clínica com segundo revisor | Disponível | Não vale para bloqueio crítico; os dois precisam ser médicos | `test_decision_override.py`, E2E `clinical-dose.spec.ts` |
| Farmácia clínica e reconciliação por item | Disponível | Sem integração de dispensação | `test_professional_workflows.py` |
| Protocolos rápidos | Disponível | Educacionais | `test_emergency_protocols.py` |
| Importação da lista DCB pelo operador | Disponível | Lista não distribuída; importada a da IN 473/2026. Só identidade, sem regra | `test_dcb_registry.py`, `test_dcb_spreadsheet.py`, [como importar](../data/anvisa-dcb-import-strategy.md) |

## Prontuário sintético

| Capacidade | Estado | Limite | Evidência |
| --- | --- | --- | --- |
| Laudo em PDF ou texto, revisão por item | Disponível | Regras em português, inglês e espanhol | `test_clinical_document_ingestion.py`, E2E `documents.spec.ts` |
| Leitura local de página digitalizada, colunas e tabelas | Disponível | Texto impresso; sem letra de mão. Medida só em páginas sintéticas | `test_scanned_documents.py`, `reading_report.py`, E2E `documents.spec.ts` |
| Registro de atendimento por profissão, com assinatura lógica, adendo e correção | Disponível | Modelos prontos sem revisão de especialista; sem certificado digital | `test_record_form.py`, `test_clinical_records.py`, E2E `records.spec.ts`, ADR 032 |
| Registro restrito da psicologia | Disponível | Quem controla o dono do banco ainda lê | `test_clinical_records.py` |
| Perfil funcional | Disponível | Preenchimento manual | `test_clinical_modules.py` |
| Linha do tempo com todas as fontes | Disponível | Cada perfil vê os tipos que já lê | `test_care_timeline.py` |
| Importação FHIR R4 JSON, CSV e JSON | Parcial | Recorte de recursos | `test_fhir_interoperability.py`, `test_import_assertions.py` |

## Agenda e atendimento

| Capacidade | Estado | Limite | Evidência |
| --- | --- | --- | --- |
| Marcação, remarcação, chegada, falta, espera e bloqueio | Disponível | O calendário externo só lê a própria agenda | `test_clinic_operations.py` nos dois bancos, `test_calendar_feed.py` |
| Séries de horários | Disponível | Repetição semanal, até 60 datas em dois anos | `test_clinic_series.py` nos dois bancos, E2E `schedule.spec.ts` |
| Atendimento com acesso temporário ao prontuário | Disponível | Até 12 horas | E2E `schedule.spec.ts` |
| Convite avulso para pedir horário, sem conta | Desligada | Limite por endereço de origem | [agenda](clinic-operations.md) |
| Convênio e telemedicina | Fora do escopo | Sem previsão | ADR 013 |

## Financeiro, assinatura e estoque

| Capacidade | Estado | Limite | Evidência |
| --- | --- | --- | --- |
| Cobrança, recebimento em partes, estorno, abatimento e crédito | Disponível | Registra o que aconteceu fora; não move dinheiro | `test_finance.py` nos dois bancos, E2E `finance.spec.ts`, ADR 043 |
| Pacotes de sessões e repasse a quem atendeu | Disponível | Percentual sobre o que foi pago | `test_finance.py` |
| Conciliação com extrato em CSV | Disponível | Uma pessoa confirma cada linha; sem leitura direta do banco | `test_bank_statement.py`, `test_finance.py` |
| Fechamento de período e arquivo para o contador | Disponível | Não é contabilidade fiscal | `test_finance.py`, E2E `finance.spec.ts` |
| Nota fiscal, guia de convênio e imposto | Fora do escopo | Exige fonte oficial e credencial por país | ADR 045 |
| Assinatura paga pela organização: teste, troca, atraso, cancelamento | Parcial | Pagamento simulado; nenhum dinheiro | `test_subscriptions.py`, E2E `finance.spec.ts`, ADR 044 |
| Assinatura pela Stripe, em modo de teste | Parcial | Nunca rodou com uma conta da Stripe; chave de produção é recusada | `test_stripe_billing.py`, com o `stripe-mock` oficial na CI, ADR 056 |
| Estoque de insumos por lote e validade | Disponível | Sem compras, custo ou código de barras | `test_stock.py` nos dois bancos, E2E `finance.spec.ts` |

## Portal do paciente

| Capacidade | Estado | Limite | Evidência |
| --- | --- | --- | --- |
| Conta do paciente separada da equipe, com aparelhos e troca de senha | Disponível | Sem segundo fator; posse do e-mail confirmada só pelo convite enviado por e-mail | `test_portal.py`, E2E `patient-portal.spec.ts`, ADR 038 |
| Responsável e pessoa autorizada, com base, recorte e prazo | Disponível | O sistema não confere documento nem calcula maioridade | `test_portal.py`, ADR 039 |
| Pedido, confirmação e cancelamento de horário | Disponível | A recepção aprova | `test_portal.py`, E2E `patient-portal.spec.ts` |
| Documento, registro e orientação liberados um a um | Disponível | Retirar não apaga cópia baixada | `test_portal_content.py`, ADR 040 |
| Arquivo ou foto enviados pelo paciente, com conferência | Disponível | Sem antivírus | `test_portal_content.py`, E2E `patient-portal.spec.ts` |
| Pedidos sobre dados, termos versionados e cópia dos dados | Disponível | Não é assinatura legal; texto depende de revisão jurídica | `test_portal_content.py` |
| Avisos por e-mail, SMS e WhatsApp | Parcial | O e-mail sai quando há servidor configurado; SMS e WhatsApp são simulados | `test_messages.py`, `test_mail.py`, ADR 041 |

## Evidência e IA

| Capacidade | Estado | Limite | Evidência |
| --- | --- | --- | --- |
| Fontes versionadas, trechos e vínculos | Disponível | Conteúdo demonstrativo | `test_professional_workflows.py` |
| Busca educacional | Disponível | Busca por palavras, sem vetores | `test_knowledge_index.py` |
| Metadados PubMed, Crossref e OpenAlex | Disponível | Chamada externa opcional | `test_evidence_agent.py` |
| Explicação e narrativa por IA | Desligada | Contexto de paciente só com provedor local; provedores reais não testados | `test_ai_provider_contract.py`, ADR 017 |
| Agentes de evidência | Experimental | Só propõem; orçamento e ferramentas fixos | `test_evidence_agent.py` |

## Pesquisa e RWE

| Capacidade | Estado | Limite | Evidência |
| --- | --- | --- | --- |
| Estudo, coorte, atrito, qualidade e pacote | Disponível | Somente dados sintéticos | E2E `research-rwe.spec.ts` |
| PSM e IPTW | Experimental | Sem conclusão causal | `test_causal_reference.py` |
| OMOP CDM 5.4 | Parcial | DQD, Achilles e ATLAS não executados | [OMOP](../architecture/terminology-and-omop.md) |
| Pergunta em linguagem natural para SQL | Desligada | Visões agregadas; execução humana | [desenho de segurança](../ai/natural-language-analytics-security-design.md) |

## Plataforma

| Capacidade | Estado | Limite | Evidência |
| --- | --- | --- | --- |
| Capacidades, vínculo e isolamento por organização | Disponível | Na aplicação | `test_authorization_matrix.py`, `test_api_surface.py` |
| Segunda barreira entre organizações no banco | Disponível | Só no PostgreSQL | `test_row_level_security.py`, `test_tenant_tables.py`, ADR 029 |
| Várias organizações, convites e troca de vínculo | Disponível | O convite vai por e-mail só com servidor configurado | `test_organizations.py`, `test_mail.py`, E2E `organizations.spec.ts`, ADR 028 |
| Primeiros passos de uma clínica nova | Disponível | O estado é lido dos dados; ninguém marca etapa à mão | `test_first_steps.py` |
| Módulos e limites por organização | Disponível | Planos de exemplo, sem preço | `test_organizations.py`, ADR 030 |
| Console da plataforma, exportação e exclusão | Disponível | Sem acesso de suporte; exclusão só por linha de comando | `test_organizations.py`, ADR 031 |
| Segundo fator, senha esquecida e encerramento de sessões | Disponível | Sem passkeys; a senha esquecida depende de e-mail | `test_account_security.py`, `test_mail.py` |
| Entrada com conta externa (OpenID Connect) | Parcial | Testada com um provedor de mentira; nunca com um de verdade | `test_identity_provider.py`, ADR 054 |
| Auditoria, relatórios PDF, JSON e CSV | Disponível | Sem assinatura externa nem WORM | `test_report_emission.py` |
| Português, inglês e espanhol, tema claro e escuro | Disponível | Texto das regras, relatórios e documentação completa só em português | `i18n.test.tsx`, `check_i18n_catalogs.mjs` |
| País da organização, documentos e moeda | Disponível | Perfis de BR, ES e EUA, sem revisão profissional; catálogo só do Brasil | `test_countries.py`, `test_spanish_practice.py`, ADR 046 |
| Conexões de outros sistemas, por prazo e com aprovação | Disponível | Só vê o que a pessoa vê | `test_connections.py`, E2E `connections.spec.ts`, ADR 047 |
| Avisos assinados para outros sistemas | Disponível | Só a referência; endereços liberados por quem opera; sem teste com terceiros | `test_webhooks.py`, E2E `connections.spec.ts`, ADR 050 |
| Pacotes de modelos de registro | Disponível | Entram como rascunho; sem assinatura do autor | `test_template_packs.py`, ADR 053 |
| Aplicativo instalável | Disponível | Não funciona sem rede; sem loja; não testado em aparelho físico | E2E `installable.spec.ts`, ADR 051 |
| Consulta ou registro sem conexão | Não existe | De propósito: dado de saúde não fica no aparelho | ADR 051 |
| Saída em FHIR R4 | Parcial | Quatro recursos, só leitura e envio para revisão; sem perfis nacionais | [Conectar](../interoperability/connecting.md) |
| CDS Hooks 2.0, `order-sign` | Parcial | Só com cliente simulado; catálogo do Brasil | `test_connections.py` |
| Busca em outro prontuário por SMART | Experimental | Só no modo local | `test_smart_launch.py`, ADR 048 |
| Transferência entre instalações | Disponível | Exige instalação vazia da mesma versão | `test_organization_transfer.py`, ADR 049 |
| Ensaio com HTTPS, cópia cifrada e monitoramento | Disponível | Em um computador, com poucos dados | `scripts/staging.sh drill`, [implantação](../operations/deployment.md) |
| Demonstração no navegador, com roteiros por perfil e dados no idioma de quem visita | Disponível | Sem IA externa nem comparações estatísticas; não é evidência de segurança | `demo.spec.ts`, `test_seed_language.py`, [como funciona](browser-demo.md) |
| CDS por REST | Parcial | API própria, usada pela interface | `test_cds_contract_hardening.py` |
| Banco da v1.9.0 levado para a v2 | Disponível | Só PostgreSQL, para um banco vazio | `test_transfer_from_1_9.py`, [guia](../operations/upgrade-from-1-9.md) |
| Operação com clientes reais | Planejada | Exige cobrança real, contrato, revisão clínica e jurídica e resposta a incidentes | [Caminho](../ROADMAP.md) |
| Integração hospitalar, RNDS e receita eletrônica | Externa | Exige contrato, credencial e validação | [limitações](known-limitations.md) |

## Por forma de instalar

**Sim** quer dizer que existe e tem teste. **Parcial** e **desligada** seguem a legenda do começo da página.

| | Demonstração no navegador | Nesta máquina, com Docker | Compartilhada ou dedicada | Prova |
| --- | --- | --- | --- | --- |
| Checagem, prontuário, agenda, portal, financeiro e estoque | Sim | Sim | Sim | E2E em `frontend/e2e/`, `demo.spec.ts` |
| Isolamento entre organizações no banco | Não se aplica: SQLite | Sim | Sim, e a API recusa SQLite | `test_row_level_security.py`, `test_runtime_environment_policy.py` |
| Segredo de exemplo, contas prontas e pagamento simulado | Sim, tudo fictício | Sim | Recusados ao ligar | `test_runtime_environment_policy.py` |
| Comparações estatísticas da pesquisa | Não | Sim | Sim | `test_causal_reference.py` |
| IA externa | Desligada | Desligada até quem administra ligar | Igual, e exige chave de criptografia própria | `test_ai_provider_contract.py` |
| Conexões por código, FHIR e CDS Hooks | Só as telas | Sim | Sim | `test_connections.py` |
| Busca em outro prontuário por SMART | Não | Experimental | Recusada ao ligar | `test_smart_launch.py` |
| Avisos para outros sistemas | Não | Desligada | Desligada; exige lista de endereços e saída para a internet | `test_webhooks.py` |
| HTTPS, cópia cifrada e restauração | Não se aplica | Só no ensaio | Ensaiado em um computador; nunca operado com clientes | `scripts/staging.sh drill` |
| E-mail | Simulado | Simulado, ou real com servidor configurado | Só com servidor configurado | `test_mail.py` |
| Conta externa (OpenID Connect) | Não | Com provedor configurado | Com provedor e HTTPS | `test_identity_provider.py` |
| SMS, WhatsApp e cobrança | Simulado | Simulado; Stripe só com chave de teste | Depende de fornecedor e contrato | `test_messages.py`, `test_subscriptions.py` |

## Por perfil

Cada perfil só alcança o que está aqui, e é a API que decide. A lista completa, operação por operação, fica em
[authorization-matrix.csv](../security/authorization-matrix.csv) e é conferida por `test_authorization_matrix.py`.

| Perfil | Checar prescrição | Prontuário do paciente | Agenda | Dinheiro | Estoque | Pesquisa | Auditoria |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Administração | Não | Não | Configura | Sim | Sim | Sim | Sim |
| Medicina | Sim; pede e revisa exceções | Sim | Atende | Não | Não | Não | Não |
| Enfermagem | Sim | Sim | Atende | Não | Dá saída | Não | Não |
| Farmácia | Sim; propõe intervenções | Lê e registra a própria atuação | Não | Não | Sim | Não | Não |
| Psicologia | Não | Sim, mais o registro restrito | Atende | Não | Não | Não | Não |
| Fisioterapia, fonoaudiologia, nutrição, odontologia e outras | Não | Sim | Atende | Não | Não | Não | Não |
| Recepção | Não | Não; só nome e contato | Marca e confirma | Recebe | Não | Não | Não |
| Pesquisa | Não | Não; linha do tempo fictícia | Não | Não | Não | Sim | Não |
| Segurança clínica | Não | Não | Não | Não | Não | Lê | Sim |
| Auditoria | Não | Não | Não | Não | Não | Lê | Sim |
| Paciente, pelo portal | Não | Só o que a equipe liberou | Pede horário | Não | Não | Não | Não |
| Quem opera a plataforma | Não | Não | Não | Planos e assinaturas | Não | Não | Não |

As permissões dizem o que o programa deixa fazer. Não dizem o que a lei de cada profissão ou país permite.

## Por país

| | Brasil | Espanha | Estados Unidos | Outro | Prova |
| --- | --- | --- | --- | --- | --- |
| Idioma, fuso e moeda de partida | Português, real | Espanhol, euro | Inglês, dólar | Inglês, dólar e UTC | `test_countries.py` |
| Documento com dígito conferido | CPF e CNS | DNI e NIE | Não tem | Não tem | `test_countries.py` |
| Catálogo e limites de dose | Demonstrativo, com fonte brasileira | Avisa que o catálogo é do Brasil | Avisa que o catálogo é do Brasil | Avisa que o catálogo é do Brasil e nunca conclui que está tudo bem | `test_countries.py` |
| CDS Hooks | Sim | Responde e diz que o catálogo é do Brasil | Igual à Espanha | Igual à Espanha | `test_connections.py` |
| Regras de profissão e receita | Demonstrativas | Não tem | Não tem | Não tem | `test_countries.py` |
| Nota fiscal, guia de convênio e imposto | Externa | Externa | Externa | Externa | ADR 045 |
| Revisão por advogado ou profissional do país | Pendente | Pendente | Pendente | Pendente | [limitações](known-limitations.md) |
