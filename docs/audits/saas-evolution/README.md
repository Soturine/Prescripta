# Evolução para várias organizações (v1.4 → v2.0)

Registro das ondas que levam o Prescripta de uma instituição para várias. Cada onda acrescenta uma seção aqui e atualiza
o ponto de retomada.

| Documento | Para quê |
| --- | --- |
| [HANDOFF](HANDOFF.md) | Onde parou, o que falta e o que não fazer sozinho |
| [Achados](FINDINGS.md) | Problemas confirmados e como cada um foi fechado |
| [Como cada onda é testada](QA_STRATEGY.md) | Perguntas e provas |
| [Uso das ferramentas](DOGFOOD.md) | O que Assertiva e Derivanta Engine mostraram |
| [Controles negativos](negative-controls.json) | Proteções quebradas de propósito e o teste que percebeu |
| [Manifesto](RUN_MANIFEST.json) | Comandos, versões e resultados |
| [Comparação com outros produtos](../../benchmark/saas-platform-landscape.md) | O que foi aproveitado como ideia |

As decisões estão nas ADR 028 a 031 em [decisões](../../architecture/decisions.md).

## v1.4.0: pedido e entrega

| Pedido | Situação | Onde está |
| --- | --- | --- |
| Decisão de isolamento | Entregue | ADR 028 e 029: mesmo banco, com política de linha em toda tabela com dono |
| Organização, pessoa e vínculo separados | Entregue | `institutions`, `identities`, `users` |
| Criação transacional e repetível | Entregue | `python -m app.cli.organization create` e console |
| Fuso, idioma e ciclo de vida | Entregue | Tela Organização; ativa, suspensa, arquivada, exclusão pedida, apagada |
| Fuso na agenda | Entregue | A unidade nova começa com o fuso da organização e pode ter o seu |
| Transferir a administração | Entregue | Dar a permissão a outra pessoa e retirar a própria. A última administração não sai |
| Convites e início por profissão | Entregue | Uso único, sete dias. Sem envio de e-mail |
| Verificação de CRM ou outro conselho | Não existe | Não há consulta oficial integrada. O sistema não afirma ter verificado |
| Console da plataforma sem dados de pacientes | Entregue | `/platform` |
| Troca de organização conferida no servidor | Entregue | Emite sessão nova e encerra a anterior |
| Permissões ajustáveis | Entregue por pessoa | Cada vínculo tem suas capacidades. Modelos de papel com nome próprio ficam para depois |
| Senha, sessões e segundo fator | Entregue | Segurança da conta; `reset-mfa` na linha de comando |
| Entrada por provedor externo (OIDC) | Adiado | ADR 028: exige um provedor real para ser testado |
| Unidade, sala e equipe | Já existia | Agenda, aba Configuração, e equipe de atendimento do paciente |
| Plano separado de permissão, limites e uso | Entregue | ADR 030. O uso é contado na hora, sem histórico mensal |
| Baixar o plano não apaga nem impede exportar | Entregue | Testado pela API |
| Política de linha em todas as tabelas com dono | Entregue | Ver achados SAAS-01 a SAAS-03 |
| Exportar, apagar, repetir e restaurar | Entregue | [Operar várias organizações](../../operations/organizations.md) |
| Operação: conferência, saúde, segredos e registros | Já existia | Mantido. As métricas só têm método, rota e código, sem organização nem paciente |
| Demonstração com duas clínicas | Entregue | `frontend/e2e/organizations.spec.ts` e contas fictícias |
| Demonstração no navegador preservada | Entregue | Mesmos testes, agora com a tela da organização |

## O que esta evidência não prova

Não houve revisão clínica, teste de invasão independente nem avaliação jurídica. Os planos são exemplos e não têm preço.
O resultado é uma plataforma demonstrativa com dados fictícios.
