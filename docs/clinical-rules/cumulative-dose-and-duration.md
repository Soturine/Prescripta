# Dose acumulada e duração

A dose chega como o objeto `dose`, descrito no [motor de dose](../clinical/dose-intelligence.md). Dele saem a dose diária e a
acumulada, sempre com unidade:

```text
dose_diária = quantidade por administração × administrações por dia
dose_acumulada = dose_diária × duração em dias
```

O resumo inclui dose diária, dose acumulada, duração planejada, limite diário, limite acumulado, duração máxima, uso contínuo
e monitoramento necessário.

## Regras demonstrativas

- Se a dose diária total ultrapassa o limite diário, a prescrição é bloqueada.
- Se a duração planejada ultrapassa o limite demonstrativo, o sistema gera alerta alto.
- Se a dose acumulada estimada ultrapassa o limite acumulado, o sistema gera alerta alto.
- Se a unidade do limite acumulado não é compatível com a dose, o sistema gera alerta alto em vez de comparar.
- Se o medicamento possui limite por condição clínica e o paciente possui essa condição, o limite específico é usado como
  alerta de revisão.
- Se a duração não é informada para medicamento com limite de duração, o sistema pede revisão.

## Uso contínuo e monitoramento

| Código | Quando aparece |
| --- | --- |
| `CONTINUOUS_USE_REVIEW` | Medicamento de uso contínuo sem duração planejada |
| `MONITORING_REQUIRED` | Medicamento com monitoramento cadastrado |
| `PROLONGED_USE_REVIEW` | Mais de 30 dias de um medicamento contínuo ou com monitoramento |

Esses valores são demonstrativos e precisam de validação profissional antes de qualquer uso real.
