# Assets de documentação

## Pastas

- `docs/assets/current/` é a vitrine do `main`. Tem uma pasta por idioma da interface (`pt-BR`, `en-US` e `es-ES`),
  com as mesmas 46 cenas em cada uma: 138 imagens WebP e um `manifest.json`.
- `docs/assets/readme/` guarda o logotipo e, por idioma, os três recortes usados nos READMEs (`blocked`,
  `missing-data` e `document-review`), a miniatura do vídeo e a animação. Tem `manifest.json` próprio.
- `docs/assets/video/` tem, por idioma, pôster, legendas e transcrição do vídeo narrado, e a ficha com duração, volume e código de
  verificação de cada arquivo. Os MP4 ficam na [release de mídia](https://github.com/Soturine/Prescripta/releases/tag/media-2.1.0).

As imagens de cada versão publicada ficam na tag dela. Vídeo, miniatura e animação saem do programa em [media/](../../media/README.md).

## Como refazer

Só quem refaz as imagens precisa do que está aqui. Para usar a aplicação, basta o Compose.

Instale antes:

- as dependências do backend e do frontend;
- o Chromium do Playwright: `npx playwright install chromium`, na pasta `frontend`;
- o `ffmpeg`, no `PATH`;
- os dados de idioma da leitura de imagem: `python -m app.cli.ocr_data`, na pasta `backend`.

Na raiz do repositório:

```powershell
node scripts/capture-current-assets.mjs
node scripts/build-readme-assets.mjs
python scripts/check_assets.py
```

O primeiro comando refaz a vitrine inteira e leva cerca de três minutos. Ele usa o Python de `.venv`; para usar outro,
informe o caminho em `PRESCRIPTA_PYTHON`. O segundo recorta as imagens do README a partir da vitrine. O terceiro confere
nomes, idiomas, dimensões, tamanhos e códigos de verificação.

## Como a captura funciona

- Cada idioma tem banco temporário, servidor e navegador próprios. Os três correm ao mesmo tempo.
- Os dados são os fictícios do seed. Nenhuma chamada de IA nem mensagem sai do computador.
- O relógio do navegador fica às 10h10 de São Paulo, e a agenda do dia é montada em volta das 10h. Assim a agenda
  parece um dia comum de clínica, a qualquer hora em que o script rode.
- Os rótulos procurados na tela vêm dos catálogos em `frontend/src/i18n/locales`. Mudar uma tradução não quebra o script.
- Um erro inesperado do navegador interrompe a captura. A vitrine antiga só é trocada quando os três idiomas terminam.

O computador usa janela de 1440x1000 em escala 1,5; o tablet, 820x1180 em 1,5; o celular, 390x844 em 2.

## Manifesto

`current/manifest.json` registra a versão e, para cada imagem, o idioma, a janela, a escala, o tema, o papel da conta,
a rota, o SHA-256, as dimensões e o tamanho. O papel é `null` antes da entrada no sistema.

Limites: 400 KB por imagem e 14 MB na vitrine.

## Antes do commit

1. Abra todas as imagens, nos três idiomas.
2. Recuse tela carregando, aviso que apareceu por acaso, texto cortado, código interno ou rótulo sem tradução.
3. Confirme que todos os dados são fictícios.
4. Execute `python scripts/check_assets.py`.

Parte do texto fica em português em todos os idiomas: as explicações das regras, os protocolos e os relatórios, e a
própria tela avisa. Os dados do seed saem no idioma de cada captura.

Créditos e licenças ficam em [credits.md](credits.md).
