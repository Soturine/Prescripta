# Estender o Prescripta

Há duas formas de acrescentar algo sem alterar o código. Nenhuma delas roda código de terceiros dentro do sistema.

| Quero | Use | Quem autoriza |
| --- | --- | --- |
| Formulários da minha especialidade | [Pacote de modelos](#pacote-de-modelos) | A administração publica cada um |
| Ler pacientes, enviar dados ou ser avisado | [Conexão](connecting.md) | A pessoa pede, a administração aprova |
| Conferir no Prescripta uma prescrição feita em outro sistema | [CDS Hooks](connecting.md) | A mesma conexão, com o escopo próprio |

## Pacote de modelos

É um arquivo JSON com até 40 modelos. Este é o menor que funciona:

```json
{
  "format": "prescripta.pack/1",
  "id": "org.exemplo.nutricao",
  "version": "1.0.0",
  "name": "Nutrição: retorno",
  "publisher": "Clínica Exemplo",
  "license": "CC-BY-4.0",
  "locale": "pt-BR",
  "templates": [
    {
      "title": "Retorno",
      "profession": "nutrition",
      "form": {
        "sections": [
          {
            "key": "retorno",
            "title": "Retorno",
            "fields": [{ "key": "mudou", "label": "O que mudou", "type": "long_text", "required": true }]
          }
        ]
      }
    }
  ]
}
```

O pacote entra em **Modelos de registro > Pacotes de modelos**. Ou entra inteiro, ou não entra. Tudo chega como rascunho: nada vale para
os atendimentos até alguém da administração ler e publicar. O pacote não leva prazo de guarda, e um arquivo com esse campo é
recusado: quem decide o prazo é a organização que recebe.

Para criar um, monte os modelos na tela e use **Exportar modelos**. O arquivo não traz nenhum registro de paciente.
[Este exemplo](../../examples/packs/nutrition-first-visit.json) é conferido pelos testes.

### O que o servidor recusa

- Formato diferente de `prescripta.pack/1`. Formato novo terá outro número, e este continuará aceito.
- Qualquer campo que não esteja no contrato, em qualquer nível. Não existe lugar para script, endereço ou HTML.
- Condição que aponta para um campo que não existe, chave repetida ou tipo de campo desconhecido.

O contrato completo está em `TemplatePack`, no [OpenAPI](../api/openapi.json).

## Um sistema à parte

Uma função nova, como um painel ou um assistente, é um programa seu que fala com a API por uma conexão. Três exemplos prontos em
[scripts](../../scripts), só com a biblioteca padrão do Python:

| Arquivo | O que mostra |
| --- | --- |
| `simulate_ehr.py` | Ler FHIR, enviar um pacote e responder a um cartão |
| `webhook_receiver.py` | Receber avisos e conferir a assinatura |
| `smart_sandbox.py` | O outro prontuário, para testar a busca por SMART |

Não há biblioteca cliente publicada. O [OpenAPI](../api/openapi.json) gera uma em qualquer linguagem, e a CI compara cada versão com
a anterior para não quebrar quem já usa.

## O que não existe

- Loja de extensões. Um pacote é um arquivo que você recebe de alguém em quem confia.
- Regra de prescrição por pacote. Regra clínica exige fonte e revisão, e entra pelo código.
- Código de terceiros na tela ou no servidor. O motivo está na ADR 053, em [decisões](../architecture/decisions.md).
