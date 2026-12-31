# Registro de achados

Cada linha foi reproduzida no código antes da correção. "Corrigido" quer dizer que existe um teste que
cobre o caso. Os testes citados ficam em `backend/tests`, salvo indicação. "1.2.1" na coluna de origem
quer dizer que a versão publicada também tem o problema.

## Significado clínico

| ID | Sev. | Origem | O que foi encontrado | Situação e evidência |
| --- | --- | --- | --- | --- |
| CON-01 | alta | 1.2.1 | "Sem doença renal conhecida" e "sem informação" disparavam alerta renal. O mesmo valia para fígado, coração e estômago. | Corrigido. `test_clinical_unknown_states.py` |
| CON-02 | alta | 1.2.1 | Condição escrita fora da lista era descartada em silêncio. | Corrigido: o texto fica e aparece como não avaliado |
| CON-03 | alta | 1.2.1 | Hipertensão e diabetes começavam em "não" sem ninguém responder. | Corrigido: `null` é desconhecido; a migração desfaz o padrão antigo |
| CON-04 | alta | 1.2.1 | Compatibilidade "alta, 85" aparecia junto de dados insuficientes. | Corrigido |
| CON-05 | média | 1.2.1 | Idade ficava vazia para quem só tinha data de nascimento. | Corrigido |
| CON-06 | média | 1.2.1 | O resumo dizia que o IMC foi considerado mesmo sem altura. | Corrigido |
| CON-07 | média | 1.2.1 | Editar parte do cadastro recalculava a completude só com os campos enviados. | Corrigido |
| CON-08 | média | 1.2.1 | Sinais clínicos dos protocolos rápidos nunca apareciam. | Corrigido |
| CON-09 | média | 1.2.1 | A checagem por REST (CDS) não avisava que faltava dado de órgão. | Corrigido |
| CON-10 | alta | 1.2.1 | Tentativa de engravidar gerava proposta de "gestante: sim". | Corrigido |
| CON-11 | alta | 1.2.1 | Formulários enviavam "não" para pergunta sem resposta, sugeriam 70 kg e perdiam texto livre. | Corrigido: sim, não ou não informado. Testes de componente e E2E |
| CON-12 | média | 1.2.1 | Editar o paciente reenviava a idade antiga; números da pessoa anterior ficavam na tela. | Corrigido |
| CON-13 | baixa | 1.2.1 | Erro de formulário era lido como nome técnico do campo. | Corrigido |
| CON-14 | média | 1.2.1 | "Varfarina 5 mg" não era reconhecida, e sais inorgânicos diferentes podiam ser confundidos. | Corrigido. `test_clinical_terms.py`, `test_dcb_registry.py` |
| CON-15 | alta | 1.2.1 | Laudos em inglês perdiam alergias. | Corrigido. `test_clinical_corpus.py` |
| CON-16 | alta | 1.2.1 | O relatório impresso não mostrava o que faltava nem o que foi negado, e trazia códigos internos. A orientação ao paciente repetia a dose de uma prescrição bloqueada. | Corrigido. `test_report_content.py` |
| CON-17 | alta | 1.2.1 | A importação tratava doença descartada e remédio suspenso como atuais, e o aceite em lote os gravava. "Sem alergias" virava nome de alergia. | Corrigido. `test_import_assertions.py` |
| CON-18 | alta | 1.2.1 | 16 rótulos do vocabulário, como "Cirrose" e "Hemodiálise", viravam só "a revisar" quando chegavam como texto. | Corrigido. Mesmo arquivo |

## Segurança e integridade

| ID | Sev. | Origem | O que foi encontrado | Situação e evidência |
| --- | --- | --- | --- | --- |
| CON-19 | **crítica** | 1.2.1 | Uma importação podia apontar para o paciente de outra instituição, ler o cadastro atual e gravar nele. | Corrigido na aplicação e barrado também no banco. `test_authorization_matrix.py`, `test_row_level_security.py` |
| CON-20 | alta | 1.2.1 | Na mesma instituição, importar não exigia vínculo com o paciente. Tarefas de IA sobre paciente também não. | Corrigido |
| CON-21 | alta | 1.2.1 | A administração de qualquer instituição trocava a chave e o modelo de IA de todas. | Corrigido (ADR 022) |
| CON-22 | média | 1.2.1 | Perfil de leitura disparava chamada externa ao abrir a lista de modelos. | Corrigido |
| CON-23 | alta | 1.2.1 | Ligar o sistema pela segunda vez gravava `null` em duas listas do catálogo e derrubava a lista inteira de medicamentos. | Corrigido, com reparo na migração. `test_seed_restart.py` e smoke de containers |
| CON-24 | alta | 1.2.1 | Uma revisão de orientação aprovava o resumo pendente mais antigo, não o da tela. O cache ignorava texto, provedor e modelo. | Corrigido. `test_ai_provider_contract.py` |

## Inteligência artificial

| ID | Sev. | Origem | O que foi encontrado | Situação e evidência |
| --- | --- | --- | --- | --- |
| CON-25 | média | 1.2.1 | Demora ou resposta estranha do provedor virava erro 500. | Corrigido: usa o texto local |
| CON-26 | alta | 1.2.1 | Resposta cortada, filtrada ou recusada era aceita se o JSON fosse válido. | Corrigido nos três formatos de resposta |
| CON-27 | alta | 1.2.1 | A narrativa podia trazer quantidade inventada ou frase de liberação. | Corrigido, com limite: número por extenso não é reconhecido |
| CON-28 | alta | 1.2.1 | A extração do catálogo aceitava dose e endereço de fonte inventados. | Corrigido |

## Engenharia

| ID | Sev. | Origem | O que foi encontrado | Situação e evidência |
| --- | --- | --- | --- | --- |
| CON-29 | média | 1.2.1 | O verificador da API reconhecia quatro tipos de quebra, e cada release somava 39 mil linhas ao Git. | Corrigido (ADR 025) |
| CON-30 | média | 1.2.1 | A leitura de documento crescia com o quadrado do texto: 20 s no caso de teste. | Corrigido: 1,3 s |
| CON-31 | média | 1.2.1 | A lista de relatórios não tinha limite, e a de importações fazia uma consulta por item. | Corrigido. `test_pagination.py` |
| CON-32 | média | 1.2.1 | Os três exemplos FHIR da tela eram recusados pela API. O validador exigia um campo que a alergia não tem em R4. | Corrigido: a API testa os mesmos exemplos |
| CON-33 | baixa | 1.2.1 | Falha ao aceitar ou rejeitar um item importado não aparecia na tela. | Corrigido |
| CON-34 | baixa | 1.2.1 | As imagens Docker ficavam fora do Dependabot. | Corrigido; nginx e PostgreSQL atualizados |
| CON-35 | baixa | 1.2.1 | O site pedia Node.js 22; o projeto exige 24. | Corrigido: o número vem do `package.json` |

## Abertos por decisão ou dependência externa

| ID | Situação | Motivo |
| --- | --- | --- |
| CVE-2026-146838 (glibc) | Exceção mantida até 2027-01-31, sem alteração | Em 30/12/2026 o Debian 13 segue vulnerável e classifica o caso como menor, sem atualização de segurança prevista. Só `forky` e `sid` têm a correção |
| ADR 010 | Sem mudança | O efeito da idade no risco precisa de especialista |
| Provedores de IA reais | `BLOCKED` | Sem credenciais autorizadas para teste |
| Lista DCB oficial | `BLOCKED` | O site recusou acesso automático; o arquivo não foi obtido |
| "Penicilina", "sulfa", "insulina", "anti-inflamatórios" | Sem correspondência, de propósito | A lista de substâncias de cada grupo exige fonte e revisão clínica |
