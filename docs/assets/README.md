# Assets de documentação

## Política de diretórios

- `docs/assets/current/` é a vitrine do `main`: 43 imagens, um GIF, um vídeo MP4, legendas em português,
  inglês e espanhol e `manifest.json`.
- `docs/assets/readme/` guarda o logotipo, os recortes e o GIF curto dos READMEs, com `manifest.json` próprio.

As imagens de cada versão publicada ficam na tag dela. O README usa somente `readme/` e `current/`.

## Recaptura da vitrine corrente

Pré-requisitos exclusivos da geração visual: dependências backend/frontend, Chromium do Playwright e
`ffmpeg`. Eles não são necessários para uma pessoa que apenas executa a aplicação pelo Compose.

Na raiz do repositório:

```powershell
node scripts/capture-current-assets.mjs
python scripts/check_assets.py
```

Depois de recapturar, refaça os arquivos do README com `node scripts/build-readme-assets.mjs`. Ele só recorta
o que está em `current/`, para o texto continuar legível em um celular.

O capturador inicia a aplicação real com banco temporário e seed sintético, aguarda readiness,
autentica por cookie HttpOnly e captura as telas principais em português, uma em inglês, uma em espanhol, duas no tema
escuro e duas no celular. O vídeo grava uma interação real no navegador, do login à prescrição
bloqueada, e dele saem o GIF, a capa e as legendas. Leva cerca de três minutos. Ele recusa erros inesperados do navegador; o `401` anônimo inicial de `/api/auth/me`
é a exceção esperada durante o bootstrap do login.

## Manifesto e revisão

`current/manifest.json` registra versão, SHA-256, dimensões e tamanho de cada arquivo. Antes do commit:

1. confirme ausência de loading, modal/toast acidental, clipping, erro ou segredo;
2. confirme que todos os dados são fictícios e que PT-BR, EN-US e mobile são legíveis;
3. execute `python scripts/check_assets.py`;
4. atualize a contagem de imagens acima, se ela mudou.

Créditos e licenças ficam em [credits.md](credits.md).
