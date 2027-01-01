# Referências externas, dezembro de 2026

O que outros sistemas, normas e estudos mudaram nas decisões do projeto. Consulta em 2026-12-30.
Nada aqui foi copiado para o produto. Citar uma norma não significa cumpri-la.

**Tipo da fonte:** oficial, projeto (documentação ou repositório do próprio software), estudo ou
fornecedor (afirmação comercial, não verificada).

## Regulação brasileira

| Fonte | O que diz | Efeito no Prescripta |
| --- | --- | --- |
| Anvisa, perguntas e respostas sobre software como dispositivo médico, 2ª edição, out. 2026 ([PDF](https://www.gov.br/anvisa/pt-br/centraisdeconteudo/publicacoes/produtos-para-a-saude/manuais/p-r-software.pdf)), oficial | Agenda sozinha não é dispositivo médico (p. 17 e 20). Alerta automático de interação pode ser (p. 35). Bloqueio de dose e execução de protocolo são (p. 59 e 60). Distribuir de graça ou como piloto não isenta (p. 73, 74, 84 e 87). | O aviso de uso educacional fica em todas as superfícies. A agenda não interpreta dado clínico. |
| Mesma fonte, p. 55 | Cálculo de dose que mostra fórmula, passos e fonte tem enquadramento diferente do que esconde. | O resultado mostra operandos, conversões e fonte. |
| Mesma fonte, p. 112 | Chamada em tempo real a IA de terceiro fora do controle do fabricante não atende ao requisito. | Contexto de paciente só vai a provedor local. |
| RDC 657/2022, oficial | Vigente; revisão na agenda regulatória 2026–2027. | Revisar o enquadramento antes de qualquer uso real. |
| RDC 1.000/2025, oficial | Receita eletrônica integrada ao SNCR obrigatória a partir de 4 mar. 2027. | Emissão de receita está fora do escopo. |
| Lista DCB, IN 473/2026 ([biblioteca Anvisa](http://bibliotecadigital.anvisa.gov.br/jspui/handle/anvisa/22551)), oficial | Lista oficial de nomes. Planilha do Excel, baixada pelo operador; o acesso automático foi recusado. | Importada pelo operador, sem raspagem. |

Este resumo não é parecer jurídico. As páginas citadas devem ser relidas por quem responde pelo
enquadramento.

## Segurança de medicamentos

| Fonte | O que diz | Efeito no Prescripta |
| --- | --- | --- |
| Poly et al., 2020 ([PMC7400042](https://pmc.ncbi.nlm.nih.gov/articles/PMC7400042/)), estudo | Médicos ignoram de 46% a 96% dos alertas. | Avisos de baixo risco ficam recolhidos; o bloqueio tem forma própria. |
| Nanji et al. ([PMC7646870](https://pmc.ncbi.nlm.nih.gov/articles/PMC7646870)), estudo | 73% dos alertas foram ignorados e cerca de 60% dessas decisões eram adequadas. | Uma exceção exige motivo e segundo revisor. Bloqueio crítico não aceita exceção. |
| DDInter 2.0 ([termos](https://ddinter2.scbdd.com/terms/)), projeto | Uso não comercial. Ausência de registro não prova segurança. | Base não importada. Sem cobertura, o sistema se abstém. |
| RxNav, projeto | Recurso de interações encerrado em 2 jan. 2024. | Não é dependência. |
| openFDA, oficial | Dados de rótulos dos Estados Unidos em CC0. | Secundário no contexto brasileiro; não importado. |

## Agenda e clínica

| Fonte | O que diz | Efeito no Prescripta |
| --- | --- | --- |
| FHIR R4 `Appointment`, `Schedule` e `Slot`, oficial | Horário livre não garante a reserva. Agendamento e atendimento são recursos separados. | Modelo separa `Appointment` de `Encounter`. A garantia vem do banco. |
| OpenMRS, módulo de pacientes 12.1.1 (MPL 2.0), projeto | Separa cadastro administrativo de prontuário. | A recepção usa um diretório sem conteúdo clínico. |
| OpenEMR 8.6 (GPL-3.0), projeto | Cobre agenda, faturamento e prontuário. | Faturamento foi deixado de fora de propósito. |
| Cal.com, projeto | A versão aberta passou a declarar uso pessoal, não de produção. | Não incorporado. |
| iClinic e Feegow, fornecedor | Anunciam agenda, lembrete e prontuário integrados. | Só confirmam o que o público espera; nenhum texto ou tela foi copiado. |

## Interoperabilidade e pesquisa

| Fonte | O que diz | Efeito no Prescripta |
| --- | --- | --- |
| OMOP CDM ([documentação](https://ohdsi.github.io/CommonDataModel/)), projeto | A versão atual é a 5.5. | O adaptador é declarado como 5.4 parcial. O que falta para mudar está no [roadmap](../ROADMAP.md). |
| DQD 2.9.1, Achilles 1.7.2 e ATLAS 3.0, projeto | Ferramentas de qualidade do ecossistema. | Não executadas; nenhuma conformidade é declarada. |
| CDS Hooks 2.0.1 ([especificação](https://cds-hooks.hl7.org/)), projeto | Define cartões e motivos codificados para ignorar alertas. | O serviço `order-sign` segue a especificação e foi testado só com cliente simulado ([conectar](../interoperability/connecting.md)). |
| RNDS, oficial | Exige certificado e credenciamento. | Nenhuma conexão foi tentada. |

## Lacunas desta pesquisa

- A página da AHRQ sobre fadiga de alertas recusou o acesso; não foi usada como prova.
- Nenhum relato de usuários em fóruns foi usado como evidência.
- Preços e recursos de fornecedores mudam e não foram verificados em conta própria.
