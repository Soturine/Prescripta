# Motor de dose

O motor compara a dose informada com uma regra cadastrada e mostra como chegou ao resultado. Ele não escolhe a dose do
paciente. A resposta separa valor prescrito, faixa usual, teto, fórmula, unidade, base corporal, dados faltantes, fonte e
status de validação.

O código está em `backend/app/services/dose_intelligence.py`, `backend/app/domain/dose.py` e
`backend/app/domain/dose_units.py`.

## Como a dose chega à API

`POST /api/prescriptions/check` recebe a dose em um único objeto, `dose`. Campo desconhecido é recusado.

```json
{
  "patient_id": 1,
  "medication_id": 2,
  "dose": {
    "amount": 500,
    "amount_unit": "mg",
    "administration_kind": "intermittent",
    "frequency_per_day": 2,
    "route": "oral",
    "duration_value": 7,
    "duration_unit": "day"
  }
}
```

- `administration_kind` aceita `bolus`, `intermittent` (padrão), `continuous` e `prn`.
- Administração intermitente exige `frequency_per_day` ou `interval_value` com `interval_unit`. Se os dois vierem, precisam
  dizer a mesma coisa.
- Infusão contínua exige `rate_value` e `rate_unit`.
- PRN ("se necessário") não aceita frequência. O teto é `max_administrations_per_day`.
- Concentração, volume, taxa, intervalo e duração exigem sempre valor e unidade.

## Unidades

Massa (`mcg`, `mg`, `g`), volume (`mL`, `L`), tempo, taxas e bases corporais são convertidos com `Decimal` e fatores
racionais, nunca com `float`. Volume só vira massa quando há concentração compatível. Se quantidade e volume vierem juntos,
precisam ser equivalentes. Dose por administração, diária, cumulativa e por procedimento não são comparadas entre si.

O arredondamento segue a política `prescripta-half-even-v1` e afeta só a apresentação. A comparação usa o valor sem
arredondar.

## Bases e fórmulas

- **Fixa:** usa a faixa da regra sem multiplicador antropométrico.
- **Peso real:** `dose por kg × peso atual`.
- **Peso ideal:** fórmula de Devine demonstrativa, dependente de altura e contexto informado.
- **Peso ajustado:** `PI + 0,4 × (peso real − PI)`.
- **Massa magra:** estimativa demonstrativa registrada nos dados usados.
- **Superfície corporal:** Mosteller, `√((altura em cm × peso em kg) / 3600)`.

`mg/kg/dia`, `mg/m²`, `mcg/kg/min` e outras regras devem declarar período e unidade.

## Faixa usual

A regra declara `usual_dose_low`, `usual_dose_high`, `usual_dose_unit` e `usual_range_scope`. O escopo é
`per_administration`, `daily` ou `rate`. Antes de classificar, o motor:

1. interpreta os dois limites como quantidades dimensionais independentes;
2. aplica a mesma base corporal aos limites por kg ou m²;
3. normaliza ambos para uma unidade absoluta comum (`mg`, `mg/day` ou `mg/h`, por exemplo);
4. normaliza a quantidade prescrita para essa mesma dimensão;
5. verifica `low <= high` sem arredondamento de apresentação;
6. classifica com limites inclusivos:

```text
prescribed < low          -> below_usual_range
low <= prescribed <= high -> within_usual_range
prescribed > high         -> above_usual_range
```

Teto absoluto, diário, de procedimento, cumulativo ou de taxa tem precedência sobre a faixa usual e produz
`above_maximum`. Em PRN, compara-se o teto diário declarado, nunca uma exposição presumida. Para anestésicos locais, o teto
por procedimento é avaliado separadamente do teto diário.

## Quando o motor se abstém

Unidade ausente ou incompatível, limites invertidos, concentração ambígua, duração incompleta, peso ou altura ausentes ou
fora das faixas operacionais, frequência inválida, via divergente ou fonte ausente produzem dados insuficientes. Nunca viram
zero nem resultado favorável.

## Limites

- Regras `demo_seed` ou `pending_review` sempre exigem revisão humana, mesmo quando o cálculo cai na faixa.
- As fórmulas não substituem bula, ajuste renal ou hepático, diluição, velocidade de infusão, protocolo de anestesia ou
  julgamento clínico.
- A IA pode explicar o resultado e propor uma regra a partir de uma fonte recuperada. Não pode ativá-la nem alterar cálculo,
  limite ou status.

Veja também [dose acumulada e duração](../clinical-rules/cumulative-dose-and-duration.md) e
[regras de anestesia](anesthesia-dose-rules.md).
