# Protocolos rápidos

Roteiros educacionais para situações de urgência: anafilaxia, parada cardiorrespiratória, convulsão, hipoglicemia, dor torácica,
broncoespasmo e intoxicação medicamentosa. Apoiam o estudo de um fluxo; não são protocolo clínico completo nem conduta.

## Como funciona

- `EmergencyProtocolService` traz a biblioteca com fonte, jurisdição, estado de validação e aviso de cada protocolo.
- O banco guarda a versão do protocolo e cada execução, com contexto, passos, cálculos e relatório. Mudar o protocolo não muda uma
  execução já feita.
- `POST /api/protocols/{id}/run` confere o contexto mínimo, grava a execução e audita.
- `POST /api/protocols/{id}/explain` explica a estrutura enviada, por IA ou texto local.
- O relatório de uma execução sai em PDF, JSON e CSV.

## Limites

- A IA recebe só o protocolo e o contexto reduzido. Ela não cria etapa, dose, fonte ou evidência, e resposta que cite referência
  inexistente é descartada.
- Calculadoras são demonstrativas e sempre pedem confirmação humana.
- Não há revisão clínica externa nem versões separadas para adulto e criança.
- O sistema não aciona SAMU, CIAT nem outro serviço.

Os critérios de fonte estão na [política de fontes](protocol-source-policy.md), e o uso na tela, no
[guia do usuário](../user-guide/protocols.md).
