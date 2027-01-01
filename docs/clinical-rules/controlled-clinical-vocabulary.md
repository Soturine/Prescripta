# Vocabulário clínico controlado

As condições do paciente são códigos de uma lista fechada, em `backend/app/services/controlled_vocabulary.py`. O banco guarda
o código, e a interface mostra o rótulo.

Cada entrada tem `category`, `code`, `label`, `severity_weight` e `description`. Categorias: `renal`, `hepatic`, `cardiac`,
`gastrointestinal`, `metabolic`, `pregnancy_lactation`, `mental_health` e `reproductive_gynecologic`.

| Código | Rótulo |
| --- | --- |
| `funcao_renal_a_revisar` | Função renal a revisar |
| `risco_cardiovascular_a_revisar` | Risco cardiovascular a revisar |
| `historico_gastrointestinal_a_revisar` | Histórico gastrointestinal a revisar |
| `sangramento_gastrointestinal` | Sangramento gastrointestinal |

## Normalização

Palavra genérica vira o código "a revisar" da categoria:

- `renal` -> `funcao_renal_a_revisar`
- `cardiaco` -> `risco_cardiovascular_a_revisar`
- `gastrointestinal` -> `historico_gastrointestinal_a_revisar`

"Não informado" e "ausência confirmada" têm códigos próprios e nunca se confundem (ADR 024).
