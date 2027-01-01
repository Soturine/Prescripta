<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/logo-dark.png">
  <img src="docs/assets/readme/logo-light.png" alt="Prescripta" width="300">
</picture>

**Gestão de clínicas com várias profissões, e uma checagem de prescrição que diz o que não sabe.**

[**Experimentar no navegador**](https://soturine.github.io/Prescripta/demo/?lang=pt-BR) | [**Assistir ao vídeo**](https://soturine.github.io/Prescripta/#video) | [Instalar](#instalar) | [Documentação](#documentação) | [Para quem avalia o projeto](#para-quem-avalia-o-projeto)<br>
[Read in English](README.en.md) | [Leer en español](README.es.md)

[![CI](https://github.com/Soturine/Prescripta/actions/workflows/ci.yml/badge.svg)](https://github.com/Soturine/Prescripta/actions/workflows/ci.yml)
[![Security](https://github.com/Soturine/Prescripta/actions/workflows/security.yml/badge.svg)](https://github.com/Soturine/Prescripta/actions/workflows/security.yml)
[![Container](https://github.com/Soturine/Prescripta/actions/workflows/container.yml/badge.svg)](https://github.com/Soturine/Prescripta/actions/workflows/container.yml)
[![Licença Apache 2.0](https://img.shields.io/badge/licença-Apache--2.0-143d8d)](LICENSE)

</div>

O Prescripta é um projeto educacional de código aberto para clínicas em que psicologia, fisioterapia, medicina, farmácia e
enfermagem atendem as mesmas pessoas. Ele junta agenda, registros de atendimento, portal do paciente, cobrança e estoque. Quando
alguém receita um remédio, confere alergia, dose e interação, mostra a regra usada e avisa se falta informação.

<p align="center">
  <a href="https://soturine.github.io/Prescripta/#video"><img src="docs/assets/readme/pt-BR/video.webp" width="760" alt="Vídeo narrado: um dia na clínica, com uma prescrição bloqueada por alergia"></a>
</p>

<p align="center">
  <a href="https://soturine.github.io/Prescripta/#video"><b>Assista ao vídeo narrado em português</b></a>
</p>

Um dia na clínica, 4 min 49 s com legendas e capítulos. Também dá para [baixar o arquivo](https://github.com/Soturine/Prescripta/releases/download/media-2.1.0/prescripta-tour.pt-BR.mp4) ou [ler a transcrição](docs/assets/video/pt-BR/transcript.md).

<p align="center">
  <a href="https://soturine.github.io/Prescripta/demo/?lang=pt-BR"><b>Abra a demonstração</b></a> e entre como recepção, psicologia, farmácia, médico ou paciente, com roteiros que mostram o caminho.<br>São cerca de 20 MB na primeira vez, e o que você fizer some ao recarregar.
</p>

> [!WARNING]
> **Não use com pacientes.** O Prescripta não é dispositivo médico, não tem validação clínica nem
> regulatória e não emite receita válida. Use somente dados fictícios.

## Para quem ele foi pensado

| Quem | O que encontra |
| --- | --- |
| Consultório de psicologia | Agenda, registro próprio da profissão e um registro restrito que só abre para quem o guarda. Dá para desligar o módulo de medicamentos. |
| Clínica com várias profissões | Cada profissão escreve no seu modelo. Quem marca horário não vê o prontuário. |
| Farmácia clínica | Intervenções com resposta de quem prescreveu, catálogo com fonte e pendências à vista. |
| Recepção e gestão | Pedidos do portal, cobrança, repasse, estoque por lote, equipe, módulos e limites do plano. |
| Paciente | Horários, documentos liberados e pedidos, no telefone e com conta separada. |
| Pesquisa e auditoria | Estudos só com dados sintéticos e o histórico de quem fez o quê. |

## Em palavras simples

Imagine que alguém é alérgico a ibuprofeno e recebe uma receita com o nome de uma marca. Quem lê a marca pode
não perceber que é o mesmo remédio. O Prescripta percebe, bloqueia e mostra de onde veio a informação.

Sistemas assim costumam falhar de dois jeitos. Ou avisam demais, e as pessoas param de ler: estudos medem de
[46% a 96% de alertas ignorados](docs/benchmark/external-references-2026-12.md#segurança-de-medicamentos). Ou
ficam em silêncio quando falta informação, e o silêncio parece aprovação. O Prescripta segue três regras:

- **Falta de dado aparece como falta de dado.** Nome não reconhecido, unidade ausente ou alergia não
  informada nunca viram resultado favorável.
- **Todo aviso tem regra, fonte e versão.** O resultado fica gravado com os dados usados, e o relatório lê
  esse registro em vez de recalcular.
- **A inteligência artificial não decide.** Ela pode explicar um resultado pronto ou propor itens para
  revisão. Risco, dose e bloqueio vêm do código.

Com o catálogo demonstrativo, a resposta favorável não aparece: nenhuma regra foi validada por
especialista, e o sistema trata isso como falta de cobertura.

## Um exemplo do começo ao fim

Todos os nomes abaixo são inventados.

1. A recepção marca uma consulta para Ana Exemplo. Ela vê a agenda, mas não o prontuário.
2. O médico inicia o atendimento e ganha acesso temporário ao prontuário sintético de Ana.
3. Ele anexa um laudo em PDF. O sistema propõe "alergia: ibuprofeno" e mostra a frase e a página de onde
   tirou isso. "Mãe com diabetes" fica de fora, porque não é sobre a paciente.
4. O médico aceita só a alergia. Os outros itens são registrados como rejeitados.
5. Ele checa Ibuvida, uma marca fictícia de ibuprofeno. A prescrição é bloqueada.
6. O resultado mostra a alergia, a regra, a fonte e o que ainda falta saber sobre a paciente.
7. A auditoria guarda quem fez o quê, sem copiar nome ou dado clínico para o evento.

### As três telas que contam a história

**1. O laudo é lido, e a pessoa escolhe o que aceitar.** Cada item traz a frase e a página de origem.

<img src="docs/assets/readme/pt-BR/document-review.webp" width="676" alt="Itens encontrados em um laudo fictício; a alergia a ibuprofeno está marcada, com o trecho e a página de origem">

**2. A alergia aceita bloqueia o remédio,** mesmo receitado pelo nome da marca.

<img src="docs/assets/readme/pt-BR/blocked.webp" width="620" alt="Prescrição bloqueada: Ibuvida para Ana Exemplo, nível crítico, com a lista de ações necessárias">

**3. Quando falta informação, o sistema diz.** A faixa partida é o sinal de que não houve conclusão.

<img src="docs/assets/readme/pt-BR/missing-data.webp" width="620" alt="Dados insuficientes: Metfor para Ana Exemplo, com a lista do que completar">

Em meio minuto: o laudo entra, uma pessoa aceita a alergia, e a receita pelo nome da marca é bloqueada.

<p align="center">
  <img src="docs/assets/readme/pt-BR/demo.gif" width="760" alt="Um laudo fictício é anexado, a alergia a ibuprofeno é aceita e a prescrição de ibuprofeno é bloqueada">
</p>

### O resto da clínica

| | |
| :---: | :---: |
| <img src="docs/assets/current/pt-BR/schedule.webp" width="400" alt="Agenda do dia por profissional"><br>Agenda do dia por profissional | <img src="docs/assets/current/pt-BR/clinical-record.webp" width="400" alt="Registro assinado da fisioterapia"><br>Registro assinado da fisioterapia |
| <img src="docs/assets/current/pt-BR/portal-phone.webp" width="400" alt="Portal do paciente no telefone"><br>Portal do paciente no telefone | <img src="docs/assets/current/pt-BR/finance-charge.webp" width="400" alt="Cobrança e recebimento"><br>Cobrança e recebimento |
| <img src="docs/assets/current/pt-BR/pharmacy.webp" width="400" alt="Intervenção da farmácia"><br>Intervenção da farmácia | <img src="docs/assets/current/pt-BR/research-workspace.webp" width="400" alt="Estudo com dados sintéticos"><br>Estudo com dados sintéticos |

São 46 telas em cada idioma, com tema escuro, tablet e celular: veja a [galeria no site](https://soturine.github.io/Prescripta/#screens) ou os [arquivos](docs/assets/current/). Todas saem do sistema real, por [script](docs/assets/README.md).

## Para quem avalia o projeto

**Tecnologias:** Python, FastAPI, SQLAlchemy, PostgreSQL, React, TypeScript, Tailwind, Docker e GitHub Actions.

| O que ver | Onde está |
| --- | --- |
| Regra de negócio fora da rota e da tela | [Orquestrador](backend/app/services/clinical_decision_orchestrator.py) e [decisões de arquitetura](docs/architecture/decisions.md) |
| Concorrência tratada no banco | [Disputas reais entre conexões](backend/tests/test_cds_idempotency_concurrency_pg.py) e a [trava contra reserva dupla](docs/architecture/decisions.md#adr-014--o-banco-impede-a-dupla-reserva) |
| Segurança e privacidade | [Autorização por objeto](backend/app/services/object_authorization.py) e [modelo de ameaça](docs/security/threat-model.md) |
| Várias clínicas no mesmo banco | [Uma política de linha em cada tabela com dono](docs/architecture/decisions.md#adr-029--o-banco-protege-tudo-o-que-tem-dono), [testada tabela por tabela](backend/tests/test_row_level_security.py) |
| Portal do paciente sem atalho para o prontuário | [Só aparece o que alguém liberou](docs/architecture/decisions.md#adr-040--só-aparece-o-que-alguém-liberou), com [tentativas de acesso trocado](backend/tests/test_portal_content.py) |
| Dinheiro em lançamentos que não se apagam | [O livro da clínica só cresce](docs/architecture/decisions.md#adr-043--o-livro-da-clínica-só-cresce), com [pagamentos simultâneos no PostgreSQL](backend/tests/test_finance.py) |
| Leitura de documentos medida | [Acertos e erros por tipo de página](docs/validation/document-reading.md), do PDF limpo ao digitalizado sujo |
| Limites para a IA | [Contexto de paciente não sai para IA externa](docs/architecture/decisions.md#adr-017--contexto-de-paciente-não-sai-para-ia-externa) |
| Desempenho medido | [Lista de relatórios: 95% das respostas em até 33 ms](docs/performance/http-benchmark.md) |
| Testes que provam que falham | [Proteções quebradas de propósito](docs/audits/saas-evolution/DOGFOOD.md#controles-negativos) |
| O que ainda não está bom | [Limitações](docs/product/known-limitations.md) e [riscos aceitos](docs/security/accepted-risks.md) |

São mais de 2.300 testes no servidor, 391 na interface e 87 percursos no navegador, repetidos pela
[CI](https://github.com/Soturine/Prescripta/actions) a cada mudança. A
[demonstração](docs/product/browser-demo.md) roda a mesma API no navegador e é testada em Chromium, Firefox e WebKit.

## O que tem dentro

A interface funciona em português, inglês e espanhol, em tema claro e escuro, no computador e no celular. Ela se instala como
aplicativo sem guardar paciente nem agenda no aparelho. Sem rede, uma ação falha na hora em vez de sair depois sem ninguém ver.
Ctrl+K abre uma tela ou um paciente pelo teclado.
O estado real de cada função, com o limite e o teste que a cobre, está na
[matriz de capacidades](docs/product/capability-matrix.md).

<details>
<summary>Ver todas as telas e o que cada uma faz</summary>

### Cuidado e segurança

| Tela | Para que serve |
| --- | --- |
| [Agenda](docs/user-guide/schedule.md) | Marcar, remarcar, registrar chegada e falta, lista de espera e séries que se repetem. O banco impede duas reservas no mesmo horário. |
| [Registros de atendimento](docs/user-guide/records.md) | O formulário de cada profissão, com assinatura que não deixa o texto mudar. O registro restrito da psicologia só abre para quem o guarda. Modelos prontos entram por [um arquivo](docs/interoperability/extending.md), como rascunho. |
| [Portal do paciente](docs/user-guide/patient-portal.md) | Convidar quem entra, liberar cada documento e responder pedidos. O paciente tem [endereço e conta próprios](docs/user-guide/portal-for-patients.md). |
| [Financeiro](docs/user-guide/finance.md) | Cobrar um atendimento, receber em partes, estornar e fechar o mês. O histórico não se apaga. Nenhum dinheiro passa pelo sistema. |
| [Pacientes](docs/user-guide/patients.md) | Perfil, linha do tempo e equipe. Só abre para quem tem vínculo. |
| [Laudos e documentos](docs/user-guide/clinical-documents.md) | Ler PDF, texto ou página digitalizada e aceitar item por item, com o trecho de origem. |
| Medicamentos | Catálogo por princípio ativo, marcas, políticas de dose e fila de curadoria. |
| [Checagem clínica](docs/user-guide/prescription-check.md) | Dose, alergia, interação, condição, idade e cobertura em um só resultado. |
| [Farmácia clínica](docs/user-guide/pharmacy.md) | Registrar intervenções e revisar exceções com um segundo profissional. |
| [Reconciliação](docs/user-guide/medication-reconciliation.md) | Importar JSON, CSV ou um recorte de FHIR R4 e decidir cada diferença. |
| [Conexões](docs/interoperability/connecting.md) | Deixar outro sistema ler, enviar dados para revisão ou perguntar antes de assinar, por prazo e com aprovação. Ele também pode receber avisos assinados de que algo mudou, sem o dado. |
| [Protocolos](docs/user-guide/protocols.md) | Passos educacionais de emergência, com registro de execução. |

### Evidência, pesquisa e governança

| Tela | Para que serve |
| --- | --- |
| [Evidências](docs/user-guide/evidence.md) | Fontes com versão e vínculos explícitos com as regras. |
| [Pesquisa e RWE](docs/user-guide/research/README.md) | Estudos sobre dados sintéticos: coorte, atrito, qualidade e comparação. Sem conclusão causal. |
| Relatórios | PDF, JSON e CSV gerados do registro da decisão, com código de verificação. |
| [Auditoria](docs/user-guide/audit.md) | Eventos com filtros, perfil e recurso. |
| [IA assistiva](docs/user-guide/ai-assistant.md) | Provedor, modelo e chave, configurados só pela administração. |
| [Organização](docs/user-guide/organization.md) | Convites, módulos e limites de cada clínica. Quem trabalha em duas troca pelo menu, e os dados não se misturam. |
| [Plataforma](docs/operations/organizations.md) | Para quem mantém a instalação: criar e suspender clínicas, sem ver pacientes. |
| [Segurança da conta](docs/user-guide/account-security.md) | Segundo fator, códigos de recuperação e outras sessões. |

</details>

## Instalar

### Com Docker

Você precisa do Docker com Compose v2.

```bash
git clone https://github.com/Soturine/Prescripta.git
cd Prescripta
docker compose up --build
```

Abra <http://localhost:8080>. A documentação da API fica em <http://localhost:8000/docs>. Para parar, use
`docker compose down`.

### Sem Docker

Você precisa de Python 3.12 ou mais novo e Node.js 24 ou mais novo.

```powershell
# Windows
.\scripts\prescripta.ps1 setup
.\scripts\prescripta.ps1 start --open
```

```bash
# Linux ou macOS
./scripts/prescripta.sh setup
./scripts/prescripta.sh start --open
```

Portas, variáveis e os outros comandos estão no [setup local](docs/getting-started/local-setup.md). Se algo
falhar, veja a [solução de problemas](docs/setup/troubleshooting.md).

## Perfis demonstrativos

A tela de login lista estas contas e preenche a senha com um clique. Elas são públicas e existem só no
banco demonstrativo.

| Perfil | E-mail e senha | Comece por |
| --- | --- | --- |
| Médico | `medico@prescripta.local`<br>`Medico@12345` | Pacientes e checagem |
| Recepção | `recepcao@prescripta.local`<br>`Recepcao@12345` | Agenda |
| Enfermagem | `enfermagem@prescripta.local`<br>`Enfermagem@12345` | Protocolos |
| Fisioterapia | `fisioterapia@prescripta.local`<br>`Fisioterapia@12345` | Registros de atendimento |
| Farmácia | `farmacia@prescripta.local`<br>`Farmacia@12345` | Intervenções |
| Pesquisa | `pesquisa@prescripta.local`<br>`Pesquisa@12345` | Estudos |
| Auditoria | `auditor@prescripta.local`<br>`Auditor@12345` | Eventos |
| Administração | `admin@prescripta.local`<br>`Admin@12345` | Acessos e IA |

A paciente fictícia entra em `/portal/demo`, com `ana@portal.local` e `Portal@12345`.

O menu muda conforme o perfil, e o servidor confere cada acesso. Siga a
[jornada inicial](docs/product/first-run-user-journey.md).

## Como funciona

```mermaid
flowchart LR
    A[Navegador<br>React e TypeScript] -->|cookie HttpOnly| B[API FastAPI<br>confere capacidade e vínculo]
    B --> C[Regras em Python<br>dose, alergia, interação, cobertura]
    C --> D[(Registro da decisão<br>dados, regras, fontes e hash)]
    D --> E[Tela, relatório e auditoria]
    D -.->|só leitura| F[IA opcional<br>explica ou propõe]
    F -.->|proposta| G[Pessoa revisa]
    G --> D
```

- **As regras ficam em um lugar só.** Nem a rota nem a tela calculam risco. O
  [orquestrador](docs/architecture/decisions.md) é a única autoridade da decisão.
- **O registro é a fonte do relatório.** Decisão, eventos e dados usados são gravados na mesma transação e
  conferidos por hash.
- **Contexto de paciente não sai para IA externa.** O [gateway](docs/architecture/decisions.md#adr-017--contexto-de-paciente-não-sai-para-ia-externa)
  recusa antes da rede. Sem IA configurada, tudo continua funcionando.
- **PostgreSQL é o banco de referência.** SQLite serve só para desenvolvimento local.

O detalhe está em [arquitetura](docs/architecture/overview.md),
[modelo de ameaça](docs/security/threat-model.md) e
[registro de perigos clínicos](docs/security/clinical-safety-hazard-log.md).

## O que ele não faz

- Não atende pessoas reais, não emite receita e não se conecta à RNDS, ao SNCR ou a hospitais.
- Não cobre todos os medicamentos: o catálogo tem poucas dezenas de substâncias.
- Conversa com outros sistemas em FHIR R4 e CDS Hooks, sem certificado de conformidade e testado só com simuladores. O SMART App
  Launch funciona apenas para teste local, e o adaptador OMOP CDM 5.4 é parcial.
- O catálogo e as regras são brasileiros. Fora do Brasil, a conferência não libera nada como adequado.
- Não lê letra de mão. Página digitalizada impressa é lida no próprio servidor, e cada número precisa ser conferido.
- Não move dinheiro, não emite nota fiscal e não fatura convênio. O financeiro anota o que já foi pago, e a assinatura do
  próprio sistema é simulada ou passa pela Stripe em modo de teste.
- SMS e WhatsApp são simulados: nenhuma mensagem sai. Convite, senha nova e avisos do portal vão por e-mail só quando a
  instalação tem servidor configurado.

As [limitações conhecidas](docs/product/known-limitations.md) trazem a lista completa. O enquadramento
regulatório está nas [referências externas](docs/benchmark/external-references-2026-12.md).

## Testes

```powershell
.\scripts\prescripta.ps1 test      # lint, tipos, testes e cobertura
cd frontend
npm run test:e2e                   # navegador real
```

A CI também roda o backend inteiro em PostgreSQL, com disputas reais entre conexões, além de acessibilidade
com axe, comparação visual, contrato OpenAPI, ensaio de backup e varredura de dependências, segredos e
imagens. Um teste que passa mostra que o software faz o que foi especificado, não que a especificação serve
para cuidar de alguém. Veja os [gates](docs/testing/ci-and-release-gates.md).

## Documentação

O [índice](docs/README.md) organiza tudo por público e assunto. Para contribuir, leia
[CONTRIBUTING.md](CONTRIBUTING.md). Para relatar uma vulnerabilidade, siga [SECURITY.md](SECURITY.md).
O que mudou em cada versão está no [CHANGELOG](CHANGELOG.md), e o que vem depois, no
[roadmap](docs/ROADMAP.md).

## Licença

[Apache License 2.0](LICENSE). Fontes tipográficas e ícones mantêm as
[próprias licenças](docs/assets/credits.md). Nenhum conteúdo de SNOMED CT, LOINC, RxNorm ou de bases
comerciais é distribuído aqui.
