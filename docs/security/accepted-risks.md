# Riscos temporariamente aceitos

Os gates de Python, npm e imagens falham diante de vulnerabilidade HIGH/CRITICAL. Há **uma exceção
ativa** em `.trivyignore.yaml` (revisão de 2026-12-30).

### Aceito até 2027-01-31: CVE-2026-146838 (glibc)

- Decisão: aceite explícito do mantenedor em 2026-12-30, só para o PURL
  `pkg:deb/debian/libc6@2.41-12%2Bdeb13u6?arch=amd64&distro=debian-13.8`. Outra versão do pacote, outro
  pacote ou outra CVE continuam reprovando o gate.

- Componente: `libc6 2.41-12+deb13u6`, na base distroless Debian 13 do backend. É o único achado
  HIGH/CRITICAL restante nas duas imagens.
- Defeito: estouro de buffer em `wcrtomb`/`wcsrtombs` quando o locale usa a codificação CP1255, que o
  advisory associa apenas a `yi_US`. Vetor local, complexidade alta (CVSS 7.4, Red Hat).
- Situação: corrigido em Debian forky/sid; no trixie está como `no-dsa` (minor issue), sem pacote.
- Mitigação aplicada: a imagem não define locale e os módulos `CP1255.so` e `CP1258.so`, os únicos que
  chegam ao código vulnerável, foram removidos. O smoke de containers confirma que abri-los falha.
- Alternativas testadas em 2026-12-30: a base Wolfi passa no Trivy, mas traz a glibc 2.44, que o
  [advisory](https://sourceware.org/git/?p=glibc.git;a=blob_plain;f=advisories/GLIBC-SA-2026-0036;hb=HEAD)
  lista como afetada; o verde seria falso. Alpine não usa glibc, mas o scikit-learn 1.10.0 não tem pacote
  pronto para musl e precisaria ser compilado a cada build (8 minutos medidos).
- Aceito não significa corrigido: o pacote continua vulnerável. Sem a exceção, o Trivy acusa 1 achado HIGH.
- Fim do prazo: em 2027-01-31 a exceção deixa de valer, e a varredura semanal do Container volta a falhar se o
  pacote ainda estiver na imagem. Não há renovação automática; prorrogar exige nova decisão do mantenedor.
- Remover antes disso assim que a base distroless trouxer a glibc corrigida.

### Encerrado: CVE-2026-85091 e CVE-2026-76844 (zlib)

As exceções **venceram em 2026-11-22** e foram removidas em 2026-12-30, não renovadas. A base
distroless atual já não apresenta os dois achados no Trivy. No mesmo ciclo o frontend passou a usar
`nginx:1.30.9-alpine-slim` com versões mínimas de busybox e OpenSSL (29 achados → 0).

### Encerrado: CVE-2026-14456 (OpenSSL QUIC listener)

Encerrado em 2026-11-08. A exceção havia **expirado em 2026-09-07** sem revisão, e o gate do Container
falhava desde então. Debian publicou a correção (`openssl 3.5.7-1~deb13u2`, DSA-6465-1); a base
runtime foi movida para o digest `sha256:08476c244888…`, que contém `libssl3t64 3.5.7-1~deb13u3`, e
a exceção foi removida. Verificação local: Trivy HIGH/CRITICAL sem a exceção → 0 achados de OpenSSL.
A base frontend foi movida de `nginx:1.30.4-alpine` (34 HIGH/CRITICAL corrigíveis, incluindo
OpenSSL, curl, expat e brotli) para `nginx:1.30.6-alpine` (0).

Histórico — reconsulta independente em 2026-08-24: o advisory oficial do OpenSSL classifica o problema como
`Low`, restrito ao listener QUIC server em OpenSSL 3.5+, e informa correção futura em 3.5.8. O
tracker oficial do Debian ainda marca `3.5.6-1~deb13u2` como vulnerável e adiado por severidade menor.
Portanto, ignorado não significa corrigido; o PURL exato e a expiração continuam obrigatórios.
Fontes: <https://openssl-library.org/news/secadv/20260813.txt> e
<https://security-tracker.debian.org/tracker/CVE-2026-14456>.

## Riscos residuais conhecidos da v0.8.9

| Área | Risco residual | Controle e condição de revisão |
| --- | --- | --- |
| containers | digest fixo não garante que uma base nunca tenha sido comprometida | imagens oficiais, Trivy e SBOM; reconstruir ao surgir advisory ou nova base revisada |
| Docker local | quem controla daemon/host controla containers | socket não montado, non-root e least privilege; produção requer hardening do host externo ao repo |
| install scripts | `fsevents`, opcional e só no macOS, executa código de pacote | policy exata por path/versão, integrity e revisão bloqueante em qualquer delta |
| localização | tradução pode gerar ambiguidade clínica | códigos/unidades/canônicos preservados e testes PT/EN; validação linguística profissional antes de uso real |
| assets | conteúdo externo pode rastrear usuário ou ter licença incompatível | somente assets locais com manifesto/atribuição e CSP fechada; revisar cada inclusão |
| assinatura Git | tag anotada pode não ser assinada se não houver chave configurada | registrar honestamente o tipo; provenance e SBOM attestations complementam, sem fingir assinatura |

Esses itens não autorizam uso clínico. Uma vulnerabilidade HIGH/CRITICAL nova, um delta no inventário de scripts ou um finding de segredo não entra automaticamente nesta lista.

## Risco encerrado: React Router RSC CSRF

- Advisory: `GHSA-qwww-vcr4-c8h2`.
- Encerramento: 8 de agosto de 2026.
- Versão instalada: `react-router` e `react-router-dom` 7.18.2.
- Resultado: a exceção temporária foi removida; autenticação, navegação, redirects, access denied, Vitest e E2E permanecem gates obrigatórios.
- Condição de reabertura: novo advisory que inclua 7.18.2 ou regressão na linha instalada.
