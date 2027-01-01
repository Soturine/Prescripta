# Da v2.0.1 à v2.1.0: pedido, prova e estado

A v2.0.1 corrige o que a v2.0.0 escondia de quem usa. A v2.1.0 completa a operação de uma clínica na plataforma e a
apresentação do projeto.

| Documento | Para quê |
| --- | --- |
| [Achados](FINDINGS.md) | Cada defeito confirmado, com origem, gravidade, correção e teste |
| [Uso das ferramentas](DOGFOOD.md) | O que as ferramentas do dono rodaram, acharam e não executaram |
| [Prontidão operacional](../../benchmark/operational-readiness-2027-01.md) | O que outros produtos e projetos mostram, e o que foi decidido |
| [Evolução até a v2.0.0](../saas-evolution/README.md) | O registro anterior |

## Estados usados

- **Verificado**: funciona e há uma prova repetível.
- **Parcial**: uma parte funciona, e a linha diz o que falta.
- **Não executado**: dá para testar, mas não foi testado aqui.
- **Depende de fora**: falta credencial, contrato ou profissional.
- **Adiado**: ficou para depois, com motivo.

## v2.0.1

| Critério | Estado | Prova |
| --- | --- | --- |
| Ponto de partida conhecido | Verificado | v2.0.0 em `c2b4287`, sem PR nem issue aberta. 2.022 testes do servidor em PostgreSQL e 351 da interface, todos verdes antes de mudar algo |
| Risco clínico não some | Verificado | V201-01 a V201-12. Cada teste falhou antes da correção |
| Integridade do prontuário | Verificado | V201-13 a V201-24, com disputas reais entre conexões em PostgreSQL |
| Chegar a todo registro | Verificado | V201-25 a V201-32, com mais de 100 pacientes, medicamentos e intervenções |
| Isolamento entre organizações | Verificado | Toda rota na [matriz de autorização](../../security/authorization-matrix.csv), e políticas de linha em toda tabela com dono |
| Contrato da API | Verificado | Só acréscimos. Um campo novo na resposta, [com motivo](../../api/openapi-policy.json) |
| `CVE-2026-146838` (glibc) | Depende de fora | Sem pacote no Debian 13. A exceção não mudou e [vence em 2027-01-31](../../security/accepted-risks.md) |
| Banco da v2.0.0 | Verificado | O esquema é o mesmo. Nada a migrar |
| Banco 1.x | Adiado | Continua recusado e intacto. A ferramenta de transferência entra na v2.1.0 |
| Provedor de IA real | Depende de fora | Sem credencial. Os testes simulam a rede |
| Revisão clínica, jurídica e teste de invasão | Depende de fora | Nenhum foi feito |
| Mídia nova | Adiado | As capturas são da v2.0.0. As definitivas saem com a interface da v2.1.0 |

### Testes da v2.0.1

| Conjunto | Resultado |
| --- | --- |
| Servidor em PostgreSQL 17 | 2.130 de 2.130, nenhum pulado |
| Interface (Vitest) | 362 de 362 |
| Navegador, com o servidor real | 87 cenários, 2 deles só para outro tamanho de tela. Os três que reprovaram na primeira rodada foram corrigidos e repetidos |
| Segredos nos commits (gitleaks 8.24.3) | Nenhum |

A rodada do navegador achou um defeito do próprio trabalho: o seletor novo de paciente tinha perdido o nome do campo no
formulário. Também achou uma hierarquia de títulos errada na Farmácia, que ninguém via porque o médico não chegava lá.
