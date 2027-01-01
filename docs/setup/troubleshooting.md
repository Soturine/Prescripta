# Solução de problemas

Comece por `scripts/prescripta.ps1 check` (ou `./scripts/prescripta.sh check`): ele diz o que falta.

## Python, Node ou npm não encontrados

- confirme `python --version`, `node --version` e `npm --version`;
- o backend requer Python 3.12+; o frontend declara Node.js 24+ e npm 11.18.0;
- a CI de referência usa Python 3.12 e Node.js 26;
- o aviso `EBADENGINE` sobre `jsdom` aparece em Node.js abaixo de 24.15. Ele só afeta os testes de
  componente; atualizar o Node resolve;
- no Windows, reabra o terminal depois de instalar ou alterar o `PATH`.

## Instalação frontend falha

Para reproduzir o lockfile, execute:

```powershell
cd frontend
npm ci
```

Não apague nem regenere o lockfile para contornar um erro. Confira a versão do Node e a mensagem do
instalador.

## Porta ocupada

- desenvolvimento local: frontend `5173`, backend `8000`;
- Compose: frontend `8080`, backend `8000`.

Passe outras portas ao script local quando necessário:

```powershell
.\scripts\prescripta.ps1 start --backend-port 8010 --frontend-port 5174
```

No Compose, defina `PRESCRIPTA_BACKEND_PORT` e `PRESCRIPTA_FRONTEND_PORT` no `.env` e reconstrua com
`docker compose up --build`. O CORS, a CSP e o endereço da API acompanham as portas.

## Docker daemon parado ou stack não saudável

```bash
docker version
docker compose ps
docker compose logs backend
docker compose logs migrate
```

Abra Docker Desktop ou inicie o daemon antes de repetir `docker compose up --build`. PostgreSQL não
publica porta no host; o backend depende do término bem-sucedido do serviço `migrate`.

## "O banco é de outra versão"

O SQLite local não é convertido. O arquivo fica como estava, e a API não inicia. Recrie os dados fictícios:

```bash
python scripts/prescripta.py reset-demo
```

## Banco ou migração falha

No Compose, consulte `docker compose logs migrate` e execute a migração de novo:

```bash
docker compose run --rm migrate
```

Para descartar somente os dados demonstrativos do Compose, use `docker compose down --volumes`. Para
SQLite local, use `scripts/prescripta.ps1 reset-demo`; esse comando não altera o volume PostgreSQL.

## Health ou frontend não alcança a API

- local: <http://127.0.0.1:8000/api/health> e `VITE_API_URL=http://127.0.0.1:8000/api`;
- Compose: <http://localhost:8000/api/health> e frontend em <http://localhost:8080>;
- confira `PRESCRIPTA_CORS_ORIGINS` quando mudar portas;
- valide `.env` contra `.env.example` sem publicar seu conteúdo.

## Login demo falha

- confirme `PRESCRIPTA_AUTO_SEED=true` no ambiente local;
- use somente uma conta da [tabela pública de perfis demo](../../README.md#perfis-demonstrativos);
- no SQLite local, execute `scripts/prescripta.ps1 reset-demo` para recriar o seed;
- no Compose, recrie o volume apenas se puder perder todos os dados demonstrativos.

## IA externa indisponível

IA externa não é requisito para a demo. Mantenha `PRESCRIPTA_AI_ENABLE_EXTERNAL_CALLS=false` e use o
fallback determinístico. Apenas admin pode configurar, testar ou ativar provider/modelo; nunca coloque
API key em documentação, log ou `localStorage`.

## Playwright, Chromium ou ffmpeg ausentes

Esses componentes são necessários para E2E/captura, não para uso normal do produto. Instale o browser
do Playwright no frontend com `npx playwright install chromium`. Instale `ffmpeg` somente se for gerar
as imagens por `scripts/capture-current-assets.mjs`.

## PDF com caracteres estranhos

Os acentos do português saem corretos. Um caractere fora do conjunto Windows-1252 é
trocado por um substituto. Se o texto extraído sair errado, abra uma issue com um exemplo fictício.

## Laudo em PDF não gera itens

- página digitalizada precisa ser lida a pedido, no botão **Ler páginas digitalizadas**;
- se o botão não aparece, faltam os dados de idioma: rode `python -m app.cli.ocr_data` na pasta `backend`;
- PDF protegido por senha, corrompido ou acima do limite é recusado com o motivo;
- cole o texto do laudo como alternativa.

## Perdi o celular do segundo fator

Use um dos códigos de recuperação na tela de login. Sem código, um administrador escolhe **Redefinir
segundo fator** em **Acessos e perfis**; isso encerra todas as sessões da conta e fica na auditoria.

## Protocolos não executam

- perfis de auditoria podem consultar, mas não registrar execução;
- preencha os campos obrigatórios e confirme a capacidade da sessão;
- protocolos são demonstrativos e sempre exigem decisão humana.
