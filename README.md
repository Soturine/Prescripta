# Prescripta

[![CI](https://github.com/Soturine/Prescripta/actions/workflows/ci.yml/badge.svg)](https://github.com/Soturine/Prescripta/actions/workflows/ci.yml)
[![Security](https://github.com/Soturine/Prescripta/actions/workflows/security.yml/badge.svg)](https://github.com/Soturine/Prescripta/actions/workflows/security.yml)
[![Container](https://github.com/Soturine/Prescripta/actions/workflows/container.yml/badge.svg)](https://github.com/Soturine/Prescripta/actions/workflows/container.yml)
[![Licença Apache 2.0](https://img.shields.io/badge/licença-Apache--2.0-143d8d)](LICENSE)

[Read in English](README.en.md) | [Conhecer pelo site](https://soturine.github.io/Prescripta/)

**Uma checagem de prescrição que mostra a regra, a fonte e o que falta saber.**

O Prescripta é um projeto educacional de segurança de medicamentos. Ele lê o contexto de um paciente
fictício, aplica regras escritas em código e responde uma de quatro coisas: bloqueia, pede revisão, não
encontra impedimento nas regras cobertas ou diz que não tem dados para responder. Em todos os casos,
mostra por quê.

![Do login à prescrição bloqueada: um laudo é lido, uma alergia é aceita e a checagem bloqueia o medicamento](docs/assets/current/overview.gif)

> **Não use com pacientes.** O Prescripta não é dispositivo médico, não tem validação clínica nem
> regulatória e não emite receita válida. Use somente dados fictícios.

## O problema

Alertas de prescrição costumam falhar de dois jeitos. Aparecem em excesso e sem contexto, e a pessoa passa
a ignorá-los: estudos medem de [46% a 96% de alertas ignorados](docs/benchmark/external-references-2026-12.md#segurança-de-medicamentos).
Ou ficam em silêncio quando falta informação, e o silêncio parece aprovação.

O Prescripta explora outra resposta para os dois casos:

- **Falta de dado aparece como falta de dado.** Nome não reconhecido, unidade ausente ou alergia não
  informada nunca viram resultado favorável.
- **Todo achado tem regra, fonte e versão.** O resultado fica gravado com os dados usados, e o relatório lê
  esse registro em vez de recalcular.
- **A IA não decide.** Ela pode explicar um resultado pronto ou propor itens para revisão. Risco, dose e
  bloqueio vêm do código.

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

## O que tem dentro

Cada linha leva ao guia da tela. O estado real de cada função, com o limite e o teste que a cobre, está na
[matriz de capacidades](docs/product/capability-matrix.md).

### Cuidado e segurança

| Tela | Para que serve |
| --- | --- |
| [Agenda](docs/user-guide/schedule.md) | Marcar, remarcar, registrar chegada e falta, lista de espera. O banco impede duas reservas no mesmo horário. |
| [Pacientes](docs/user-guide/patients.md) | Perfil, linha do tempo e equipe. Só abre para quem tem vínculo. |
| [Laudos e documentos](docs/user-guide/clinical-documents.md) | Ler PDF ou texto e aceitar item por item, com o trecho de origem. |
| Medicamentos | Catálogo por princípio ativo, marcas, políticas de dose e fila de curadoria. |
| [Checagem clínica](docs/user-guide/prescription-check.md) | Dose, alergia, interação, condição, idade e cobertura em um só resultado. |
| [Farmácia clínica](docs/user-guide/pharmacy.md) | Registrar intervenções e revisar exceções com um segundo profissional. |
| [Reconciliação](docs/user-guide/medication-reconciliation.md) | Importar JSON, CSV ou um recorte de FHIR R4 e decidir cada diferença. |
| [Protocolos](docs/user-guide/protocols.md) | Passos educacionais de emergência, com registro de execução. |

### Evidência, pesquisa e governança

| Tela | Para que serve |
| --- | --- |
| [Evidências](docs/user-guide/evidence.md) | Fontes com versão e vínculos explícitos com as regras. |
| [Pesquisa e RWE](docs/user-guide/research/README.md) | Estudos sobre dados sintéticos: coorte, atrito, qualidade e comparação. Sem conclusão causal. |
| Relatórios | PDF, JSON e CSV gerados do registro da decisão, com código de verificação. |
| [Auditoria](docs/user-guide/audit.md) | Eventos com filtros, perfil e recurso. |
| [IA assistiva](docs/user-guide/ai-assistant.md) | Provedor, modelo e chave, configurados só pela administração. |
| [Segurança da conta](docs/user-guide/account-security.md) | Segundo fator, códigos de recuperação e outras sessões. |

A interface funciona em português e inglês, em tema claro e escuro, no computador e no celular.

## Telas

| Resultado bloqueado | Dados insuficientes |
| --- | --- |
| ![Prescrição bloqueada por alergia, com ações necessárias e nível crítico](docs/assets/current/clinical-result.png) | ![Resultado com dados insuficientes e a lista do que completar](docs/assets/current/clinical-abstention.png) |
| **Revisão de um laudo** | **Agenda da unidade** |
| ![Itens extraídos de um laudo fictício, cada um com o trecho de origem](docs/assets/current/document-review.png) | ![Agenda do dia com dois profissionais e horários fictícios](docs/assets/current/schedule.png) |
| **Visão geral, tema escuro** | **Pesquisa sobre dados sintéticos** |
| ![Visão geral do médico em tema escuro](docs/assets/current/dashboard-dark.png) | ![Área de um estudo sintético com as etapas concluídas](docs/assets/current/research-workspace.png) |

As [26 imagens](docs/assets/current/), o [vídeo com legendas](docs/assets/current/overview.mp4) e o
[manifesto com hashes](docs/assets/current/manifest.json) saem de um
[único script](docs/assets/README.md) que usa o sistema real.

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

Você precisa de Python 3.12 ou mais novo e Node.js 22 ou mais novo.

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

| Perfil | E-mail | Senha | Comece por |
| --- | --- | --- | --- |
| Médico | `medico@prescripta.local` | `Medico@12345` | Pacientes e checagem clínica |
| Recepção | `recepcao@prescripta.local` | `Recepcao@12345` | Agenda |
| Enfermagem | `enfermagem@prescripta.local` | `Enfermagem@12345` | Protocolos |
| Farmácia | `farmacia@prescripta.local` | `Farmacia@12345` | Intervenções e reconciliação |
| Pesquisa | `pesquisa@prescripta.local` | `Pesquisa@12345` | Estudos e análise |
| Auditoria | `auditor@prescripta.local` | `Auditor@12345` | Eventos e relatórios |
| Administração | `admin@prescripta.local` | `Admin@12345` | Acessos e configuração de IA |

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
- Não é um servidor FHIR nem implementa CDS Hooks ou SMART App Launch. O adaptador OMOP CDM 5.4 é parcial.
- Não lê documento digitalizado como imagem.
- Não cobra, não fatura convênio e não envia mensagens reais.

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
