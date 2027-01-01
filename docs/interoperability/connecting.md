# Conectar outro sistema

Para quem desenvolve o outro lado. Tudo aqui é demonstração com dados fictícios. A especificação completa da API está em
[openapi.json](../api/openapi.json).

## O que existe

| Porta | Direção | Situação |
| --- | --- | --- |
| [FHIR R4](https://hl7.org/fhir/R4/): paciente, alergias, condições e medicamentos em uso | O outro sistema lê | Funciona |
| FHIR R4: pacote de dados | O outro sistema envia e uma pessoa revisa | Funciona |
| [CDS Hooks 2.0](https://cds-hooks.hl7.org/): `order-sign` | O outro sistema pergunta antes de assinar | Funciona |
| SMART App Launch com PKCE | O Prescripta busca no outro prontuário | Só no modo local, para teste |
| JSON e CSV | Uma pessoa importa pela tela | Funciona |
| [OMOP CDM 5.4](../architecture/terminology-and-omop-v091.md) | Exportação sintética | Parcial, sete tabelas |

Nenhuma destas portas tem certificado de conformidade. O que foi conferido está no fim da página.

## Pedir acesso

1. Quem atende abre **Segurança da conta > Conexões com outros sistemas**, diz o nome, a finalidade, o prazo e o que o
   sistema poderá fazer. O código `pcx_...` aparece uma vez.
2. A administração aprova em **Organização**. Antes disso o código não funciona.
3. O outro sistema manda `Authorization: Bearer pcx_...` em cada pedido.

![Pedido fictício à espera da administração, com o que o outro sistema poderá ver](../assets/current/connections.png)

A conexão age em nome de quem a pediu. Ela vê só os pacientes dessa pessoa, perde o acesso quando a pessoa perde, não herda
acesso de emergência e dura no máximo 365 dias. Qualquer um dos dois lados a encerra na hora. Cada leitura fica na auditoria,
com a conexão e os pacientes que saíram.

| Escopo | O que permite | A pessoa precisa poder |
| --- | --- | --- |
| `user/Patient.rs`, `user/AllergyIntolerance.rs`, `user/Condition.rs`, `user/MedicationStatement.rs` | Ler | Ler pacientes |
| `import/Bundle.c` | Enviar dados para revisão | Revisar importações |
| `cds/order-sign` | Conferir uma prescrição | Conferir prescrições |

## Ler em FHIR

Base: `/api/fhir/r4`. `GET /metadata` descreve o que existe e não pede código.

```http
GET /api/fhir/r4/Patient?_count=20
GET /api/fhir/r4/AllergyIntolerance?patient=Patient/12
```

- **Páginas:** siga o endereço `next` do pacote até ele não vir mais. Não monte o endereço à mão.
- **Vazio não quer dizer "não tem".** Quando a alergia não foi informada, o pacote traz um `OperationOutcome` com
  `incomplete`. Quando alguém confirmou que não há, o aviso é outro. Trate os dois casos.
- **Recusas** também são `OperationOutcome`. Paciente que a conexão não alcança responde 404, igual a um que não existe.

## Enviar para revisão

`POST /api/fhir/r4/Bundle` com `Idempotency-Key`. A resposta 202 diz o número do lote. Nada entra no prontuário até uma pessoa
aceitar item por item. Pacientes nunca são juntados por nome.

Se a resposta não chegar, mande de novo **com a mesma chave**: o lote não se repete. A mesma chave com outro conteúdo responde
409. Espere mais a cada tentativa. Em `401`, pare e chame uma pessoa: a conexão venceu ou foi encerrada.

## Perguntar antes de assinar

`GET /api/cds-services` descreve o serviço e o que ele precisa em `prefetch`. O Prescripta nunca chama de volta o endereço em
`fhirServer`. Se faltar algum dado, um cartão diz o que faltou, e a resposta não é favorável. Ausência de cartão não quer dizer
que a prescrição é segura. Pedidos enviados juntos também são conferidos entre si.

## Ver funcionando

```bash
PRESCRIPTA_CONNECTION_TOKEN=pcx_... python scripts/simulate_ehr.py --base http://127.0.0.1:8000
```

O script faz o caminho inteiro: descobre o serviço, confere uma prescrição, responde ao cartão, lê pacientes e listas e envia um
pacote duas vezes com a mesma chave. Na demonstração, peça a conexão com a conta da farmácia, que tem todos os acessos.
`backend/tests/test_connections.py` roda este mesmo script.

Para o caminho contrário, em que o Prescripta busca em outro prontuário:

```bash
python scripts/smart_sandbox.py --port 8090
# No backend: PRESCRIPTA_SMART_ISSUERS='{"http://127.0.0.1:8090/fhir": "prescripta-teste"}'
```

Abra **Importações clínicas > Buscar em outro prontuário**. O acesso recebido é usado uma vez e descartado: não vai para o banco
nem para o registro. O que o outro lado não enviou aparece como aviso no lote. Fora do modo local a API não inicia com esta opção.

## O que foi conferido

- [Validador oficial da HL7](https://github.com/hapifhir/org.hl7.fhir.core/releases/tag/7.0.11), versão 7.0.11, FHIR 4.0.1, em
  2026-12-31: 12 respostas reais da API, geradas por `simulate_ehr.py --save`, **sem erro**. Resta a recomendação `dom-6`, de incluir um texto legível em
  cada recurso. A primeira rodada achou um erro de verdade, a falta de `fullUrl` nos avisos, já corrigido e com teste.
- Perfis nacionais (BR Core, ES Core) **não** foram conferidos.
- CDS Hooks e SMART foram testados contra os simuladores deste repositório, não contra produto de terceiros.

## O que exige parceria

| Sistema | O que falta |
| --- | --- |
| [RNDS](https://rnds-guia.saude.gov.br/docs/introducao/) | Credenciamento do estabelecimento, certificado digital e homologação no Ministério da Saúde |
| TISS | Contrato com operadora, versão vigente do padrão da ANS e regras de cobrança |
| HL7 v2 | O guia de mensagens do hospital: cada um usa campos próprios |
| DICOM | Servidor de imagens da instituição. Aqui entra só o laudo, em PDF |

Nenhum deles tem código aqui. Uma interface vazia seria desenhada sem fonte e pareceria pronta. Quando houver parceria, a entrada é
um adaptador em `backend/app/integrations/adapters`, que produz registros pendentes de revisão como os outros. Não há leitura
automática de portais de hospital, e não haverá.

## OMOP 5.5

A [versão 5.5](https://github.com/OHDSI/CommonDataModel/releases/tag/v5.5.0) saiu em agosto de 2026. O adaptador continua em 5.4
parcial, com sete tabelas. A mudança não o afeta hoje, e mudar o número sem rodar o DQD e o Achilles sobre um banco completo seria
uma alegação sem prova.
