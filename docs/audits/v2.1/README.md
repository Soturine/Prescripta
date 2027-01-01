# Da v2.0.1 à v2.1.0: pedido, prova e estado

A v2.0.1 corrige o que a v2.0.0 escondia de quem usa. A v2.1.0 completa a operação de uma clínica na plataforma e a
apresentação do projeto.

| Documento | Para quê |
| --- | --- |
| [Achados](FINDINGS.md) | Cada defeito confirmado, com origem, gravidade, correção e teste |
| [Uso das ferramentas](DOGFOOD.md) | O que as ferramentas do dono rodaram, acharam e não executaram |
| [Ponto de retomada](HANDOFF.md) | O que mudou no funcionamento e o que espera decisão |
| [Prontidão operacional](../../benchmark/operational-readiness-2027-01.md) | O que outros produtos e projetos mostram, e o que foi decidido |
| [Evolução até a v2.0.0](../saas-evolution/README.md) | O registro anterior |

## Estados usados

- **Verificado**: funciona e há uma prova repetível.
- **Parcial**: uma parte funciona, e a linha diz o que falta.
- **Não executado**: dá para testar, mas não foi testado aqui.
- **Depende de fora**: falta credencial, contrato ou profissional.
- **Não se aplica**: fora do escopo desta versão.
- **Adiado**: ficou para depois, com motivo.

## v2.0.1

| Critério | Estado | Prova |
| --- | --- | --- |
| Ponto de partida conhecido | Verificado | v2.0.0 em `c2b4287`, sem PR nem issue aberta. 2.022 testes do servidor em PostgreSQL e 351 da interface, todos verdes antes de mudar algo |
| Risco clínico não some | Verificado | V201-01 a V201-12. Cada teste falhou antes da correção |
| Integridade do prontuário | Verificado | V201-13 a V201-24, com disputas reais entre conexões em PostgreSQL |
| Chegar a todo registro | Verificado | V201-25 a V201-32, com mais de 100 pacientes, medicamentos e intervenções |
| Isolamento entre organizações | Verificado | Toda rota na [matriz de autorização](../../security/authorization-matrix.csv), e políticas de linha em toda tabela com dono |
| Contrato da API | Verificado | Só acréscimos. Um campo novo na resposta, [com motivo](../../api/openapi-policy.json) |
| `CVE-2026-146838` (glibc) | Depende de fora | Sem pacote no Debian 13. A exceção não mudou e [vence em 2027-01-31](../../security/accepted-risks.md) |
| Banco da v2.0.0 | Verificado | O esquema é o mesmo. Nada a migrar |
| Banco 1.x | Adiado | Continua recusado e intacto. A ferramenta de transferência entrou na v2.1.0 |
| Provedor de IA real | Depende de fora | Sem credencial. Os testes simulam a rede |
| Revisão clínica, jurídica e teste de invasão | Depende de fora | Nenhum foi feito |
| Mídia nova | Adiado | As capturas eram da v2.0.0. As definitivas saíram com a v2.1.0 |

### Testes da v2.0.1

| Conjunto | Resultado |
| --- | --- |
| Servidor em PostgreSQL 17 | 2.130 de 2.130, nenhum pulado |
| Interface (Vitest) | 362 de 362 |
| Navegador, com o servidor real | 87 cenários, 2 deles só para outro tamanho de tela. Os três que reprovaram na primeira rodada foram corrigidos e repetidos |
| Segredos nos commits (gitleaks 8.24.3) | Nenhum |

A rodada do navegador achou um defeito do próprio trabalho: o seletor novo de paciente tinha perdido o nome do campo no
formulário. Também achou uma hierarquia de títulos errada na Farmácia, que ninguém via porque o médico não chegava lá.

## v2.1.0

| Critério | Estado | Prova |
| --- | --- | --- |
| Ponto de partida conhecido | Verificado | v2.0.1 publicada, com medições refeitas antes e depois |
| Isolamento entre organizações | Verificado | As tabelas novas têm política de linha. Toda rota nova está na [matriz de autorização](../../security/authorization-matrix.csv) |
| Conta, portal e sessão | Verificado | V210-16, V210-17, V210-21 e V210-26, com testes de endereço vencido, usado, trocado e de outra pessoa |
| `CVE-2026-146838` (glibc) | Depende de fora | Consultado em 2027-01-01: sem pacote no Debian 13. A exceção continua [até 2027-01-31](../../security/accepted-risks.md) |
| Atualizar da v2.0.1 | Verificado | Banco copiado, restaurado em outro e migrado: 71 tabelas com dados, mesma quantidade de linhas |
| Banco 1.9.0 | Verificado | [Transferência](../../operations/upgrade-from-1-9.md) que só lê a origem e confere o resultado, com dados inventados |
| Regras clínicas | Verificado | V210-02, V210-03, V210-04 e V210-19. Nenhum limite, dose ou gravidade mudou |
| IA externa | Parcial | Endereço, recusa, queda e resposta inválida são testados com rede simulada. Nenhuma chamada a um provedor real |
| E-mail | Verificado | Servidor SMTP de teste e caixa local. Nada foi enviado a um endereço real |
| SMS e WhatsApp | Depende de fora | Simulados. Falta contrato com um canal |
| Conta externa (OpenID Connect) | Parcial | Provedor de mentira, com cada recusa testada. Falta repetir em um provedor real |
| Assinatura pela Stripe | Parcial | Modo de teste, com todo pedido conferido pelo `stripe-mock`. Falta um ciclo com uma conta de teste |
| Pagamento, nota fiscal, convênio, receita eletrônica e telemedicina | Não se aplica | Fora do escopo da versão |
| Desempenho | Verificado | [Antes e depois](../../performance/http-benchmark.md): mesmas consultas por rota, diferença dentro da variação |
| Telas, teclado e celular | Verificado | Testes de tela, axe e navegador, nos três idiomas e dois temas. Nenhum leitor de tela nem aparelho físico |
| Uso das ferramentas do dono | Parcial | [Registro](DOGFOOD.md). O PR 35 da Derivanta-Engine espera o CI dela, parado pela cobrança do GitHub |
| Ferramentas externas do OMOP (DQD, Achilles) | Não executado | O adaptador continua descrito como parcial |
| Vídeos, capturas e site | Verificado | Um vídeo narrado por idioma, com telas, legendas, capítulos e transcrição próprios. [Ficha com sha256](../../assets/video/manifest.json). 46 telas por idioma |
| Narração ouvida por falante nativo | Não executado | Voz sintética, conferida por reconhecimento de fala e por quadros, não por uma pessoa |
| Revisão independente | Verificado | Duas, uma do servidor e uma das telas e textos. 27 achados, nenhum crítico, todos corrigidos numa rodada (V210-17 em diante) |
| Revisão clínica, jurídica e teste de invasão | Depende de fora | Nenhum foi feito |

### Testes da v2.1.0

Medidos no commit `9faae7b`. Depois dele vieram os nomes de classes de medicamento, com um teste, a mídia e as
correções V210-32 e V210-33, que a CI do PR apontou.

| Conjunto | Resultado |
| --- | --- |
| Servidor em PostgreSQL 17, com o `stripe-mock` oficial | 2.328 de 2.328, nenhum pulado |
| Interface (Vitest) | 391 de 391 (392 depois do V210-33) |
| Navegador, com o servidor real | 87 de 89 cenários. Os outros dois são só para outro tamanho de tela e rodaram nele. Um reprovou na primeira rodada, porque procurava um texto antigo |
| Demonstração em Chromium, Firefox e WebKit de celular | 48 de 48, depois do V210-32 |
| Site | 3 idiomas, 2 temas e 3 larguras, com axe, teclado e sem JavaScript |
| Segredos nos commits (gitleaks 8.24.3) | Nenhum |

### Vídeos

| Idioma | Duração | Volume | Pico | Palavras ouvidas diferentes do roteiro |
| --- | --- | --- | --- | --- |
| Português | 4 min 49 s | -16,0 LUFS | -1,7 dBTP | 0,9% |
| Inglês | 5 min | -16,0 LUFS | -2,3 dBTP | 1,8% |
| Espanhol | 4 min 56 s | -16,0 LUFS | -2,1 dBTP | 0,1% |

Cada vídeo teve 40 quadros olhados, do começo ao fim. 1920x1080, 30 quadros por segundo, H.264 com AAC. Os textos das regras aparecem em
português também nos vídeos em inglês e espanhol, porque é assim que o sistema os mostra.
