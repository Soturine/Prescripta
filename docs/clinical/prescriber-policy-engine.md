# Política do prescritor

`PrescribingPolicyService`, em `backend/app/services/prescribing_policy.py`, combina profissão, vínculo com o paciente e
política cadastrada. A IA não participa.

## Quatro camadas que não devem ser confundidas

1. **Permissão do sistema:** perfil autorizado pelo backend a iniciar uma checagem.
2. **Legal/regulatória:** somente com fonte oficial clara, jurisdição e versão.
3. **Política institucional:** regra local ou demonstrativa, sem alegação de lei geral.
4. **Recomendação clínica:** cautela ou revisão por especialidade, sem bloqueio legal.

O resultado informa status, perfil, regras aplicadas, especialidades obrigatórias e recomendadas, credenciais ausentes, tipo
de receita, avisos, notas e fontes. Versão, instituição, vigência, possibilidade de override e segunda revisão acompanham a
avaliação quando existem.

Médico sem perfil clínico recebe `insufficient_credentials`. Credencial demo permanece `demo_unverified`: não há consulta a
CRM, CFM ou RQE. A enfermagem só passa por um
[protocolo institucional](../clinical-workflows/nursing-protocol-prescribing.md) vigente.

Metadona e anestésicos usam políticas institucionais demo com revisão especializada e monitoramento. Isso não significa que
uma especialidade seja legalmente a única autorizada. Uma regra marcada `legal_regulatory` sem fonte é rebaixada para aviso
pendente de revisão.

## Cadastro e revisão

Os campos ficam no cadastro do medicamento, o que permite importação em lote e curadoria sem condicionais por nome na
interface. Bloqueios não regulatórios são apresentados como revisão humana. Mudanças devem registrar autor, fonte,
justificativa e evento de auditoria.

Uma exceção a alerta exige motivo e segundo revisor, e não vale para bloqueio crítico. A efetividade disso depende da
instituição.
