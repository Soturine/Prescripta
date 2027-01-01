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
- Situação: corrigido em Debian forky/sid; no trixie está como `no-dsa` (minor issue), sem pacote. Conferido de novo em
  2027-01-01: nada mudou, e as imagens base são as mesmas. A correção está marcada para uma versão pontual do Debian 13,
  e as próximas são em 16 de janeiro e 13 de março de 2027.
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

## Riscos residuais conhecidos

| Área | Risco residual | Controle e condição de revisão |
| --- | --- | --- |
| containers | digest fixo não garante que uma base nunca tenha sido comprometida | imagens oficiais, Trivy e SBOM; reconstruir ao surgir advisory ou nova base revisada |
| Docker local | quem controla daemon/host controla containers | socket não montado, non-root e least privilege; produção requer hardening do host externo ao repo |
| install scripts | `fsevents`, opcional e só no macOS, executa código de pacote | policy exata por path/versão, integrity e revisão bloqueante em qualquer delta |
| localização | tradução pode gerar ambiguidade clínica | códigos/unidades/canônicos preservados e testes entre os idiomas; validação linguística profissional antes de uso real |
| assets | conteúdo externo pode rastrear usuário ou ter licença incompatível | somente assets locais com manifesto/atribuição e CSP fechada; revisar cada inclusão |
| assinatura Git | tag anotada pode não ser assinada se não houver chave configurada | registrar honestamente o tipo; provenance e SBOM attestations complementam, sem fingir assinatura |

Esses itens não autorizam uso clínico. Uma vulnerabilidade HIGH/CRITICAL nova, um delta no inventário de scripts ou um finding de segredo não entra automaticamente nesta lista.
