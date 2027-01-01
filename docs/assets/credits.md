# Créditos de Assets

## v1.9.0

Mesmas fontes, ícones e script da v1.8.0. As capturas de `docs/assets/current/` e `docs/assets/v1.9.0/` foram
refeitas com esta versão e ganharam duas telas: ida rápida a um paciente e avisos a outro sistema.

## v1.8.0

Mesmas fontes, ícones e script da v1.7.0. As capturas de `docs/assets/current/` e `docs/assets/v1.8.0/` foram
refeitas com esta versão.

## v1.7.0

Mesmas fontes, ícones e script da v1.6.0. As capturas de `docs/assets/current/` e `docs/assets/v1.7.0/` foram
refeitas com esta versão e ganharam quatro telas: cobrança, relatório do financeiro, estoque e assinatura.

## v1.6.0

Mesmas fontes, ícones e script da v1.5.0. As capturas de `docs/assets/current/` e `docs/assets/v1.6.0/` foram
refeitas com esta versão e ganharam três telas: acessos ao portal, liberação de um registro e o portal no telefone.

## v1.5.0

Mesmas fontes, ícones e script da v1.4.0. As capturas de `docs/assets/current/` e `docs/assets/v1.5.0/` foram
refeitas com esta versão e ganharam três telas: registro assinado, modelos de registro e revisão de página digitalizada.

## v1.4.0

Mesmas fontes, ícones e script da v1.3.1. As capturas de `docs/assets/current/` e `docs/assets/v1.4.0/` foram
refeitas com esta versão e ganharam três telas: plataforma, organização e troca de organização.

## v1.3.1

Mesmas fontes, ícones e script da v1.3.0. As capturas de `docs/assets/current/` e `docs/assets/v1.3.1/` foram
refeitas com esta versão.

## v1.3.0

Mesmas fontes, ícones e script da v1.2.1. As capturas de `docs/assets/current/` e `docs/assets/v1.3.0/` foram
refeitas com esta versão.

## v1.2.1

Mesmas fontes, ícones e script da v1.2.0. As capturas de `docs/assets/current/` e `docs/assets/v1.2.1/` foram
refeitas com a interface desta versão.

## v1.2.0

- **Atkinson Hyperlegible Next**, de Braille Institute of America, The Atkinson Hyperlegible Next Project Authors.
  URL: https://github.com/googlefonts/atkinson-hyperlegible-next. Licença: SIL Open Font License 1.1, copiada
  em `frontend/public/licenses/atkinson-hyperlegible-next.txt` e distribuída com a aplicação. Motivo: separa
  0/O e 1/l/I, o que importa na leitura de doses e identificadores. Servida localmente, sem CDN.

- As 26 capturas, o GIF, o vídeo e as legendas em `docs/assets/v1.2.0/` saem da
  aplicação local com banco temporário, dados sintéticos e IA externa desligada, pelo script
  `scripts/capture-current-assets.mjs`. O laudo do vídeo é gerado pelo próprio script.
- O logotipo em `docs/assets/readme/` junta o ícone `heart-pulse`, da Lucide (licença ISC,
  https://lucide.dev/license), o mesmo do menu do sistema, com o nome escrito em Atkinson Hyperlegible Next.
  Os recortes e o GIF da mesma pasta vêm das capturas acima, por `scripts/build-readme-assets.mjs`.
- O site em `site/` usa essas mesmas capturas e a mesma fonte tipográfica, com a licença copiada em
  `site/fonts/OFL.txt`.

## v0.9.0

As duas capturas em `docs/assets/v0.9.0/` foram geradas da aplicação local com fixture exclusivamente
sintética pelo script `scripts/capture-v090-research-assets.mjs`; não contêm dados de pacientes reais.

## v0.8.9

As 10 capturas e o GIF em `docs/assets/current/` foram gerados sobre a aplicação v0.8.9 com banco
temporário, dados sintéticos e IA externa desativada. O roteiro reproduzível é
`scripts/capture-current-assets.mjs`; `manifest.json` registra hash, dimensões e bytes. A amostra
EN-US usa a mesma sessão e os mesmos dados do dashboard PT-BR. Não foram usados assets externos,
hotlinks ou imagens geradas por terceiros nesta versão; os ícones Lucide já constam da árvore de
dependências e sua licença é verificada pelo gate de licenças.

## v0.8.6

As 25 capturas e cinco GIFs em `docs/assets/v0.8.6/` foram gerados novamente sobre a aplicação
rodando com banco temporário, dados demo e chamadas externas de IA desativadas. O roteiro
reprodutível é `scripts/capture-v086-assets.mjs`. Não foram usados recursos externos.

## v0.8.5

Os 18 screenshots e quatro GIFs em `docs/assets/v0.8.5/` são capturas reais da aplicação executada
localmente com banco temporário e dados fictícios. O roteiro reprodutível está em
`scripts/capture-v085-assets.mjs`. Nenhuma imagem externa foi usada nesta versão.

## v0.8.3

Os screenshots e GIFs em `docs/assets/v0.8.3/` foram capturados da aplicacao
Prescripta rodando localmente com dados demonstrativos artificiais.

Não foram usados assets externos na UI ou na documentação da v0.8.3.

## v0.8.2

Os screenshots e GIFs em `docs/assets/v0.8.2/` foram capturados da aplicação
Prescripta rodando localmente com dados demonstrativos artificiais.

Não foram usados assets externos na UI ou na documentação da v0.8.2.

## Política

Quando imagens, ilustrações ou ícones externos forem usados, registrar:

- nome do recurso;
- autor ou organização;
- URL;
- licença;
- motivo do uso.
