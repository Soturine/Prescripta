# Autenticação, perfis e autorização

## Sessão

`POST /api/auth/login` valida a senha (Argon2) e, quando ativo, o segundo fator. O navegador recebe o
cookie `prescripta_session`: HttpOnly, SameSite Lax e `Secure` fora do modo local. O `access_token` no
corpo da resposta serve a clientes de API; a interface usa só o cookie.

Cinco falhas em 15 minutos bloqueiam a conta por 15 minutos. A contagem é feita no banco, em uma única
instrução, então tentativas em paralelo contam todas. O mesmo limite vale para o segundo fator.

| Ação | Efeito |
| --- | --- |
| Sair | Revoga no servidor o token apresentado, até ele vencer |
| Encerrar as outras sessões | Invalida todos os tokens da conta, menos o atual |
| Ativar ou desativar o segundo fator | Encerra as outras sessões |
| Conta desativada pela administração | A próxima requisição é recusada |

Uma pessoa pode ter vínculo com mais de uma organização. Trocar pelo menu confere o vínculo no servidor, encerra a
sessão atual e abre outra, com o papel e as permissões daquele vínculo. Ser desativado em uma não afeta as outras.

## Entrar em uma organização

A administração cria um convite e envia o endereço por um canal seguro. O código fica no fragmento do endereço, que
não chega ao servidor nem a registros de acesso. Quem já tem conta confirma a própria senha e o segundo fator; quem
não tem cria a senha. Senha errada conta para o bloqueio da conta. O convite vale 7 dias e uma vez.

A pessoa troca a própria senha em `POST /api/auth/password`, com a senha atual e o segundo fator quando ativo. A troca
encerra as outras sessões em todas as organizações, desliga a conta externa e apaga o endereço do calendário. Conta com senha escolhida por quem a criou só aceita convite de
outra organização junto com uma senha nova.

Com servidor de e-mail configurado, o convite também vai por e-mail, e abrir o endereço recebido confirma a posse. Sem
servidor, quem recebe o endereço é quem entra.

Token sem `jti` é recusado, porque não poderia ser revogado.

## Segundo fator

Cada pessoa ativa o segundo fator em **Segurança da conta**:

1. O sistema mostra a chave para digitar no aplicativo autenticador.
2. Um código correto confirma a ativação. Antes disso nada muda no login.
3. Dez códigos de recuperação aparecem uma única vez. Cada um funciona uma vez.

O TOTP segue o RFC 6238: SHA-1, seis dígitos, janela de um passo de 30 segundos para cada lado. Um
código já usado não serve de novo. O segredo fica cifrado e os códigos de recuperação, em
hash lento (scrypt) com sal por usuário.

A administração pode remover o segundo fator de outra conta da mesma instituição, para quem perdeu o
aparelho. Não pode fazer isso com a própria conta nem com a de quem também trabalha em outra organização.

Senha, token, segredo e chave de API não aparecem em auditoria nem em respostas de leitura. Não há
chaves de acesso (*passkeys*). A entrada por OpenID Connect e a senha nova por e-mail são opcionais: veja
[contas externas](../operations/sign-in.md) e [e-mails](../operations/messages.md).

## Profissão, papel e capacidades

Papel não é autorização suficiente. Cada usuário possui profissão, especialidades, status de
credencial demonstrativa e uma lista explícita de capacidades permitidas pelo template profissional.
O backend rejeita capacidades fora do template.

| Perfil | Escopo demonstrativo principal |
| --- | --- |
| `admin` | usuários, catálogo, configuração e governança; sem acesso clínico implícito |
| `medico` | paciente relacionado, checagem, relatório/orientação e override conforme grants |
| `enfermagem` | paciente relacionado e ações permitidas por policy; não prescreve genericamente |
| `farmaceutico` | catálogo e reconciliação/revisão farmacêutica |
| `psicologo` | paciente relacionado, segmento psicológico separado e registro restrito que só quem guarda lê |
| `fisioterapeuta`, `fonoaudiologo`, `nutricionista`, `dentista`, `profissional_saude` | paciente relacionado e registro de atendimento; sem checagem de prescrição |
| `auditor` | auditoria/relatórios autorizados, sem alteração clínica |
| `clinical_safety_officer` | auditoria e governança de segurança, sem acesso a paciente por papel |
| `recepcao` | agenda da instituição e cadastro administrativo de pacientes; nenhuma tela clínica |
| `pesquisador` | estudos sintéticos e resultados agregados |

O frontend oculta rotas e ações pela mesma lista de capacidades, mas cada rota FastAPI repete a
checagem e continua sendo a autoridade.

## Autorização por paciente

O acesso exige simultaneamente instituição compatível, capacidade global e uma relação ativa que
cubra objeto, capability e purpose. Relações possíveis:

- grant direto com vigência e revogação;
- participação ativa em care team;
- care episode ativo;
- break-glass temporário e explícito.

Estar no mesmo tenant não concede lista nem leitura. Listagens são filtradas no banco; tentativa
direta sem relação retorna negação sem revelar a existência do objeto. Importações e tarefas de IA
ligadas a um paciente exigem a mesma relação. Auditoria, painel, execuções de protocolo e relatórios
seguem o limite de instituição. A negação e a operação clínica
compartilham os limites transacionais definidos para evitar auditoria órfã.

Break-glass exige capability, purpose, motivo detalhado, duração curta e chave de idempotência. Pode
ser encerrado, não atravessa tenant e gera eventos de abertura/uso/encerramento. Não remove a
necessidade de revisão institucional.

## Matriz e segunda barreira

[authorization-matrix.csv](authorization-matrix.csv) lista cada operação da API e o resultado para cada
perfil. Ela é gerada pela própria aplicação, e um teste falha quando o comportamento muda sem o arquivo
mudar. Para atualizar, em `backend`: `python -m tests.test_authorization_matrix`.

No PostgreSQL, toda tabela que pertence a uma organização ou a uma pessoa também tem política de linha. Alcance e
limites estão no [ADR 029](../architecture/decisions.md).

A chave e o modelo de IA, o catálogo de medicamentos e o console da plataforma valem para toda a instalação. Só a
administração da instituição operadora (`PRESCRIPTA_PLATFORM_INSTITUTION_ID`) pode mudá-los. Ela não ganha acesso a
prontuário de outra organização.

O plano da organização é outra checagem: módulo desligado responde `403` com o código `module_disabled`, mesmo para
quem tem a permissão.

## Segmentos sensíveis

Conteúdo psicológico usa `patient.sensitive_psychology.read`/write e não é incluído em grants clínicos
genéricos. Administrador, auditor ou profissional da mesma instituição não recebe o segmento por
inferência.

## Dados fictícios

As contas `@prescripta.local` e credenciais exibidas na tela de login existem apenas no seed local.
Ambiente não local rejeita auto-seed, SQLite, CORS local/wildcard e segredos padrão.
