# Privacidade e LGPD

O Prescripta usa só dados fictícios. Não cadastre pessoa real, não reaproveite as contas da demonstração e não coloque `.env` ou
banco local no Git.

## O que o sistema faz

- **Minimização:** a recepção vê só o cadastro administrativo; o paciente vê só o que foi liberado; mensagens e avisos não levam
  conteúdo clínico.
- **Acesso:** capacidade, organização e vínculo com o paciente valem a cada pedido. Veja
  [autenticação e perfis](authentication-and-roles.md).
- **Registro:** criação, edição, leitura por outro sistema e exportação ficam na auditoria, sem senha nem chave.
- **Importação:** exige consentimento ou base legal, finalidade e origem declarados, e revisão humana antes de mudar o cadastro.
  Identificador externo é guardado como hash e mostrado com máscara.
- **IA:** contexto de paciente não vai para provedor externo.
- **Pedidos do titular:** correção, cópia e exclusão são feitos no portal e respondidos por uma pessoa.
- **Fim do contrato:** a organização exporta os dados e pode pedir a exclusão, com prazo de 30 dias.

## O que fica com a instituição

Base legal, relatório de impacto, encarregado, prazo de guarda por profissão, contrato com operadores, descarte das cópias de
segurança e comunicação de incidentes. O projeto não teve avaliação jurídica nem de conformidade.
