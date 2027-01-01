# Além do pedido

O que não estava no pedido e apareceu no caminho. O pedido e a entrega de cada versão estão no [resumo](README.md), e a lista
completa de defeitos, com o teste de cada um, em [achados](FINDINGS.md).

## Defeitos que já estavam publicados

| Achado | O que acontecia | Corrigido em |
| --- | --- | --- |
| SAAS-01 | A administração de uma clínica mudava o teto de dose usado por todas | v1.4.0 |
| SAAS-02 e SAAS-03 | O isolamento entre clínicas dependia só da aplicação em parte das tabelas | v1.4.0 |
| SAAS-04 | A única pessoa administradora podia se desligar e deixar a clínica sem ninguém | v1.4.0 |
| SAAS-05 | O teste de restauração aprovaria uma cópia sem as políticas de isolamento | v1.4.0 |
| REC-01 e REC-02 | "Nega alergia a penicilina" podia virar uma alergia proposta | v1.5.0 |
| REC-04 | Alguns PDFs digitalizados eram dados como lidos por inteiro | v1.5.0 |
| REC-22 | Duas recusas simultâneas travavam uma à outra no banco local | v1.5.0 |
| FIN-01 | A API respondia "deu certo" antes de confirmar a gravação, em todas as rotas | v1.7.0 |
| INT-05 | A validação final passava mesmo quando a restauração falhava | v1.8.0 |
| INT-11 e INT-13 | Importação: erro em envio repetido e nome do paciente perdido | v1.8.0 |
| INT-26 | Um aniversário derrubava a lista de pacientes da clínica inteira, e toda demonstração criada em 2026 pararia em 2027 | v1.8.0 |
| INT-27 | A importação aceita gravava valores que o formulário recusa | v1.8.0 |
| INT-18 | Um cliente podia encher a memória do servidor com métodos inventados | v1.8.0 |
| INT-19 | Quem trabalha sozinho não conseguia marcar a própria sessão | v1.8.0 |
| INT-24 | Partes da tela com rolagem não recebiam o teclado, e um campo não tinha nome para leitor de tela | v1.8.0 |
| EXT-01 | O que era pedido sem conexão saía sozinho quando a rede voltava, até assinatura | v1.9.0 |
| EXT-02 e EXT-03 | A queda de rede apagava a tela com o texto digitado, ou dizia que a pessoa não tinha acesso | v1.9.0 |
| EXT-04 | Uma tela que não carregava deixava a página em branco | v1.9.0 |
| EXT-05 | Arquivos da interface sem cabeçalho de segurança, e um deles velho por sete dias após atualizar | v1.9.0 |
| EXT-06 | O teclado perdia o lugar ao fechar qualquer janela | v1.9.0 |

## Lacunas do pedido que foram preenchidas

| Lacuna | O que foi feito |
| --- | --- |
| Não havia troca de senha, e quem criava a conta conhecia a senha | Troca de senha, e senha nova obrigatória ao entrar em outra organização (v1.4.0) |
| O que acontece com registros restritos quando a psicóloga sai | A administração transfere a guarda sem poder ler (v1.5.0) |
| Duas pessoas no mesmo telefone, no portal | A aba antiga não age pela conta que entrou depois (v1.6.0) |
| Falta de pagamento e acesso ao prontuário | Leitura e exportação nunca são bloqueadas (v1.7.0) |
| O que uma conexão faz quando a pessoa sai da equipe | Ela para junto, porque age em nome da pessoa (v1.8.0) |
| Dois avisos sobre o mesmo paciente, ou um sistema que não responde | Só o mais novo sai, e quem não responde não atrasa os outros (v1.9.0) |
| Voltar para a versão anterior | Cada migração recusa a volta quando ela perderia dados ou segurança |
| Provar que os testes percebem erros | Cada proteção é quebrada de propósito em uma cópia. Está em [controles negativos](negative-controls.json) |

## Decisões que limitaram o pedido

| Pedido | O que foi decidido e por quê |
| --- | --- |
| Portas para RNDS, TISS, HL7 v2 e DICOM | Nenhuma interface vazia. Seria desenhada sem a especificação do parceiro e pareceria pronta |
| Traduzir PDFs e mensagens das regras | Mensagens, sim. Regras e relatórios, não: uma frase de segurança mal traduzida muda de sentido |
| Storage S3 | Não. Traria outra permissão, outra cópia e outra exclusão para manter em acordo com o banco |
| Aplicativo nativo com Expo ou Tauri | Não. A página instalável atende; loja e assinatura exigem contas e aparelhos ([ADR 051](../../architecture/decisions.md)) |
| Uso sem conexão | Só uma página que explica. Dado de saúde no aparelho continuaria valendo depois de um acesso retirado |
| Plugin com código | Não. Extensão é arquivo de modelos ou outro sistema ([ADR 053](../../architecture/decisions.md)) |
| Notificação no aparelho | Não. O texto passaria pelo serviço do fabricante e apareceria na tela bloqueada |
| OIDC | Adiado. Exige um provedor real para testar |
| Assinatura e mensagens reais | Só simuladas, sem credencial nem dinheiro |

## Correções nas suas próprias ferramentas

O uso real neste projeto achou defeitos nelas. As correções foram para o repositório de cada uma.

| Ferramenta | O que foi corrigido |
| --- | --- |
| Assertiva | [#112](https://github.com/Soturine/Assertiva/pull/112): lê endereço de API com aspas dentro do texto. [#118](https://github.com/Soturine/Assertiva/pull/118): não lê imagem como texto |
| Derivanta Engine | [#35](https://github.com/Soturine/Derivanta-Engine/pull/35): aberto. A CI não chegou a rodar, porque a conta do GitHub atingiu o limite de pagamento em repositórios privados |

Continua aberta a [Assertiva #117](https://github.com/Soturine/Assertiva/issues/117): trocas em anotação de tipo aparecem como
defeito não percebido. O detalhe de cada uso está em [uso das ferramentas](DOGFOOD.md).

## O que ainda depende de alguém

Está em [ponto de retomada](HANDOFF.md).
