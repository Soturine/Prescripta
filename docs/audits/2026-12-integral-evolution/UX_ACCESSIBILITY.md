# Experiência e acessibilidade

## O que foi verificado em navegador

`profile-accessibility.spec.ts` entra com cada um dos nove perfis e abre todas as páginas do menu, duas
vezes: português, tema claro, 1440 px; e inglês, tema escuro, 320 px. A segunda também abre as abas de
cada página. Largura de 320 px equivale a uma tela de 1280 px com zoom de 400% (WCAG 1.4.10).

Em cada página: axe completo sem violação séria ou crítica, um único título principal, uma única região
principal, ordem de títulos, nenhuma resposta 403 e nenhuma rolagem horizontal da página.

Os demais testes cobrem teclado na agenda, menu lateral no celular e no tablet, redução de movimento e
comparação visual das telas principais. O site público passa pelas mesmas regras em dois idiomas, dois
temas e três larguras, inclusive sem JavaScript.

## O que a varredura encontrou

| Problema | Correção |
| --- | --- |
| Cabeçalho 28 px mais largo que a tela a 320 px, em quase todas as páginas | Seletor de idioma encolhe em telas estreitas |
| Painel, usuários e pesquisa alargados por textos longos | Colunas únicas passam a respeitar a largura disponível |
| Perfil de segurança do paciente recebia 403 na comparação de grupos | A área só aparece para quem pode ler análises |

## Decisões de texto e desenho

- Frases curtas, com o nome que a pessoa usa. Códigos internos não aparecem na tela.
- Resultado favorável nunca é mostrado quando algo não foi avaliado.
- Cor nunca é o único sinal: todo estado tem texto e padrão próprio.
- Horários aparecem no fuso da unidade, não no do computador.

## Não executado

- Leitor de tela real (NVDA, JAWS ou VoiceOver). As verificações acima são condição necessária, não prova
  de uso.
- Teste com pessoas. As telas não foram avaliadas por profissionais de saúde.
- Navegadores além do Chromium.
