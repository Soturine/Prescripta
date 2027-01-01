# Análises determinísticas e pacote de pesquisa

## Analysis Plan

Cada versão liga uma execução de coorte concluída a objetivos, variáveis, etapas, abordagem de dados
ausentes, outputs e limitações. Apenas `population_count`, `numeric_summary`,
`categorical_distribution`, `prevalence`, `incidence_rate`, `baseline_table_1`, `resource_utilization` e as
[medidas comparativas](comparative-analytics.md) são aceitos.
O plano precisa de revisão humana independente.

## Execução

A execução exige protocolo, coorte, outcome e plano revisados, snapshot compatível e ausência de
finding crítico aberto. Média, desvio-padrão populacional, mediana, Q1, Q3, IQR, mínimo, máximo,
missingness e distribuições são calculados deterministicamente. Prevalência sempre informa numerador,
denominador e janela. Incidência exige pessoa-tempo explícito e positivo.

O hash estável usa hashes das definições, marcador do dataset, resultados e versões de origem; horário
e executor não entram no conteúdo reprodutível.

## Pacote de pesquisa

O plano fixa `cohort_run_id`, a execução de qualidade de dados compatível e as versões revisadas de cada outcome. Uma versão nova ou um
achado de outro estudo não altera nem bloqueia uma análise já feita.

O pacote reúne estudo, protocolo, coorte, referências de concept sets, outcomes, plano, resultados, resumo de qualidade, proveniência,
fontes, limitações, terminologia, mapeamentos, linhagem OMOP e matriz de compatibilidade. O manifesto registra a versão do formato, as
políticas `aggregate_only` e `synthetic_only`, o hash de cada arquivo e o hash do pacote. O verificador recalcula tudo e acusa arquivo
ausente, alterado ou não listado.

Não há linha de paciente nem alegação causal, clínica ou de mundo real. Hash não equivale a assinatura, horário confiável ou
armazenamento imutável.
