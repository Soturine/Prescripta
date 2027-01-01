# Normalização e deduplicação

## Normalização

O backend normaliza nomes de medicamentos, princípios ativos, classes, alergias, reações, condições e órgãos. Ele ignora
maiúsculas e acentos e resolve sinônimos simples:

- `Nimesulida` e `NIMESULIDA` viram `nimesulida`;
- `rim`, `rins` e `insuficiência renal` viram `renal`.

Marcas como Novalgina e Anador, e o nome metamizol, resolvem para dipirona por uma tabela curada brasileira. O valor original
é preservado. Dorflex, Neosaldina e Lisador são associações: na importação ficam com o nome original e vão para revisão.

Condições passam pelo [vocabulário controlado](../clinical-rules/controlled-clinical-vocabulary.md).

## Deduplicação

- Listas clínicas são deduplicadas pelo termo normalizado.
- O cadastro recusa paciente duplicado por nome normalizado e idade ou data de nascimento.
- Conflito entre dado importado e cadastro fica para uma pessoa decidir, na
  [reconciliação](../interoperability/clinical-reconciliation.md).

## Histórico

A triagem rápida acrescenta itens e não apaga alergias, medicamentos contínuos nem reações já registradas. O antes e o depois
ficam na auditoria.
