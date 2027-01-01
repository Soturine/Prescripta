# Fluxos clínicos

## Checagem de prescrição

1. Escolha paciente e medicamento.
2. Informe a dose: quantidade, unidade, frequência, via e duração.
3. O backend reúne o contexto do paciente e calcula os alertas.
4. A tela mostra primeiro a visão clínica. Detalhes técnicos ficam recolhidos.
5. Relatório e explicação podem ser pedidos sem alterar a decisão.

Veja [motor de risco](../clinical-rules/risk-engine.md) e [modo sem histórico](no-history-mode.md).

## Histórico do paciente

A linha do tempo junta atendimentos, registros, documentos revisados, exames, importações aceitas e protocolos. Cada perfil vê os
tipos que já pode ler. O [perfil funcional](patient-functional-profile.md) fica na ficha.

## Protocolos

Protocolos são versionados. Cada execução guarda versão, contexto, passos, cálculos e relatório. Veja
[protocolos rápidos](../protocols/emergency-protocols-architecture.md).

## Relatórios

O conteúdo vem do backend, com hash. A narrativa pode ser assistida por IA. Veja [relatórios](../reports/README.md).
