# Ponto de retomada

Atualizado em 2026-12-31, ao fechar a v1.4.0. Para quem for continuar o trabalho, pessoa ou agente.

## Estado

| Onda | Situação |
| --- | --- |
| v1.4.0: várias organizações na mesma instalação | Concluída. [Pedido e entrega](README.md) |
| v1.5.0: prontuário por profissão e agenda avançada | Não começou |
| v1.6.0: portal do paciente e comunicação | Não começou |
| v1.7.0: financeiro e cobrança simulada | Não começou |
| v1.8.0: espanhol e interoperabilidade | Não começou |
| v1.9.0: celular, PWA e extensões | Não começou |
| v2.0.0: consolidação | Não começou |

## Como o isolamento funciona

- `institutions` é a organização, `identities` é a pessoa que entra e `users` é o vínculo entre as duas. Papel e
  permissões ficam no vínculo. `current_user.id` é sempre o vínculo.
- A rota declara o módulo em `backend/app/main.py` e a permissão na própria rota. As duas precisam valer.
- Tabela nova com dono precisa entrar na lista de `backend/app/database/session.py` e ganhar política na migração.
  `tests/test_tenant_tables.py` reprova quem esquecer.
- A matriz de `docs/security` é gerada. Rota nova exige gerar de novo.
- O catálogo é comum. Só a organização operadora escreve nele.

## Como repetir a CI do PostgreSQL

A CI define `PRESCRIPTA_DATABASE_URL` e `PRESCRIPTA_TEST_DATABASE_URL`, as duas em PostgreSQL. Só com a segunda, um teste
que depende do endereço padrão em SQLite passa aqui e reprova lá.

## Por onde começar a v1.5.0

1. Modelos de registro com versão congelada no documento final. Psicologia separa o prontuário, que a pessoa pode pedir,
   do registro documental restrito. A comparação e as fontes estão em
   [produtos parecidos](../../benchmark/saas-platform-landscape.md).
2. Regra de guarda configurável por tipo de registro. Os prazos mudam por profissão; não fixar 20 anos para tudo.
3. Agenda: recorrência com exceções e mudança de horário de verão. O fuso já existe por unidade.
4. Leitura de imagem (OCR) local, em processo separado, medida com laudos sintéticos.

## Pendências que dependem de alguém

| Tema | De quem depende |
| --- | --- |
| Exceção da `CVE-2026-146838`, até 2027-01-31 | Mantenedor. Não renovar sozinho |
| Provedor de IA real | Mantenedor, com credencial |
| Entrada por OIDC | Um provedor real para teste |
| Revisão das regras clínicas e dos dez nomes que diferem da DCB | Profissional de saúde |
| Prazos de guarda e papéis de controlador e operador | Assessoria jurídica |

## O que não fazer sozinho

Não usar dado real, não ligar cobrança ou envio, não contratar serviço pago, não criar regra clínica sem fonte e revisão,
não mudar a licença, não reescrever tag nem histórico e não abrir acesso da operação ao conteúdo das clínicas.
