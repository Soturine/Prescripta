# Registro de achados

Cada linha foi reproduzida no código antes da correção. "Corrigido" quer dizer que existe um teste que
falha na versão anterior e passa na atual. Os testes citados ficam em `backend/tests` ou `frontend/e2e`.

## Achados do mandato (RE-A)

| ID | Sev. | Situação | O que foi encontrado e feito | Evidência |
| --- | --- | --- | --- | --- |
| RE-A01 | alta | Corrigido | As duas exceções de zlib estavam vencidas desde 2026-11-22. Foram removidas, não renovadas; as bases atuais não têm mais os achados. Surgiu outro, na glibc (EVO-20). | `aa36f53`, [riscos aceitos](../../security/accepted-risks.md) |
| RE-A02 | alta | Corrigido | Revisar um documento sem escolher nada aceitava tudo, e o contexto lia a proposta inteira. | `test_document_review_integrity.py` |
| RE-A02b | alta | Corrigido | Texto pendente ou rejeitado chegava à IA e aos relatórios por resumo e linha do tempo. | idem |
| RE-A02c | média | Corrigido | Extrair de novo rebaixava o documento e apagava fatos já aceitos. | idem |
| RE-A03 | alta | Corrigido | Contexto de paciente ia a provedor externo em extração, explicação, relatório e protocolo. O gateway agora exige classificação e nega antes da rede. | `test_ai_data_egress_policy.py` captura o que seria enviado |
| RE-A03b | média | Corrigido | Três provedores sem uso contornavam o gateway. Removidos. | idem |
| RE-A04 | média | Corrigido | Itens extraídos têm tipo, tempo, negação, página e trecho; hash canônico; PDF e texto. OCR continua fora. | `test_clinical_text_extraction.py`, `test_clinical_document_ingestion.py` |
| RE-A05 | média | Parcial | Nomes de marca, sal, combinação e classe são reconhecidos nos dois lados. A lista oficial da Anvisa em lote não foi importada. | `test_clinical_terms.py` |
| RE-A06 | baixa | Corrigido | Situação, limitações, roadmap e índice de auditorias descreviam versões antigas. | documentação viva em `docs/product` |
| RE-A07 | alta | Corrigido | Segundo fator completo, encerramento de outras sessões, bloqueio de login atômico e resposta 401 antiga ignorada. | `test_account_security.py` |
| RE-A08 | média | Parcial | Definições sem uso removidas. O motor de risco ainda calcula campos que o orquestrador recompõe (NEW-25, ADR 012), e há arquivos grandes (PRE-07). | [dogfood](DOGFOOD.md) |
| RE-A09 | média | Corrigido | `/ready` responde 503 sem banco ou migração. O container usa esse endpoint. | `test_account_security.py`, smoke de containers |
| RE-A10 | produto | Implementado | Agenda e atendimento, com conflito impedido no banco. | `test_clinic_operations.py`, E2E `schedule.spec.ts` |
| RE-A11 | média | Corrigido, com limite | Nove perfis percorridos em português claro e em inglês escuro a 320 px. Leitor de tela real não foi usado. | [experiência e acessibilidade](UX_ACCESSIBILITY.md) |
| RE-A12 | média | Executado | Ferramentas nas versões atuais, contra este código. | [dogfood](DOGFOOD.md) |
| RE-A13 | registro | Mantido | Os limites declarados continuam valendo. | [limitações](../../product/known-limitations.md) |

## Achados novos

| ID | Sev. | Situação | O que foi encontrado e feito | Evidência |
| --- | --- | --- | --- | --- |
| EVO-01 | alta | Corrigido | "Alergia: dipirona" era lido também como medicamento em uso, e a negação era ignorada. | `test_clinical_text_extraction.py` |
| EVO-02 | baixa | Corrigido | A suíte PostgreSQL recriava o schema a cada teste: a parte mais lenta caiu de 366 s para 153 s. | `conftest.py` |
| EVO-03 | crítica | Corrigido | Alergia registrada por marca, sal, sinônimo ou em inglês não encontrava o medicamento, e o bloqueio não acontecia. | `test_clinical_terms.py` |
| EVO-04 | crítica | Corrigido | O mesmo do lado do medicamento prescrito, para combinações e sais. Nome desconhecido agora impede resultado favorável. | idem |
| EVO-05 | alta | Corrigido | Reação alérgica com ano virava histórico, e lista depois de linha em branco virava medicação passada. | idem, E2E `documents.spec.ts` |
| EVO-06 | média | Corrigido | Texto só com pontuação causava erro interno. Achado por teste de propriedade na candidata. | `test_clinical_text_extraction.py` |
| EVO-07 | alta | Corrigido | Leitura entre instituições em protocolos, importações, relatórios, auditoria e painel. | `test_api_surface.py` testa toda operação da API |
| EVO-08 | alta | Corrigido | Tentativas de login em paralelo passavam do limite de bloqueio. | `test_account_security.py` |
| EVO-09 | média | Corrigido | Abrir um relatório emitia o relatório e podia chamar o modelo. | `test_report_emission.py` |
| EVO-10 | média | Corrigido | Texto em CSV podia virar fórmula na planilha. | idem |
| EVO-11 | média | Corrigido | Relatórios em PDF perdiam os acentos. | `test_clinical_document_ingestion.py` |
| EVO-12 | alta | Corrigido | Dois pedidos simultâneos ocupavam a mesma vaga no SQLite, e a repetição de um pedido da lista de espera era recusada. | `test_clinic_operations.py` |
| EVO-13 | média | Corrigido | Terminologias importadas ficavam em um estado que nenhum consumidor aceitava. | `test_terminology_omop_v091.py` |
| EVO-14 | média | Corrigido | A lista de relatórios fazia 1.506 consultas para 500 itens. | [medição](../../performance/v1.2.0-http-benchmark.md) |
| EVO-15 | média | Corrigido | A tela de login trazia credenciais de demonstração no código entregue ao navegador. | `/auth/demo-accounts` só no servidor local com dados demo |
| EVO-16 | baixa | Corrigido | Três envios de evidência na CI não falhavam se o arquivo faltasse. | `49e2184` |
| EVO-17 | média | Corrigido | O contrato OpenAPI versionado ficou para trás depois da revisão de textos. | comparação do passo "Canonical OpenAPI snapshot" |
| EVO-18 | média | Corrigido | A 320 px (zoom de 400%), o cabeçalho, o painel, os usuários e a pesquisa rolavam na horizontal. | `profile-accessibility.spec.ts` |
| EVO-19 | média | Corrigido | O perfil de segurança do paciente via uma área da pesquisa que a API negava com 403. | idem |
| EVO-20 | alta | Mitigado, risco aceito até 2027-01-31 | CVE-2026-146838 na glibc, sem pacote corrigido no Debian 13. Os conversores vulneráveis saem da imagem. O pacote continua vulnerável; o mantenedor aceitou o risco com prazo em 2026-12-30. | [riscos aceitos](../../security/accepted-risks.md) |
| EVO-21 | alta | Corrigido | A explicação de uma decisão lia o registro sem conferir o hash, e um registro alterado no banco derrubava o relatório com erro 500. Agora as duas leituras recusam com 409. Nenhum teste notava a falta da conferência. | controle NC-03, `test_snapshot_and_uow_v086.py` |
| EVO-22 | baixa | Corrigido | Texto de tela vazio passava na checagem de idiomas. | controle NC-11 |
| EVO-23 | baixa | Corrigido | Em um clone novo no Windows, as legendas do vídeo trocavam o fim de linha e a checagem de imagens falhava. | `.gitattributes` |
| EVO-24 | média | Corrigido | A CI rodava no PostgreSQL só sete arquivos de teste, sem a agenda nem as revisões simultâneas, e a documentação dizia que rodava tudo. Agora roda a suíte inteira. | `.github/workflows/ci.yml`, 607 testes |
| EVO-25 | média | Corrigido | O valor do limite por peso e a dose exatamente igual ao limite não eram testados. A regra estava certa, mas um erro na conta passaria. | `test_dose_calculator.py`, mutação |
| EVO-26 | baixa | Corrigido | Rótulos sem acento no relatório impresso, nos protocolos rápidos e no vocabulário. | `8bd9d14` |
| EVO-27 | baixa | Corrigido | Os códigos de recuperação do segundo fator eram guardados com hash rápido e sem sal. São aleatórios, com 80 bits, então o risco era pequeno. Agora usam scrypt com sal por usuário. Achado do CodeQL no PR. | `5a6ef25`, `test_account_security.py` |

## Residuais da auditoria de novembro

| ID | Situação em 1.2.0 |
| --- | --- |
| NEW-16, NEW-21, NEW-22 | Fechados: resposta 401 antiga, ciclo do segundo fator e versão no pacote |
| NEW-25 | Aberto, com o teste que fixa a composição (ADR 012) |
| NEW-26 | Fechado: de 29 candidatos sem referência, 14 foram removidos; os 15 restantes são contratos de integração, um modelo de tabela e um esquema público |
| PRE-07 | Aberto: 74 funções ainda acima do limite de complexidade da ferramenta |
| Idade no risco agregado | Aberto: depende de especialista (ADR 010) |
