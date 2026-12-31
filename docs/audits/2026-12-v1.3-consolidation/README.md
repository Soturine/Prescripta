# Consolidação da v1.3

Trabalho feito por agente de IA a pedido do mantenedor, da versão 1.2.1 (`b774bc9`) para a 1.3.0. Tudo usa dados
sintéticos. **Um teste técnico aprovado não é validação clínica**, e nenhum especialista em saúde revisou este
trabalho.

## Conteúdo

- [Registro de achados](FINDINGS_REGISTER.md): o que estava errado, a correção e o teste.
- [Uso das ferramentas](DOGFOOD.md), [controles negativos](negative-controls.json) e
  [manifesto das execuções](RUN_MANIFEST.json).
- [Desempenho](../../performance/v1.3.0-http-benchmark.md).
- Revisão independente antes da versão: dez problemas, no fim do [registro](FINDINGS_REGISTER.md).
- Decisões: ADR 012 e ADRs 022 a 026, em [decisões de arquitetura](../../architecture/decisions.md).

O estado de cada capacidade fica só na [matriz de capacidades](../../product/capability-matrix.md).

## Antes e depois

| Verificação | 1.2.1 | 1.3.0 |
| --- | --- | --- |
| Backend, SQLite, em processo único | 608 testes | 852 passaram, 18 pulados |
| Backend, PostgreSQL 17 | 607 passaram, 0 pulados (1.2.0) | 870 passaram, 0 pulados |
| Cobertura do backend, total / ramos (mínimo 82% / 65%) | 86,7% / 71,8% (1.2.0) | 88,0% / 74,6% |
| Interface, testes de componente | 139 passaram | 151 passaram |
| Cobertura da interface, linhas / funções (mínimo 84% / 75%) | 85,3% / 78,5% (1.2.0) | 85,7% / 78,8% |
| Navegador, com axe e comparação visual | 44 passaram, 2 pulados | 48 passaram, 2 pulados |
| Mutação do cálculo de dose | 13 de 39 mortos com a ferramenta | 39 de 39 |
| Controles negativos | 12 | 22 com testes, mais 4 em verificadores; todos percebidos |
| Lista de relatórios, p95 e tamanho | 280 ms, 1.507 KB | 30 ms, 75 KB |
| Leitura do pior documento de teste | 20 s | 1,3 s |
| Contrato da API no Git | 6 cópias, cerca de 176 mil linhas a mais | 1 arquivo |

Medido no commit `2ab6a33`; depois dele só mudaram documentação, versão e imagens. Os testes pulados no SQLite exigem
PostgreSQL, onde todos rodam. No navegador, dois não se aplicam ao projeto em que são pulados.

## Extração de fatos de laudos

| Conjunto sintético | Medida | 1.2.1 | 1.3.0 |
| --- | --- | --- | --- |
| Usado no desenvolvimento | Precisão / cobertura | 0,71 / 0,60 | 1,00 / 1,00 |
| Escrito antes e só medido no fim | Precisão / cobertura | 0,77 / 0,68 | 0,98 / 1,00 |

Os dois conjuntos foram escritos pelo mesmo agente que mudou o código. Eles mostram que casos conhecidos foram
resolvidos. **Não estimam o acerto em laudos reais.**

## Comparação com o motor anterior

Um conjunto fixo de 720 casos rodou nas duas versões. Em 600 o resultado foi igual, e nenhuma dose diária mudou. Os
outros 120 são o perfil em que a pessoa negou todas as condições. Neles saíram o alerta renal e o de cadastro
incompleto, que tratavam "não tenho" como "não sei".

## Matriz de aceite

"Feito" quer dizer implementado e testado.

| Pri. | Tema | Situação | Observação |
| --- | --- | --- | --- |
| P0 | CVE da glibc | Bloqueio externo | Sem correção no Debian 13 em 30/12/2026. Exceção intocada, até 2027-01-31 |
| P0 | Dependências, ações, imagens e verificadores | Feito | nginx e PostgreSQL atualizados; Dependabot passou a ver imagens |
| P1 | Desconhecido não é negativo | Feito | Regras, telas, relatórios, laudos e importações |
| P1 | Identidade farmacológica | Feito, com bloqueio | Importador DCB pronto; a lista oficial não foi obtida |
| P1 | Documentos | Feito | OCR e tabelas complexas ficaram fora |
| P1 | Provedores de IA | Feito, com bloqueio | Testado contra servidor simulado; provedor real exige credencial |
| P1 | Escopo da configuração de IA | Feito | ADR 022 |
| P1 | Fonte única do cálculo | Feito | ADR 012 |
| P1 | Autorização por operação | Feito | 248 operações em nove perfis |
| P1 | Barreira no banco | Parcial | 18 tabelas; sete ligadas a paciente seguem só na aplicação |
| P1 | Contrato da API | Feito | ADR 025 |
| P2 | Desempenho e paginação | Feito | Relatórios, importações e leitura de documentos |
| P2 | Complexidade e cópias | Triado | Mudou só o que a versão já tocava |
| P2 | Imagem do backend, cerca de 640 MB | Adiado | O peso é das bibliotecas de pesquisa. Um perfil separado criaria duas imagens para manter |
| P2 | Solver `liblinear` | Adiado | Versão fixada. Trocar muda números e pede comparação estatística |
| P2 | Agenda | Preservada | Trava de reserva dupla agora vigiada na migração. Recorrência e ICS ficaram fora |
| P2 | FHIR e reconciliação | Feito | Estado de cada registro respeitado; recorte continua parcial |
| P2 | Pesquisa | Preservada | PSM e IPTW experimentais; OMOP parcial |
| P2 | Formulários | Feito | Cinco formulários com erro visível, em 320 e 1440 px |
| P3 | CDS Hooks, SMART, DQD, Achilles, ATLAS | Não iniciado | Dependem de ambiente ou de parceiro externo |

## Repetir

```powershell
.\scripts\prescripta.ps1 setup
.\scripts\prescripta.ps1 test
cd frontend; npm run test:e2e
```

PostgreSQL: defina `PRESCRIPTA_TEST_DATABASE_URL` com um banco vazio e descartável e rode `pytest` em `backend`. Contrato:
`python scripts/openapi_contract.py compat` e `check-app`.

## O que ficou de fora

- Validação clínica, epidemiológica e regulatória, e teste de invasão independente.
- Leitor de tela real, teste com pessoas, e Firefox e WebKit.
- macOS.
