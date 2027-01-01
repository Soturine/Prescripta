# Guia do usuário

Este guia descreve o Prescripta por tarefa. Ele é mantido em português, com [guias essenciais em espanhol](../es/README.md); a
interface também existe em inglês e espanhol. O sistema apoia o trabalho clínico, mas não substitui julgamento profissional, protocolos institucionais, bula validada nem decisão humana.

## Como ler cada página

Cada página informa objetivo, acesso, pré-requisitos, passos, persistência, auditoria, papel da IA, resultado autoritativo e limitações. Quando uma página remete a este contrato, aplicam-se também estas regras:

- o backend valida autorização, escopo de paciente e transições, mesmo que a interface oculte uma ação;
- alertas, níveis de risco, bloqueios e resultados clínicos vêm de regras determinísticas;
- IA pode explicar, classificar ou propor conteúdo sobre fontes fornecidas, nunca decidir risco ou conduta;
- conteúdo de IA e orientações práticas ficam pendentes de revisão quando indicado;
- falhas externas mantêm um fallback explícito e não convertem ausência de evidência em segurança;
- alterações relevantes e acessos sensíveis geram eventos de auditoria sem segredos ou identificadores desnecessários.

## Percursos

- [Primeiro acesso](getting-started.md), [navegação](navigation.md) e [segurança da conta](account-security.md)
- [Organização, convites e troca de clínica](organization.md)
- [Financeiro da clínica](finance.md) e [estoque de insumos](stock.md)
- [Portal do paciente, para a equipe](patient-portal.md) e [para o paciente](portal-for-patients.md)
- [Agenda](schedule.md), [registros de atendimento](records.md) e [laudos e documentos](clinical-documents.md)
- [Dashboard](dashboard.md), [pacientes](patients.md) e [checagem de prescrição](prescription-check.md)
- [Farmácia clínica](pharmacy.md), [reconciliação](medication-reconciliation.md) e [protocolos](protocols.md)
- [Evidências](evidence.md) e [pesquisa/RWE](research/README.md)
- [Auditoria](audit.md), [assistente de IA](ai-assistant.md) e [permissões](permissions-and-access.md)
- [Idioma e tema](language-and-localization.md) e [glossário](glossary.md)

## Sequência recomendada para a demo

1. inicie por Docker ou pelo setup local e entre com um [perfil demo](../../README.md#perfis-demonstrativos);
2. use **Visão geral** para reconhecer tarefas e pendências do papel;
3. abra **Pacientes**, anexe um laudo fictício e aceite só os itens corretos;
4. consulte **Medicamentos** e execute uma **Checagem clínica**;
5. com perfil autorizado, explore **Farmácia clínica**, reconciliação e **Protocolos**;
6. consulte relatórios, **Evidências** e o workspace de **Pesquisa e RWE**;
7. confirme a trilha em **Auditoria**, troque o idioma e encerre a sessão;
8. quando necessário, recrie o seed local pelo [troubleshooting](../setup/troubleshooting.md).

## Ambiente demonstrativo

Exemplos e dados de demonstração são sintéticos. Não insira CPF, CNS, telefone, endereço, e-mail ou qualquer identificador real em ambientes não aprovados para dados clínicos.
