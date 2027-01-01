# Modelo de ameaça

## Escopo e premissas

Modelo STRIDE simplificado para a aplicação web, API, banco, workers, integrações e providers de IA.
O ambiente demonstrativo contém somente dados fictícios. Produção real, integrações hospitalares,
mobile nativo, infraestrutura cloud e segurança física estão fora do escopo validado.

## Ativos e fronteiras de confiança

- contas, papéis, instituição, sessão e segredo MFA;
- contexto clínico, documentos, consentimentos e grants de paciente;
- contas, vínculos e sessões do portal, conteúdo liberado e caixa de mensagens;
- catálogo, rulesets, fontes, decisões, overrides e snapshots;
- estudos, protocolos, concept sets, definições de coorte, attrition e runs;
- credenciais de IA, prompts, respostas externas e logs;
- banco PostgreSQL, backups, artefatos de CI, dependências e imagens de release.

```text
browser não confiável
  │ HTTPS / cookie HttpOnly
API ── policy + autorização por objeto ── PostgreSQL
  │                                      │
  ├── documentos/importações não confiáveis
  ├── cohort DSL allowlisted ── execução determinística aggregate-first
  ├── AI Task Router ── egress HTTPS allowlisted ── provider externo não confiável
  └── imagens OCI fixadas ── runtime sem root ── rede Compose segmentada
```

## Ameaças, controles e risco residual

| Ameaça | Controle atual | Risco residual/ação |
| --- | --- | --- |
| uso como sistema clínico real, ou com dado real de paciente | aviso na interface e nos relatórios, contas e seeds fictícios, recusa de seed e segredo padrão fora do ambiente local | nada impede alguém de digitar um dado real; a instrução é não fazer |
| roubo ou replay de sessão | cookie HttpOnly, SameSite Lax, expiração, revogação no servidor por `jti` e encerramento das outras sessões por versão | falta CSRF token explícito para topologias cross-site e vínculo da sessão ao dispositivo |
| brute force/credential stuffing | bloqueio por conta contado no banco em instrução única, também para o segundo fator; TOTP opcional sem reuso de código; auditoria | rate limit distribuído de borda ainda recomendado |
| BOLA/BFLA e tenant escape | capacidade global + instituição + relação/purpose por paciente; lista filtrada; grants/care team/episode/break-glass; teste que percorre todos os `GET` como outra instituição | políticas por linha no PostgreSQL são a segunda barreira (ADR 029); no SQLite só existe a da aplicação |
| mass assignment/adulteração de decisão | schemas `extra=forbid`, regras resolvidas no servidor, explicação por `audit_id` | novos endpoints precisam repetir o padrão |
| alteração histórica | snapshot imutável, JSON canônico, hash versionado, relatórios snapshot-only | assinatura externa/WORM e timestamp confiável não existem |
| SSRF/DNS rebinding/redirect | endpoints oficiais fixos; allowlist/porta exatas; resolução fixada no IP efetivamente conectado com Host/SNI original; redirects bloqueados; limites de timeout e tamanho | firewall/proxy de egress permanece defesa adicional do deployment |
| vazamento a IA | gateway único que nega contexto de paciente antes da conexão (ADR 017), credencial criptografada, sem chave ou prompt bruto no frontend ou registro | DLP independente e contrato com provider não foram validados |
| prompt injection/source poisoning | índice bloqueado por hash, chunks, marcadores rejeitados, IA não decide risco | detecção é heurística; curadoria e avaliação formal de groundedness pendem |
| SQL injection ou consulta ampla em Research | cohort DSL sem SQL livre, critérios/operadores allowlisted, limite de predicados/janelas/custo e SQLAlchemy | novos fenótipos precisam passar pela mesma revisão; testes de carga em base real pendem |
| tenant escape em estudo/fonte/run | instituição em todos os objetos, capabilities separadas e resposta sem objeto fora de escopo | ABAC e hierarquias multi-instituição reais ainda não foram modeladas |
| reidentificação por resultado pequeno | resposta aggregate-first e snapshot sem IDs de paciente | há supressão de células pequenas nos resultados, sem prova formal contra diferenciação entre consultas; somente dados sintéticos são permitidos |
| adulteração de estudo revisado | versões revisadas e runs imutáveis, JSON canônico, hashes e nova versão para correção | falta assinatura externa, WORM e preservação do dataset original |
| log/CSV/XSS injection | redaction de eventos, JSON tipado, React escaping, export controlado | testes DAST e fórmula CSV em todos os campos devem continuar no roadmap |
| dependência/Action comprometida | lockfiles, Actions por SHA, Dependabot, CodeQL, SCA, gitleaks e SBOM | majors deferidos exigem nova revisão; há uma exceção HIGH ativa, com prazo, em [riscos aceitos](accepted-risks.md) |
| imagem base maliciosa ou mutable tag | bases oficiais por versão e digest, multi-stage, Trivy, SBOM de imagem | digest protege imutabilidade, não prova origem benigna; monitorar advisory e reconstruir |
| install script npm malicioso | lock com integrity e verificador fail-closed de path/versão exatos antes do `npm ci` | scripts permitidos ainda executam código de pacote; mudança exige revisão manual |
| vocabulário ou ZIP terminológico adulterado | release com licença/checksum, limites de bytes/linhas, tipos allowlisted, rejeição de traversal/archive bomb e parsing sem execução | o operador continua responsável pela origem, autorização e atualização do artefato |
| mapping incorreto ou ambíguo alimenta OMOP | proposta versionada, revisor independente, Standard ativo, domínio compatível e falha fechada | nenhuma revisão clínica/epidemiológica externa foi realizada |
| export OMOP confundido com CDM completo | guarda synthetic-only, claim parcial persistente, matriz de compatibilidade e source values/concept 0 | DQD/Achilles/ATLAS e estudo em rede não foram validados |
| controle do host pelo socket Docker | nenhum serviço monta o socket; processos sem root e capabilities removidas | quem controla o daemon/host permanece fora da fronteira da aplicação |
| porta ou banco exposto indevidamente | PostgreSQL somente em rede interna; portas da API/UI configuráveis; CORS e startup seguro | Compose local publica API/UI no host; deployment real precisa TLS, firewall e proxy |
| alergia ou medicamento repetido com outra grafia, ou perdido na triagem | normalização de acento, caixa e sinônimo; triagem só acrescenta e registra antes e depois | a lista de sinônimos é curta e mantida à mão |
| confusão por localização clínica | catálogos curados, equivalência testada, códigos/unidades/enum canônico não traduzidos | revisão linguística por profissionais e locales adicionais ainda pendem |
| rastreamento por imagem externa/XSS visual | assets locais, sem hotlink e CSP restrita sem `img-src *` | novos assets exigem licença, manifesto, compressão e revisão da CSP |
| arquivo malicioso em laudo | tipo conferido pelo conteúdo, recusa de PDF com senha ou anexo, leitura em processo filho com limites, nenhum script executado | sem antivírus; no Windows o processo filho só tem limite de tempo |
| imagem preparada para travar ou explorar o leitor | outro processo, sem segredos no ambiente, limite de páginas, pontos, tempo, memória e CPU; dados de idioma conferidos por SHA-256 (ADR 036) | falha ainda desconhecida no Tesseract ou no PDFium, contida pelo processo e pelo contêiner |
| acesso ao prontuário que ninguém revê | atendimento termina o acesso; acompanhar é escolha com prazo de até 180 dias, na auditoria e na equipe do paciente (ADR 037) | o prazo é escolhido por quem atende |
| texto de laudo que tenta dar ordens | documento é dado: extração por regras, proposta conferida contra o texto e revisão humana por item | provedor local autorizado ainda pode propor item enganoso, que depende da revisão |
| dupla reserva ou corrida na agenda | restrição de exclusão no PostgreSQL, escritor único no SQLite, chave de idempotência | SQLite aceita um escritor por vez |
| recepção alcança dado clínico | perfil sem capacidade clínica, diretório com campos mínimos, testes por endereço direto | exportar a agenda por captura de tela não é evitável |
| abuso do pedido público de horário | desligado por padrão, convite de uso único com validade, resposta única para convite inválido, código fora da URL enviada ao servidor | limite por endereço de origem vira coletivo atrás de proxy |
| sessão do paciente alcança rota da equipe, ou o contrário | contas, cookies e rotas separados; cada lado só aceita a própria sessão; teste nos dois sentidos (ADR 038) | nenhum conhecido |
| paciente troca identificadores para ler outra pessoa | todo pedido passa pelo vínculo ativo com o paciente; resposta única para inexistente e não autorizado; política por linha no PostgreSQL | SQLite só tem a barreira da aplicação |
| acesso de responsável sobrevive ao motivo dele | base escrita, recorte e prazo de até 366 dias; encerrar vale no pedido seguinte (ADR 039) | o sistema não sabe que a guarda mudou |
| convite ou link de senha desviado ou reaproveitado | código aleatório guardado só como resumo, no fragmento do endereço, uso único, prazo e data de nascimento com limite de tentativas | quem tem o link e sabe a data de nascimento entra |
| adivinhar quem é paciente pela tela de senha | mesma resposta para conta que existe e que não existe; bloqueio por tentativa | medição de tempo com muitas amostras não foi avaliada |
| conteúdo sai do prontuário sem querer | portal só lê liberações; campo reservado e complemento posterior ficam fora; registro restrito é recusado (ADR 040) | quem libera pode escolher o item errado |
| mensagem revela que a pessoa é paciente | texto neutro, sem serviço, profissional, paciente ou conteúdo; nome do remetente definido pela clínica | o nome que a clínica escolhe pode revelar a especialidade |
| confirmação de entrega falsa ou repetida | HMAC do corpo com horário, evento único, recusa sem segredo configurado (ADR 041) | segredo compartilhado com o fornecedor |
| recepção dá desconto, muda preço ou devolve dinheiro sem autorização | valor vem da tabela no servidor; desconto, preço e estorno exigem outra permissão; cada lançamento tem autor e auditoria | quem administra pode tudo dentro da própria clínica |
| pagamento ou estorno contado duas vezes | chave de idempotência, trava por organização e restrição de saldo no banco (ADR 043) | quem lança duas vezes de propósito com chaves diferentes, até o limite do saldo |
| alteração do livro direto no banco | duas contas por lançamento e resumo do período fechado | o resumo acusa; quem controla o banco pode refazê-lo |
| número de cartão digitado em campo livre | sequência válida de cartão é recusada em referência, descrição e motivo | número partido em pedaços |
| aviso de pagamento falso, repetido ou fora de ordem | assinatura do corpo exato com horário, identificador único e estado lido no fornecedor (ADR 044) | o único fornecedor é o simulador |
| clínica libera plano para si sem pagar | plano só muda pela resposta do fornecedor; simulador recusado fora do ambiente local | quem opera o servidor local |
| arquivo do contador revela saúde | sem serviço nem motivo; download na auditoria | o nome de quem pagou continua no arquivo |
| dado de uma sessão aparece na seguinte | cache do navegador descartado na troca de sessão e entre abas | extensões do navegador estão fora do controle |
| indisponibilidade/DoS | paginação, limites de payload, timeout/retry/circuit breaker compartilhado | quotas por tenant, fila e testes de carga distribuída pendem |
| segredo/default em produção | startup falha com segredo demo, SQLite, auto-seed, CORS local ou criptografia ausente | deployment precisa fornecer secret manager, TLS e observabilidade |
| código de conexão vazado | só o resumo é guardado; aprovação da administração, escopo, prazo de até 365 dias e encerramento imediato; vê apenas o que a pessoa vê, sem emergência; cada leitura na auditoria (ADR 047) | quem tem o código age até alguém notar; não há aviso automático de uso fora do comum |
| outro prontuário devolve paciente trocado ou endereço interno | servidores fixos na configuração, mesmo endereço em todas as etapas, PKCE, volta presa à pessoa e ao navegador, conferência do paciente em cada recurso (ADR 048) | só existe no modo local; sem avaliação com produto real |
| cópia ou transferência em mãos erradas | cópia cifrada antes do disco, arquivo alterado recusado antes de gravar; transferência só sai para outro comando | a senha da cópia é guardada por quem opera; a exportação comum continua aberta |
| cliente inventa métodos HTTP para encher a memória | métodos desconhecidos contam juntos; `/metrics` com chave própria e fora do proxy | as medidas ficam na memória de um processo |

## Pesquisa e busca de evidência

| Threat | Control | Residual risk |
| --- | --- | --- |
| catastrophic numeric backtracking | bounded single-pass ASCII scanner, input/token limits and adversarial tests | future grammars require equivalent performance tests |
| CDP data interpreted as code | variable values use `Runtime.callFunctionOn` arguments; only fixed expressions remain | CDP/browser privileges remain sensitive |
| evidence SSRF or credential leakage | fixed provider hosts, safe outbound client and credential-host binding | deployment egress proxy remains recommended |
| malicious/oversized provider response | byte/content-type limits, JSON validation, XML DTD/entity rejection, bounded retry | provider schema drift may degrade one adapter |
| evidence or tool-output injection | untrusted-data treatment, fixed tools and no authority expansion | marker detection is not a complete classifier |
| agent runaway/escalation | step/tool/token/cost/wall budgets; no spawn, shell, raw SQL or raw HTTP | provider telemetry still depends on configuration |
| NL→SQL planner abuse | bounded AST, PostgreSQL JSON-plan budgets and separate read-only transactions | production role also needs least-privilege grants and monitoring |

## Regras de privacidade

Pseudonimização não é anonimização. Novos eventos não armazenam nome/e-mail; identificadores
externos são hasheados/mascarados; dados identificáveis não entram no payload de IA por padrão.
Retenção, base legal, RIPD, atendimento a titulares e descarte seguro dependem da instituição e estão
fora da validação deste repositório.

## Verificação

Testes cobrem escopo entre instituições, acesso negativo a relatório/export/counseling, lockout,
cookie/logout, SSRF, startup inseguro, segredo em auditoria, snapshot, rollback e equivalência de
status entre os idiomas. CI executa CodeQL, SCA Python/npm, secret scan, inspeção de install scripts,
smoke/scan de imagens e CycloneDX. Isso é evidência técnica, não pentest independente.
