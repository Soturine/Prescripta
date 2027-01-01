# CI e gates de release

Uma release só sai com a CI verde no mesmo SHA da `main`. Validação local é necessária, mas não basta. Tags são imutáveis.
Item sem teste ou evidência é declarado parcial, não implementado ou dependente de validação externa.

O workflow `pages.yml` publica o site estático de `site/` e a [demonstração no navegador](../product/browser-demo.md),
depois de validar arquivos e links e de abrir a demonstração em Chromium. Ele não recebe segredo nem publica
servidor. A CI testa a demonstração em Chromium, Firefox e WebKit no job `demo`.

O CI executa qualidade do repositório, backend em Ubuntu e Windows, frontend Linux, regressão visual
Chromium em Windows, PostgreSQL/Alembic, smoke controlado e um job final `release-readiness`. O backend
mede cobertura combinada e branches de `app` separadamente, com ratchets de 82% e 65%. Conversões
dimensionais também possuem teste baseado em propriedades com Hypothesis. O job PostgreSQL aplica, desfaz e
reaplica a migração, confere se os modelos batem com o esquema e roda a suíte inteira do backend, inclusive as disputas reais entre conexões. Backup e
restauração são ensaiados no workflow `qualification.yml`. O smoke só inicia quando todos os grupos
anteriores, inclusive visual e PostgreSQL, passam.

Vitest mede o frontend com gates de 81% statements, 69% branches, 75% functions e 84% lines. As únicas
exclusões são tipos, bootstrap trivial, testes, configuração e tokens puramente declarativos.
Playwright recria banco/seed por execução e cobre perfis, BOLA, dose, override, agenda, laudo em PDF, axe, falha/retry/vazio,
Research/RWE aggregate-first, attrition, pharmacy, desktop/mobile/tablet e reduced motion. Snapshots
Windows não são comparados a rasterização Linux.

O checker textual é Python puro. Links e assets possuem verificadores separados, e whitespace é
validado no commit com `git show --check`, adequado a um checkout limpo.

Para publicar, execute `scripts/release-preflight.ps1` ou `.sh` na `main` limpa. O script valida a
versão, executa os gates locais, envia o commit e espera o GitHub Actions referente ao mesmo SHA.
Falha ou timeout não autoriza tag. Smoke não é denominado E2E; cenários Playwright executam
login/logout/sessão expirada, navegação por capacidade, paciente/grants, checagem, protocolos,
override/revisão, auditoria, falhas e responsividade.

O workflow `security.yml` adiciona CodeQL, `pip-audit`, audit npm sem exceção high/critical ativa,
gitleaks, inspeção de install scripts e SBOM CycloneDX. O workflow `container.yml` executa smoke,
Trivy HIGH/CRITICAL e SBOM das imagens. A varredura de containers também roda toda
semana. Um artefato de evidência ausente falha o job, em vez de só avisar. Actions são fixadas por SHA. Esses gates não substituem
pentest, análise de licenças por advogado, validação clínica/epidemiológica ou revisão independente
de uma implantação.
