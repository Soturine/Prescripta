# Achados da v2.0.1 e da v2.1.0

Cada linha foi reproduzida antes da correção, com um teste que falhava. A origem diz em que versão publicada o problema já
existia. Os testes do servidor rodam em SQLite e PostgreSQL.

## Risco clínico que podia sumir (v2.0.1)

Testes em `backend/tests/test_risk_is_never_lost.py` e `test_review_is_final.py`.

| ID | Sev. | Origem | O que foi encontrado | Correção |
| --- | --- | --- | --- | --- |
| V201-01 | **crítica** | 2.0.0 | O cadastro apagava o "+" de uma associação. "Paracetamol + Codeína" virava um nome que nenhuma regra conhecia, e a alergia ou interação de cada parte não era comparada. | As partes ficam separadas, e as associações já gravadas sem separador são reconhecidas na leitura |
| V201-02 | **crítica** | 2.0.0 | Dorflex, Lisador e Neosaldina eram marcas de dipirona pura. As outras substâncias não entravam na checagem. | As três são associações, com todos os componentes |
| V201-03 | **crítica** | 2.0.0 | Um dado que faltava em outra regra trocava "dose acima do máximo" por "dados insuficientes". | Excesso comprovado vence qualquer lacuna |
| V201-04 | alta | 2.0.0 | Dose se necessário com teto por dia não era comparada ao limite de quem tem doença renal ou hepática. | Usa a pior dose permitida pela prescrição |
| V201-05 | alta | 2.0.0 | Cada regra lia um conjunto diferente de nomes. Um sinônimo bastava para escapar da política de controlados ou da regra de psicotrópicos. | Todas usam os nomes resolvidos |
| V201-06 | alta | 2.0.0 | Idade vencida no cadastro valia mais do que a data de nascimento na regra de psicotrópicos. | A idade é calculada |
| V201-07 | alta | 2.0.0 | Um segundo revisor podia suavizar uma recusa da política do prescritor. | Recusa não é suavizada |
| V201-08 | média | 2.0.0 | "Sem doença renal" marcado junto de um achado renal era tratado como ausência. | O estado vira "conflitante" e pede revisão |
| V201-09 | média | 2.0.0 | "Insuficiência renal crônica" por extenso não era reconhecida. | Vocabulário completo, com fonte no código |
| V201-10 | alta | 2.0.0 | Reação anterior escrita em frase ("distonia com Plasil") não era comparada com nada, e a tela não avisava. | Remédio, classe e efeito são achados dentro da frase. O que ninguém reconhece aparece como lacuna |
| V201-11 | média | 2.0.0 | De duas interações com o mesmo código, só a primeira aparecia. | As duas aparecem |
| V201-12 | alta | 2.0.0 | A calculadora de adrenalina usava o limite de adulto quando a idade não era informada. | Mostra os dois limites e avisa que falta a idade |

## Prontuário (v2.0.1)

Testes em `backend/tests/test_chart_integrity.py` e `test_review_is_final.py`.

| ID | Sev. | Origem | O que foi encontrado | Correção |
| --- | --- | --- | --- | --- |
| V201-13 | alta | 2.0.0 | Duas pessoas com a mesma ficha aberta: a última a salvar apagava a alergia que a outra acabara de incluir. | A edição leva a versão lida. Se mudou, nada é gravado e a tela oferece a ficha atual |
| V201-14 | alta | 2.0.0 | A auditoria guardava o nome do paciente e os valores clínicos antes e depois. | Guarda só quais campos mudaram |
| V201-15 | alta | 2.0.0 | Um lote de importação encerrado podia ser aceito de novo, e um item aceito podia ser marcado como rejeitado sem desfazer o dado. | Decisão é final. Repetir a mesma resposta não muda nada |
| V201-16 | alta | 2.0.0 | Um arquivo FHIR com dois pacientes entrava na ficha de um só. | É recusado |
| V201-17 | alta | 2.0.0 | A tela de importação nunca informava o paciente. Nenhum lote criado por ela podia ser aceito. | Escolha do paciente no envio, ou depois, uma única vez |
| V201-18 | média | 2.0.0 | O CDS sem chave de repetição devolvia a resposta antiga depois de uma mudança de regra. | Sem chave, avalia sempre |
| V201-19 | média | 2.0.0 | Salvar o contexto psicológico trocava os fatores já registrados por quem não podia vê-los. | Os fatores são somados |
| V201-20 | média | 2.0.0 | Aprovar um item da curadoria apagava sinônimos, marcas e classes que o princípio ativo já tinha. Um item revisado podia ser revisado de novo. | A fonte nova só acrescenta, e a revisão é única |
| V201-21 | média | 2.0.0 | Versão de protocolo revogada ou recusada podia voltar a valer. | É final. Para voltar, cria-se outra versão |
| V201-22 | média | 2.0.0 | CSV ou JSON malformado dava erro interno, sem limite de tamanho. | Recusa com o motivo e a linha; até 1 MB e 2.000 itens |
| V201-23 | média | 2.0.0 | Duas decisões ao mesmo tempo sobre a mesma intervenção, ou sair da espera durante uma marcação: a segunda apagava a primeira. | Linha travada e estado relido |
| V201-24 | baixa | 2.0.0 | Dois convites aceitos ao mesmo tempo pela mesma pessoa davam erro interno. | Recusa com explicação |

## Chegar ao que existe (v2.0.1)

Testes em `backend/tests/test_finding_records.py` e nos testes de cada tela.

| ID | Sev. | Origem | O que foi encontrado | Correção |
| --- | --- | --- | --- | --- |
| V201-25 | **crítica** | 2.0.0 | A API devolvia 100 pacientes, e a tela filtrava só esses. Do 101º em diante, ninguém achava a ficha nem conseguia prescrever. Valia também para medicamentos e intervenções. | Busca, filtro e páginas no servidor, sem acento e sem diferença entre maiúsculas |
| V201-26 | média | 2.0.0 | O médico decide intervenções farmacêuticas, mas a Farmácia não aparecia no menu dele. | Aparece para quem lê, escreve ou decide |
| V201-27 | média | 2.0.0 | A Farmácia e a curadoria gravavam um motivo escrito pela própria tela, em português. | Quem decide escreve o motivo |
| V201-28 | média | 2.0.0 | A agenda de uma clínica nova abria nos indicadores e mandava procurar quem administra, mesmo para essa pessoa. | Quem configura começa pela configuração |
| V201-29 | média | 2.0.0 | Um endereço aberto sem ter entrado era esquecido no login. | O login volta a ele. Depois de uma saída, não: a próxima pessoa não cai na tela da anterior |
| V201-30 | média | 2.0.0 | Fechar o cadastro de paciente no meio perdia o texto sem avisar. | Pergunta antes |
| V201-31 | baixa | 2.0.0 | Falha de rede na ficha aparecia como "paciente não encontrado". Os atalhos da ficha levavam a seções sem acesso e não funcionavam na demonstração. | Falha e ausência separadas; só atalhos que funcionam |
| V201-32 | baixa | 2.0.0 | O painel lia todos os alertas da história para contá-los. | A conta é feita no banco |
| V201-33 | média | 2.0.1, antes da tag | A medição da qualificação montava um Bundle com cem pacientes, que a regra nova recusa. A falha só apareceu na qualificação da `main`. | Um paciente com 99 registros; a suíte comum passou a rodar a medição |

## Operar e apresentar (v2.1.0)

Testes em `test_clinical_text_extraction.py`, `test_seed_content.py`, `test_seed_language.py`, `test_mail.py`, `test_stripe_billing.py` e nos
testes de cada tela. De V210-17 em diante, o que as duas revisões independentes acharam.

| ID | Sev. | Origem | O que foi encontrado | Correção |
| --- | --- | --- | --- | --- |
| V210-01 | **crítica** | 2.1, antes da tag | No PostgreSQL, a carga de demonstração parava: a mesma paciente tinha duas consultas no mesmo horário. Uma instalação nova não abria. O SQLite dos testes comuns aceitava. | Horários separados, e um teste que confere qualquer banco |
| V210-02 | alta | 2.0.0 | Uma doença da mãe, escrita abaixo da lista de alergias, virava a alergia "Mãe" do paciente. | Parentesco encerra a lista, nos três idiomas |
| V210-03 | alta | 2.0.0 | "Stopped taking X" era lido como uso atual. | Vira uso passado |
| V210-04 | média | 2.0.0 | Em inglês, a leitura não reconhecia remédios da base pelo nome internacional, e eles sumiam do laudo. | Nomes em inglês na lista da base |
| V210-05 | média | 2.0.0 | O registro de pedidos não saía. Ligado, mostraria números de paciente e endereços secretos. | Registra só a rota sem valores |
| V210-06 | baixa | 2.0.0 | A ficha do paciente tinha uma seção de permissões que nenhum perfil conseguia abrir: quem administra acessos não vê ficha. | Retirada da tela. A liberação avulsa continua na API |
| V210-07 | média | 2.0.0 | Na demonstração, sair de um formulário pela metade não avisava. | O aviso entende os endereços com `#` |
| V210-08 | média | 2.0.0 | Uma importação recusada dizia só que falhou. | Motivo com código, no idioma da tela |
| V210-09 | média | 2.0.0 | Depois de rolar uma página, a tela seguinte abria no meio, e o foco ficava perdido para quem usa leitor de tela. | Abre no topo, com foco no título. Voltar mantém a posição |
| V210-10 | média | 2.1, antes da tag | Um lembrete que sai por e-mail continuava chamado de simulado. | O texto segue o canal |
| V210-11 | baixa | 2.0.0 | Rótulos em português ou em código nas telas em inglês e espanhol. | Traduzidos. O que só existe em português avisa |
| V210-12 | baixa | 2.0.0 | O nome da página era cortado no celular. | Aparece inteiro |
| V210-13 | baixa | 2.0.0 | Na Pesquisa, duas abas tinham o mesmo identificador, e as setas de um grupo mexiam no outro. | Cada grupo cuida das suas |
| V210-14 | baixa | 2.1, antes da tag | Mudar o idioma da clínica impedia o servidor de iniciar de novo com dados de demonstração. | A carga não repete o que já existe |
| V210-15 | baixa | 2.1, antes da tag | O endereço de uma página de pagamento de verdade não cabia no campo do banco. | Campo maior, na mesma migração |
| V210-16 | média | 2.1, antes da tag | Recuperar a senha encerrava as sessões, mas o endereço do calendário continuava aberto para quem o tivesse copiado. | Desligado em todas as organizações da pessoa |
| V210-17 | alta | 2.1, antes da tag | Excluir uma clínica falhava no PostgreSQL se alguém dela tivesse pedido senha nova ou ligado uma conta externa. | A exclusão apaga também o que é da conta da pessoa |
| V210-18 | alta | 2.1, antes da tag | Repetir na Stripe uma troca para um plano menor, depois de perder a resposta, cancelava a troca. | Lê o estado antes de escrever |
| V210-19 | alta | 2.1, antes da tag | A correção da V210-02 foi longe demais: "Mãe informa penicilina" sumia da lista de alergias. | Só sai da lista o que o parente tem, e não o que ele conta |
| V210-20 | média | 2.1, antes da tag | Um servidor de e-mail que recusa o remetente marcava o endereço do paciente como inexistente. | Só a recusa do destinatário conta. Religar o aviso dá nova chance |
| V210-21 | média | 2.1, antes da tag | Trocar a senha não desligava a conta externa nem o endereço do calendário. | Troca, recuperação e senha dada por quem opera fecham as mesmas entradas |
| V210-22 | média | 2.1, antes da tag | O Entra ID era recusado, porque não publica um campo opcional. | Aceito. O pedido continua com PKCE |
| V210-23 | média | 2.1, antes da tag | Um cartão recusado ao subir de plano apagava a troca que já estava marcada. | A troca marcada volta |
| V210-24 | média | 2.1, antes da tag | Quem usou o simulador de assinatura não conseguia assinar pela Stripe. | Só valem os registros do fornecedor em uso |
| V210-25 | baixa | 2.1, antes da tag | Na conferência geral, a recusa sobre uma organização parava as outras. | Cada organização é conferida à parte |
| V210-26 | baixa | 2.1, antes da tag | O endereço do calendário continuava valendo para quem mudou de função e deixou a agenda. | A função é conferida a cada leitura |
| V210-27 | baixa | 2.1, antes da tag | Voltar a migração falhava com um endereço de pagamento longo. | O endereço vencido é apagado antes |
| V210-28 | alta | 2.1, antes da tag | Na demonstração, o segundo roteiro seguido abria em "Acesso negado". | A troca de conta acontece numa tela de todos |
| V210-29 | média | 2.0.0 | Quatro telas e a de acesso negado não recebiam o foco ao abrir. | Foco no título, e um teste que confere todas |
| V210-30 | média | 2.0.0 | Em Medicamentos, a via aparecia em código e a classe, em português nos três idiomas. | Nomes no idioma da tela |
| V210-31 | baixa | 2.1, antes da tag | A recepção via a oferta de um calendário que ficaria vazio. | Só aparece para quem atende |
| V210-32 | média | 2.1, na CI do PR | No celular, a demonstração escondia atrás do cabeçalho o ponto do passo que muda de tela: o título da tela anterior era destacado primeiro, e a página não acompanhava o da nova. Falhava em 5 de 6 tentativas no WebKit. | A página segue o ponto até a pessoa mexer nela; 36 repetições sem falha |
| V210-33 | baixa | 2.1, na CI do PR | Uma sessão que caía no instante em que a tela abria deixava um erro no navegador. | A tela não espera um título que já não existe; há teste |

## Anotações que não são defeito

- Uma dose única acima do máximo por vez continua sendo alerta alto, e não bloqueio. Mudar isso exige decisão clínica.
- Infusão contínua é comparada só pela taxa. Nenhuma regra do catálogo limita a dose total do dia.
