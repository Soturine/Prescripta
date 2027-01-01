# Roadmap

Direção, não compromisso: nenhum item tem data. O que já existe está na [matriz de capacidades](product/capability-matrix.md),
e o que falta em cada área, em [limitações conhecidas](product/known-limitations.md).

## Depende só do projeto

1. **OMOP CDM.** Rodar DQD e Achilles sobre a base sintética antes de ampliar o adaptador ou passar para a 5.5.
2. **Aparelhos reais.** Testar o aplicativo instalado em iPhone, Android e leitor de tela.
3. **Quem trabalha sozinho.** Decidir se uma pessoa pode administrar e atender com a mesma conta, e com que proteção.
4. **Importar pacientes em CSV**, com relatório das linhas recusadas.

## Depende de especialistas

| Tema | Falta |
| --- | --- |
| Regras clínicas | Revisão de idade, dose, psicotrópicos, protocolos e modelos de registro por profissionais de cada área |
| Catálogo brasileiro | Revisão dos dez nomes que diferem da lista DCB. Identidade oficial não cria regra clínica |
| Outros países | Catálogo de fonte oficial, licença e revisão profissional de cada país |
| Textos legais | Revisão jurídica dos termos e dos pedidos sobre dados pessoais |

## Depende de contratos e credenciais

| Tema | Falta |
| --- | --- |
| Identidade | Testar a entrada externa com um provedor de verdade |
| Mensagens | Servidor de e-mail de quem opera; fornecedor de SMS e WhatsApp |
| Assinatura | Conta de teste da Stripe para um ciclo completo; depois, contrato, preços e nota fiscal do serviço |
| IA | Credencial autorizada para testar provedores reais |
| Interoperabilidade | RNDS, TISS e HL7 v2, cada um com credenciamento e homologação próprios |

## Depende de avaliação independente

Validação clínica, enquadramento regulatório, sistema de qualidade, LGPD institucional, teste de invasão e conformidade
oficial de interoperabilidade são programas externos ao código. Sem eles, o Prescripta continua demonstrativo. Hospedar
clientes reais exige ainda metas de recuperação medidas em ambiente real, plantão e resposta a incidentes.
