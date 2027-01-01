# Configuração de IA e de serviços externos

A tela **IA** escolhe o provedor usado pelos textos explicativos. Sem nenhuma configuração, o Prescripta funciona com
textos locais e não chama serviço externo.

## Provedores

| Provedor | Endereço | Chave |
| --- | --- | --- |
| `fallback` | nenhum; texto local | nenhuma |
| `openai` | oficial, fixo | tela ou `OPENAI_API_KEY` |
| `gemini` | oficial, fixo | tela, `GEMINI_API_KEY` ou `GOOGLE_API_KEY` |
| `ollama` | `OLLAMA_BASE_URL`, padrão `http://localhost:11434` | opcional, `OLLAMA_API_KEY` |
| `openai_compatible` | informado na tela ou em `PRESCRIPTA_AI_BASE_URL`; o host precisa estar em `PRESCRIPTA_AI_ALLOWED_HOSTS` | tela ou `PRESCRIPTA_AI_API_KEY` |

Dado `sensitive` ou `restricted`, como o contexto de um paciente, só vai para `ollama`. Com provedor externo, esses fluxos
usam o texto local. Dado público, sintético ou de demonstração pode ir para provedor externo.

## Quem configura

Só a administração da organização que opera a instalação (`PRESCRIPTA_PLATFORM_INSTITUTION_ID`) salva, apaga, testa ou
ativa provedor e modelo; a escolha vale para todas as organizações. Os demais perfis autorizados veem o estado, nunca a
chave. Os passos estão em [Assistente de IA](../user-guide/ai-assistant.md).

A lista de modelos vem do provedor e fica guardada por 24 horas; atualizar na tela força nova consulta. Se o provedor
falhar, vale a lista guardada. Modelo digitado à mão precisa passar no teste antes de ser ativado.

## Chave

- O frontend não guarda a chave nem chama o provedor.
- Com `PRESCRIPTA_CONFIG_ENCRYPTION_KEY`, a chave é gravada cifrada no banco. Sem essa variável, no ambiente local ela fica
  só na memória do processo; fora dele, salvar é recusado.
- Respostas mostram apenas a máscara. A auditoria registra salvar, apagar, testar, atualizar modelos e ativar, sem a chave.

## Falhas

Tempo esgotado, falha de rede, HTTP 429 e HTTP 5xx têm até três tentativas. Depois de três falhas seguidas, o provedor fica
suspenso por cinco minutos e os fluxos usam o texto local. `GET /api/settings/ai/health` e o painel da tela mostram
provedor, modelo, falhas recentes e suspensão.

## Variáveis

As demais variáveis estão comentadas em `.env.example`.

| Variável | Uso | Padrão |
| --- | --- | --- |
| `PRESCRIPTA_AI_PROVIDER`, `PRESCRIPTA_AI_MODEL`, `PRESCRIPTA_AI_BASE_URL` | valores iniciais, até a tela gravar outros | `fallback`, vazio, vazio |
| `PRESCRIPTA_AI_ENABLE_EXTERNAL_CALLS` | permite chamar provedor | `false` |
| `PRESCRIPTA_AI_ALLOWED_HOSTS` | hosts aceitos por `openai_compatible`, separados por vírgula; só HTTPS na porta 443 | vazio: nenhum |
| `PRESCRIPTA_CONFIG_ENCRYPTION_KEY` | cifra as chaves de IA gravadas no banco | vazio |
| `PRESCRIPTA_EVIDENCE_CONTACT_EMAIL` | contato enviado ao PubMed e ao Crossref; sem ele, as buscas nessas bases não saem | vazio |
| `NCBI_API_KEY` | chave do PubMed, opcional | vazio |
| `OPENALEX_API_KEY` | chave do OpenAlex; sem ela, a busca nessa base não sai | vazio |
| `PRESCRIPTA_RESEARCH_QUERY_ASSISTANT_ENABLED` | assistente que propõe consulta SQL sobre dados agregados | `false` |
| `PRESCRIPTA_OCR_DATA_DIR` | pasta dos dados de idioma do OCR | `backend/ocr-data`; `/opt/ocr-data` na imagem |
| `PRESCRIPTA_COMPOSE_CORS_ORIGINS` | origens aceitas pela API no Docker Compose | `localhost` e `127.0.0.1` na porta do frontend |

O `compose.yaml` da demonstração mantém `PRESCRIPTA_AI_ENABLE_EXTERNAL_CALLS` em `false` e não repassa as variáveis de IA e de
busca de evidência. Para usá-las em container, declare-as no serviço `backend`.

## Relacionados

[IA explicativa](ai-explainer.md) · [Roteador de tarefas](task-router.md) · [Registro das interações](ai-provenance.md) ·
[Prompts](prompt-registry.md) · [Busca de evidência](../evidence/acquisition.md)
