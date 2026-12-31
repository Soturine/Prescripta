# Permissões e acesso

## Objetivo

Explicar por que usuários veem módulos e ações diferentes. O Prescripta combina papel, capacidade, organização, escopo de paciente e estado do recurso.

## Como verificar

1. Confirme usuário, organização e papel da sessão.
2. Consulte a ação desejada e a capacidade indicada no guia da rota.
3. Em **Acesso negado**, registre o contexto e solicite revisão administrativa.
4. Administradores devem conceder o menor conjunto necessário e revisar mudanças.

## Exemplos e erros comuns

Um item também some quando o módulo está desligado para a organização inteira. Nesse caso, ter a permissão não basta;
veja [Organização](organization.md).

`patient.read` libera leitura de pacientes, mas não autoriza editar ou ver todo paciente. `pharmacy.intervention.read` permite entrar na fila, enquanto decidir exige `.decide`. Ocultar botão no frontend não é controle suficiente.

Ver um paciente exige também um vínculo com ele: um atendimento em curso, a equipe de cuidado, uma concessão ou um
acompanhamento. O acompanhamento começa quando o profissional encerra o atendimento e escolhe por quantos dias quer
continuar. Ele não dá nenhuma permissão que a pessoa já não tenha, e termina sozinho na data.

O portal do paciente tem duas permissões. `portal.manage` cuida de convites, acessos e avisos e não abre conteúdo
clínico. `portal.share` libera conteúdo e confere arquivos, só de pacientes com quem a pessoa tem vínculo. O paciente não
tem permissão nenhuma daqui: a conta dele é outra.

O dinheiro tem três permissões separadas. `finance.receive` cobra pela tabela e recebe. `finance.manage` faz o resto do
financeiro: preços, descontos, estornos, despesas, repasses e fechamento. `subscription.manage` cuida do que a
organização paga pelo Prescripta. No estoque de insumos, `stock.use` retira e `stock.manage` cuida do cadastro.

Quem trabalha sozinho pode cuidar da própria agenda, dos convites do portal e dos recebimentos. Em **Acessos e perfis**, marque
**Também cuida da recepção** para profissionais que conduzem atendimento. O papel continua o mesmo.

## Dados, auditoria, IA e autoridade

Usuários, papéis e capacidades são persistidos; alterações e negações relevantes podem ser auditadas. A IA não concede acesso. A decisão do backend sobre a requisição atual é autoritativa.

## Limitações

Capacidades não substituem consentimento, vínculo assistencial, finalidade legítima ou política organizacional.
