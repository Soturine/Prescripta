# Jornada inicial de uso

## Objetivo

Validar a demonstração com dados sintéticos e reconhecer a separação entre regras determinísticas, revisão humana e IA opcional.

## Opção A — Docker

1. Execute `docker compose up --build`.
2. Aguarde PostgreSQL, migração, backend e frontend ficarem saudáveis.
3. Abra `http://localhost:8080`.

## Opção B — desenvolvimento nativo

1. Execute `scripts/prescripta.ps1 setup` ou `scripts/prescripta.sh setup`.
2. Execute `scripts/prescripta.ps1 start --open` ou `scripts/prescripta.sh start --open`.
3. Se o navegador não abrir, vá para `http://127.0.0.1:5173`.

## Percurso de produto

1. Entre com uma conta demonstrativa fornecida pelo seed local.
2. Escolha PT-BR ou EN-US e confirme os destinos permitidos no dashboard.
3. Abra um paciente sintético, anexe um laudo fictício em PDF ou texto e aceite só os itens corretos.
4. Execute uma checagem e diferencie risco, cobertura, dados ausentes, fontes e explicação opcional.
5. Entre como recepção, marque um horário e registre a chegada. Confirme que o prontuário não abre.
6. Entre como médico, inicie o atendimento e veja o acesso temporário ao prontuário.
7. Revise uma intervenção farmacêutica e uma importação item a item.
8. Explore evidências, um estudo sintético, attrition e proveniência.
9. Consulte o evento correspondente em Auditoria.

O [guia do usuário](../user-guide/README.md) detalha cada rota, permissão, dado persistido e limitação.

## Resultado esperado e limites

Ao final, deve estar claro que IA não decide risco, que uma proposta não é uma decisão e que um resultado RWE demonstrativo não constitui evidência clínica. Não use dados sensíveis reais nem credenciais de produção.
