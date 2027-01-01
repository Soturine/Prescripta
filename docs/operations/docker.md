# Docker e Compose

Docker complementa o desenvolvimento nativo. O stack é uma demonstração local reproduzível, não um
deployment hospitalar validado.

## Quick start

```bash
git clone https://github.com/Soturine/Prescripta.git
cd Prescripta
docker compose up --build
```

O arquivo `.env` é opcional. As portas são publicadas só em `127.0.0.1`; mude com
`PRESCRIPTA_BIND_ADDRESS` apenas em uma rede controlada, porque as contas demonstrativas são públicas.

Abra o frontend em <http://localhost:8080>, a API em <http://localhost:8000/api/health> e a
documentação da API em <http://localhost:8000/docs>. PostgreSQL não publica porta no host.

O serviço `migrate` executa `python -m app.cli.database` uma vez antes do backend: aplica a migração
como dono do banco e cria o usuário `prescripta_app`, com que o backend se conecta. A senha dele vem de
`PRESCRIPTA_RUNTIME_DATABASE_PASSWORD`; sem ela, vale a de `PRESCRIPTA_POSTGRES_PASSWORD`. Réplicas da aplicação
não executam migração ao mesmo tempo. O backend cria somente dados fictícios quando
`PRESCRIPTA_AUTO_SEED=true`; IA externa permanece desligada. `PRESCRIPTA_DEMO_LOCALE` (`pt-BR`, `en-US` ou `es-ES`)
escolhe o idioma desses dados na primeira carga.

## Operação

```bash
docker compose ps
docker compose logs -f backend
docker compose run --rm migrate
docker compose down
docker compose down --volumes
```

O último comando remove o volume local e todos os dados demonstrativos do Compose. Para preservar o
banco entre reinícios, use apenas `docker compose down`.

## Segurança e runtime

- imagens oficiais possuem versão e digest OCI fixos;
- backend e frontend usam usuário sem privilégios, filesystem somente leitura, `/tmp` temporário,
  `cap_drop: ALL` e `no-new-privileges`;
- frontend contém apenas o build estático e Nginx, com SPA fallback, compressão e headers;
- o backend não é dono das tabelas, então as políticas de linha valem para ele. `/api/readiness` mostra
  `row_security: active`;
- secrets não entram na imagem; `.env` é ignorado e deve conter apenas valores locais nesta demo;
- `/health` diz que o processo está vivo; `/ready` exige banco no ar e esquema na versão da API e responde
  `503` quando falta algo. Nenhum dos dois depende de provedor de IA.

O estágio Node usa cache BuildKit em `/root/.npm`, `--prefer-offline` e retries limitados para não
baixar novamente a mesma árvore em builds subsequentes. A instalação continua sendo `npm ci` sobre o
lockfile, com integrity e inventário de install scripts validados antes da execução; cache não muda a
versão resolvida nem autoriza fallback para pacote diferente.

O perfil padrão não baixa modelo local. Ollama continua uma integração opcional externa ao Compose;
nenhum modelo é incorporado à imagem ou baixado no CI.

Para HTTPS, segredos próprios e imagem sem a parte de pesquisa, veja [formas de instalar](deployment.md).

## Smoke e troubleshooting

`bash scripts/container-smoke.sh` valida Compose, builds, PostgreSQL, migration, prontidão, queda e
retorno do banco, arquivos citados pelo `index.html`, CSP e CORS nas portas publicadas, restart e
usuários non-root. Ele não repete pytest, Vitest ou Playwright.

O workflow `Container` executa esse smoke, examina as duas imagens com Trivy e publica relatórios e
SBOMs CycloneDX das imagens. Achados HIGH ou CRITICAL falham o gate depois que ambos os relatórios
foram preservados. O workflow `Release Provenance` gera os SBOMs de dependências reproduzíveis e
publica atestações associadas aos manifests travados.

Se a porta estiver ocupada, altere `PRESCRIPTA_FRONTEND_PORT` ou `PRESCRIPTA_BACKEND_PORT` e
reconstrua as imagens; CORS, CSP e endereço da API acompanham. Em falha
de banco, consulte `docker compose logs postgres migrate`. Uma falha de migration bloqueia o backend;
ela nunca é ignorada para deixar o container aparentemente saudável.
