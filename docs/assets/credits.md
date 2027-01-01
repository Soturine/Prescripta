# Créditos de assets

## Em uso

- **Atkinson Hyperlegible Next**, de Braille Institute of America, The Atkinson Hyperlegible Next Project Authors.
  URL: https://github.com/googlefonts/atkinson-hyperlegible-next. Licença: SIL Open Font License 1.1, copiada
  em `frontend/public/licenses/atkinson-hyperlegible-next.txt` e distribuída com a aplicação. Motivo: separa
  0/O e 1/l/I, o que importa na leitura de doses e identificadores. Servida localmente, sem CDN.

- As capturas em `docs/assets/current/` saem da aplicação local com banco temporário, dados sintéticos e IA externa
  desligada, pelo script `scripts/capture-current-assets.mjs`. Os laudos que aparecem nelas são fictícios e gerados
  pelo próprio script.
- O logotipo em `docs/assets/readme/` junta o ícone `heart-pulse`, da Lucide (licença ISC,
  https://lucide.dev/license), o mesmo do menu do sistema, com o nome escrito em Atkinson Hyperlegible Next.
  Os recortes da mesma pasta vêm das capturas acima, por `scripts/build-readme-assets.mjs`.
- O site em `site/` usa essas mesmas capturas e a mesma fonte tipográfica, com a licença copiada em
  `site/fonts/OFL.txt`.

## Política

Quando imagens, ilustrações ou ícones externos forem usados, registrar:

- nome do recurso;
- autor ou organização;
- URL;
- licença;
- motivo do uso.
