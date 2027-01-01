# Princípio ativo primeiro

O princípio ativo é a entidade central do catálogo. Marca, sal, combinação e nome comercial levam a ele.

| Modelo | O que guarda |
| --- | --- |
| `ActiveIngredient` | `dcb_name`, `normalized_name`, `synonyms`, `therapeutic_classes`, `common_brands`, `jurisdiction`, `source`, `validation_status` |
| `DrugProduct` | `active_ingredient_id`, `commercial_name`, `manufacturer`, `concentration`, `pharmaceutical_form`, `allowed_routes`, `anvisa_registration_number`, `bula_url`, `source`, `validation_status` |
| `Medication` | O item que se prescreve na demonstração: aponta para o princípio ativo e traz aliases, limites, cautelas, política, fonte e jurisdição |

`Novalgina`, `Anador`, `Dorflex`, `Neosaldina` e `Lisador` não são cinco princípios ativos: são nomes que resolvem para
`dipirona`.

A alergia do paciente e o produto prescrito passam pelo mesmo resolvedor. Termo não reconhecido gera dados insuficientes, e
marca usada por dois produtos diferentes não é resolvida por palpite (ADR 018).
