# Clinical safety hazard log

Registro demonstrativo de perigos. Severidade descreve dano potencial, não probabilidade observada.
Nenhum item foi avaliado por comitê clínico externo.

| ID | Perigo | Severidade | Controle/evidência | Estado residual |
| --- | --- | --- | --- | --- |
| H-01 | resultado favorável apesar de achado crítico | catastrófica | precedência canônica, invariantes e teste `test_critical_psychotropic_signal_blocks_aggregate_decision` | reduzido tecnicamente; validação clínica externa pendente |
| H-02 | falsa segurança por regra/fonte ausente | maior | `coverage_status`, abstention, dados faltantes e teste de false green | catálogo continua incompleto/demo |
| H-03 | erro de unidade, concentração, frequência ou taxa em dose | catastrófica | quantidades dimensionais exatas, concentração × volume, intervalo, PRN/taxa separados, rounding rastreado e abstention adversarial | rulesets não são clinicamente aprovados |
| H-04 | fórmula corporal usa sexo imputado | maior | input explícito e abstention quando ausente | sexo biológico/contexto clínico requer governança cuidadosa |
| H-05 | cliente altera regra, limite ou decisão | catastrófica | CDS resolve catálogo no servidor; explicação usa `audit_id` e snapshot | superfícies futuras precisam manter o contrato |
| H-06 | relatório histórico muda com cadastro | maior | snapshot imutável, relatório e explicação só leem o snapshot e conferem o hash a cada leitura; `test_snapshot_and_uow_v086.py` | falta assinatura/WORM externa |
| H-07 | decisão parcial é persistida sem auditoria | maior | unit of work, flush/commit único e teste de rollback | integração distribuída exigiria outbox/coordenação |
| H-08 | usuário acessa paciente sem relação, inclusive no mesmo tenant | maior | capability + relação/purpose, scoping no banco, break-glass governado e testes same/cross-tenant | modelo institucional demo não representa organizações reais |
| H-09 | override apaga alerta ou reduz severidade | catastrófica | entidade separada, crítico/hard block não admite override, coassinatura independente | efetividade da policy depende de instituição real |
| H-10 | IA inventa conduta ou reduz risco | catastrófica | IA explicativa, payload allowlisted, source locking, validação de resposta e fallback | avaliação formal de prompt injection/groundedness pendente |
| H-11 | regra ou fonte expirada continua favorável | maior | validade no índice e `SOURCE_EXPIRED` impede decisão favorável | metadados históricos ainda são demo/incompletos |
| H-12 | enfermagem é bloqueada ou liberada genericamente | maior | protocolo institucional versionado verifica capacidade, vínculo, profissão, credencial, região, fonte, revisão, vigência, escopo e coassinatura | conteúdo/credencial seed não foi validado por conselho ou instituição real |
| H-13 | contexto psicológico é exposto por grant clínico amplo | maior | segmento e capacidades psicológicas separados; testes de perfil e objeto | taxonomia/consentimento institucional exigem validação externa |
| H-14 | intervenção farmacêutica altera prescrição sem decisão humana | catastrófica | workflow separado, estado/versionamento/eventos e aviso de que nenhuma alteração é automática | integração de dispensação real não implementada nem validada |
| H-15 | IA executa ou publica coorte/protocolo inventado | maior | Task Router proposal-only, schema/DSL/source IDs validados, `needs_review` e ausência de escrita no domínio | avaliação formal de groundedness e prompt injection permanece externa |
| H-16 | resultado de RWE sintético é tratado como evidência clínica | maior | avisos persistentes, `demo_only`, aggregate-first, sem inferência causal e provenance completo | governança humana e barreiras organizacionais não podem ser garantidas pelo código |
| H-17 | erro de coorte fica oculto pela contagem final | maior | attrition por critério, definition/run hashes, marcador do dataset e Data Quality determinística | validação epidemiológica de fenótipos e fontes reais pendente |
| H-18 | tradução altera a interpretação de risco, status, unidade ou código clínico | catastrófica | catálogos estáticos revisáveis, valores canônicos preservados, units/codes não traduzidos, testes de equivalência PT-BR/EN-US e fallback PT-BR | revisão linguística clínica formal e validação com usuários bilíngues pendem |
| H-19 | mapping terminológico incorreto transforma um código em conceito clínico diferente | catastrófica | sugestão não aprova; mapping versionado exige revisor independente, alvo Standard ativo, domínio compatível e falha fechada em ambiguidade | conteúdo e revisão clínica/epidemiológica externos pendem |
| H-20 | export parcial é interpretado como OMOP válido ou RWE real | maior | synthetic-only, claim `omop_v5_4_partial_adapter`, source values, concept 0 e matriz DQD/Achilles/ATLAS explícita | barreiras organizacionais e validação externa não são garantidas pelo código |
| H-21 | alergia registrada não bloqueia porque o produto usa marca, sal, combinação ou classe | catastrófica | resolvedor único para paciente e produto (ADR 018); termo não reconhecido gera abstention; `test_clinical_terms.py` | catálogo de nomes é demonstrativo e incompleto |
| H-22 | item de laudo entra no contexto sem revisão ou depois de rejeitado | catastrófica | seleção vazia por padrão, aceite por item, contexto lê só o aceito; `test_document_review_integrity.py` | revisor pode aceitar item errado |
| H-23 | negação, familiar ou uso passado lido como fato atual | catastrófica | leitura por item com trecho e página; negação precisa governar o termo, inclusive quando a frase quebra de linha; `test_clinical_text_extraction.py`, `test_clinical_corpus.py` | redação incomum pode escapar; o original fica disponível |
| H-24 | página não lida passa despercebida | maior | cobertura por página, aviso na revisão, sem truncamento silencioso; página ilegível é declarada; duas leituras por página, para não perder a coluna de respostas de um formulário | letra de mão e carimbo não são lidos |
| H-25 | formulário de prescrição já vem com paciente ou dose de exemplo e é enviado sem perceber | maior | formulário abre vazio e exige escolha explícita | nenhum conhecido |
| H-26 | agendamento é tratado como atendimento ocorrido | moderada | entidades separadas; agenda não escreve prontuário nem pesquisa (ADR 013) | nenhum conhecido |
| H-27 | reserva perdida ou dobrada atrasa o cuidado | moderada | garantia no banco e testes de concorrência (ADR 014) | não substitui triagem nem canal de urgência |
| H-28 | "não informado" lido como "não" | catastrófica | quatro estados únicos (ADR 024), campo sem resposta nasce desconhecido, lista do que falta na tela e no relatório; `test_clinical_unknown_states.py` | quem responde pode errar ao confirmar uma ausência |
| H-29 | registro descartado ou encerrado na origem entra como atual pela importação | catastrófica | leitura do estado declarado, fora do aceite em lote; `test_import_assertions.py` | origem que não declara o estado |
| H-30 | importação grava no cadastro de paciente de outra instituição | catastrófica | mesma instituição e vínculo exigidos, política de linha no PostgreSQL; `test_authorization_matrix.py`, `test_row_level_security.py` | SQLite só tem a barreira da aplicação |
| H-31 | texto de IA cortado ou com quantidade inventada é lido como conclusão | catastrófica | resposta incompleta descartada, quantidade conferida com as evidências; `test_ai_provider_contract.py` | número por extenso não é reconhecido |
| H-32 | paciente conta sintoma grave no portal e espera resposta | catastrófica | o portal diz em toda tela que ninguém acompanha o tempo todo e para onde ir; nenhum campo pede sintoma | quem não lê o aviso |
| H-33 | paciente lê um registro que já foi corrigido | maior | a leitura avisa que existe complemento posterior e a equipe vê o mesmo aviso; `test_portal_content.py` | depende de alguém liberar de novo |
| H-34 | exame enviado entra no prontuário da pessoa errada | maior | espera conferência humana, com o nome do paciente e de quem enviou; o aceite exige abrir o arquivo na tela | quem confere pode errar |
| H-35 | lembrete não sai e a pessoa falta | moderada | nova tentativa, lista do que não saiu e aviso de canal simulado na tela | sem o comando de envio rodando, nada sai |
| H-36 | falta de pagamento impede a equipe de ler o prontuário | catastrófica | atraso, cancelamento e suspensão nunca bloqueiam leitura nem exportação; `test_subscriptions.py`, E2E `finance.spec.ts` | gravar novos registros para depois de 10 dias de atraso |
| H-37 | material vencido é usado | maior | lote vencido não sai para uso e aparece na lista; `test_stock.py` | depende de a validade ter sido digitada certo |

## Critério de liberação

Nenhuma severidade deste log autoriza uso real. Uso clínico exigiria, no mínimo, hazard analysis
formal, gestão de risco, validação de rulesets e doses por especialistas, teste de usabilidade com
profissionais, piloto controlado, monitoramento pós-implantação e enquadramento regulatório.
