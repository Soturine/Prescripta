# Vídeos narrados do Prescripta

Gera vídeos em 1920x1080 a partir da demonstração real do navegador, com narração local e um tempo próprio para cada idioma.

## Preparar

Precisa de Node 22+, Python 3.12 e FFmpeg 7+ no PATH. Tudo o mais fica nesta pasta (cerca de 5 GB).

```
npm ci
node setup.mjs            # Python, navegador e modelos, conferidos por sha256
```

Com a demonstração montada no repositório (`node scripts/build_demo.mjs`), `node media.mjs app` traz a cópia para `app/`. Faça isso
e recapture sempre que a versão mudar.

Os roteiros são `tour` (o vídeo do site e dos READMEs) e `story` (a animação curta do README). Os textos do `tour` ficam em
`storyboards/tour.py`, com os três idiomas lado a lado, e os números medidos, em `storyboards/numbers.json`. Depois de editar, rode
`python storyboards/tour.py` para refazer `tour.json`.

## Comandos

```
node media.mjs voice    tour                      # fala e tempo de cada palavra; só refaz linha que mudou
node media.mjs capture  tour                      # grava os clipes da demonstração em cada idioma
node media.mjs render   tour                      # MP4 sem legenda na imagem, legendas, capítulos, pôster, manifesto
node media.mjs render   tour --captioned         # segunda versão, com a legenda desenhada
node media.mjs captions tour                      # só os textos: VTT, SRT, capítulos e transcrição
node media.mjs validate tour                      # confere tudo e monta a folha de quadros
node media.mjs gif      story                     # GIF a partir do vídeo com legenda na imagem
node media.mjs publish  tour                      # leva pôster, legendas, transcrição, miniatura e ficha para docs/assets
node media.mjs all      tour --locale en-US      # do começo ao fim, um idioma
```

Os arquivos saem em `out/<roteiro>/`. O MP4 não entra no Git: vai para a release `media-2.1.0`, e o site o copia ao ser montado,
conferindo o sha256 de `docs/assets/video/manifest.json`. `MEDIA_THREADS` (padrão 4) limita o FFmpeg e `MEDIA_PAGES` (padrão 2), as páginas que
desenham quadros.

## Como funciona

1. `storyboards/<id>.json` é a única fonte: cenas, falas, textos na tela e ações.
2. `voice` fala cada linha e mede a duração. `capture` executa `clips/<nome>.mjs` no navegador e guarda estados da tela em 3x,
   mais uma trilha com cursor, cliques e áreas nomeadas. Nada é filmado em tempo real.
3. `pipeline/timeline.mjs` junta os dois. A linha dura o maior entre a fala e as ações dela.
4. `pipeline/compose/` desenha o instante `t`; `render` percorre os quadros, pula os repetidos e manda ao FFmpeg.

## O que a validação confere

Codec, tamanho, duração e capítulos pelo ffprobe; volume e pico; legendas largas, rápidas, sobrepostas ou diferentes do texto;
palavras ouvidas por um reconhecedor de fala, comparadas com o roteiro; silêncios longos. Ela também monta uma folha com 40 quadros,
que uma pessoa precisa olhar. Nada disso substitui assistir ao vídeo com alguém que fale o idioma.

## Acrescentar uma cena

Cartão:

```json
{ "id": "fim", "card": "close", "chapter": {…}, "text": { "pt-BR": { "headline": "…", "url": "…", "note": "…" } }, "lines": [ … ] }
```

Cena da aplicação: escreva `clips/<nome>.mjs` e cite-o na cena.

```js
export default async function agenda(rec, page, locale) {
  await rec.step("open");                          // nome que o roteiro usa
  await rec.click(page.locator('aside a[href="#/schedule"]'));
  await rec.region("day", page.locator("h1"));     // área para aproximar ou destacar, medida na tela atual
}
```

O gravador tem `click`, `move`, `type`, `choose` (lista), `scrollTo`, `still`, `wait` e `region`. Prefira seletores que não dependem do idioma
(`name`, `href`, e-mail da conta). Cada clipe começa na tela de entrada.

```json
{ "id": "agenda", "clip": "agenda", "chapter": {…},
  "lines": [ { "say": { "pt-BR": "…", "en-US": "…", "es-ES": "…" },
               "beats": [ { "play": "open", "speed": 1.2 }, { "at": 0.5, "zoom": "day", "spotlight": "day" } ] } ] }
```

- `play` toca um passo; passos seguidos entram em fila. `speed` acelera.
- `at` é a fração da fala em que a ação começa. `null` em `zoom` ou `spotlight` desfaz.
- `show` diz quantos itens de um cartão já apareceram.
- Uma cena pode ter `points`, a lista ao lado da tela. O clipe do portal usa uma janela de telefone: `export const viewport = { width, height }`.
- `beats` também aceita um valor por idioma. `after` na linha ou na cena muda a pausa seguinte, em segundos.

## Pronúncia

`pipeline/pronunciation.json` vale para todos os roteiros; `"pronunciation": { "pt-BR": { … } }` numa linha vale só para ela. A forma é uma
regrafia (`"FHIR": "fáier"`) ou IPA entre barras (`"dipyrone": "/dˈIpəɹˌOn/"`, com os símbolos do Kokoro). A legenda mostra sempre o texto
original. `.venv/Scripts/python pipeline/py/bench.py --overrides` compara o resultado (`node setup.mjs --bench` baixa as outras vozes).

## Licenças

| Item | Licença |
| --- | --- |
| Voz: Kokoro-82M v1.0 (`pf_dora`, `af_heart`, `ef_dora`) | Apache-2.0, https://huggingface.co/hexgrad/Kokoro-82M |
| kokoro-onnx, faster-whisper | MIT |
| misaki, Playwright | Apache-2.0 |
| espeak-ng, phonemizer, FFmpeg | GPL; são ferramentas locais e não entram no vídeo |
| Atkinson Hyperlegible Next | SIL OFL 1.1, `assets/OFL.txt` |
| Ícone do logotipo | Lucide `heart-pulse`, ISC |
