# Prescripta: um dia na clínica

## 00:00 O que é o Prescripta

Este é o Prescripta: um sistema aberto para clínicas em que várias profissões cuidam das mesmas pessoas.

É um projeto educacional. Não passou por validação clínica, e tudo o que você vai ver usa pessoas inventadas.

> Um dia na clínica, com segurança na prescrição  
> Projeto educacional de código aberto. Somente dados fictícios.  
> Agenda, Registros, Portal, Farmácia, Financeiro, Pesquisa

## 00:14 Experimentar sem instalar

Você não precisa instalar nada para conhecer. A demonstração roda inteira no seu navegador, em três idiomas, com tema claro ou escuro.

Cada botão entra com uma função da clínica, e os roteiros mostram o caminho passo a passo.

Vamos acompanhar um dia, com uma paciente fictícia: a Ana.

## 00:33 A paciente pede um horário

Do telefone, a Ana entra no portal da clínica. Ali ficam os horários dela e os documentos que a equipe liberou.

Ela escolhe o atendimento, um horário livre, e envia o pedido. O horário fica guardado até a clínica responder.

O portal nunca abre o prontuário. Ela vê só o que foi liberado, e a equipe pode retirar quando precisar.

> Horários e documentos no telefone  
> Pedido guardado até a resposta  
> Nunca abre o prontuário

## 00:54 Recepção e agenda

Na recepção, a agenda do dia já está aberta: quem vem, quem chegou, e com qual profissional.

Os pedidos feitos no portal chegam aqui. Com um clique o horário é aprovado, e o histórico mostra o que aconteceu.

Marcar um horário não dá acesso ao prontuário. Para isso, é preciso ter vínculo de cuidado com a pessoa.

## 01:13 Registro por profissão

Cada profissão escreve no próprio modelo de registro. Este é o da fisioterapia, com dor, função e plano.

Depois de assinado, o texto não muda mais. Se houver erro, a correção fica ao lado, com o motivo, e as duas versões continuam visíveis.

## 01:29 Um laudo que chega em papel

A Ana trouxe um laudo antigo. O médico anexa o arquivo, e o sistema lê o texto.

Ele separa possíveis alergias e remédios, e mostra a frase e a página de onde cada item saiu. A diabetes é da mãe, então fica fora da lista.

Nada entra sozinho na ficha. O médico aceita a alergia, e o que ele não marcou fica registrado como rejeitado.

## 01:53 Uma prescrição bloqueada

Agora, a prescrição. O médico escolhe a Ana, a Novalgina, e informa dose, frequência e via.

A prescrição foi bloqueada. A Ana tem alergia registrada a dipirona, que é o princípio ativo da Novalgina.

Quem decide é uma regra fixa, que dá sempre a mesma resposta para os mesmos dados. A inteligência artificial pode explicar, mas nunca muda o resultado.

E quando falta informação, ele avisa. Para o Carlos, o sistema responde que não há dados suficientes, em vez de arriscar uma conclusão.

## 02:26 Farmácia, catálogo e estoque

A farmácia confere o caso por conta própria, registra uma intervenção, e espera a resposta de quem prescreveu.

No catálogo, cada medicamento mostra de onde veio o dado e se alguém já revisou. O que falta revisar aparece como pendente.

Dados de outros sistemas podem chegar no padrão FHIR, e são aceitos item por item.

E o estoque controla luvas, gaze e outros insumos por lote e validade.

## 02:51 Cobrança e recebimento

De volta à recepção, o atendimento vira cobrança. O recebimento é anotado, e o saldo da Ana zera.

Nada se apaga do histórico: uma correção entra como linha nova. E o Prescripta só anota o que foi pago, não movimenta dinheiro.

## 03:06 Duas clínicas, uma conta

Esta psicóloga trabalha em duas clínicas com a mesma conta. Ao trocar, mudam os pacientes, a agenda e as permissões.

## 03:15 Equipe, módulos e IA

Na administração ficam a equipe, os módulos ligados e os limites do plano. Administrar o sistema não dá acesso clínico.

A inteligência artificial externa vem desligada. Mesmo sem ela, tudo o que você viu continua funcionando.

## 03:30 Pesquisa com dados sintéticos

Para quem pesquisa, há estudos com protocolo, coorte e análise, feitos só com dados sintéticos. Os resultados são exploratórios e não provam causa.

## 03:40 Auditoria e relatórios

A auditoria guarda quem fez o quê, e quando.

O relatório sai com um código de verificação, que permite conferir se o arquivo foi alterado.

## 03:51 Como funciona por dentro

Por dentro, o caminho é sempre o mesmo. A tela fala com a API, e a API chama os serviços, onde moram as regras.

O banco de dados confere a clínica em cada linha. Se o programa esquecer um filtro, ele não entrega dados de outra.

A decisão volta junto com a evidência que a sustenta, e pode virar relatório. A inteligência artificial fica ao lado: explica, mas não decide.

> O pedido vai  
> Tela: React e TypeScript  
> API: FastAPI, contratos verificados  
> Serviços e regras: Python, sem IA na decisão  
> PostgreSQL: Cada clínica separada por linha  
> A resposta volta  
> Decisão: Bloqueia, pede revisão ou se abstém  
> Evidência: Regra, fonte e auditoria  
> Relatório: PDF com código de verificação  
> IA assistiva: Opcional. Explica com a fonte ao lado e nunca muda o resultado.

## 04:15 Como a qualidade é verificada

Uma versão só é publicada depois de passar por milhares de testes: regras, telas, acessibilidade, segurança e percursos completos no navegador.

O projeto também põe à prova as ferramentas de qualidade que usa. Quando acha um defeito nelas, propõe a correção no repositório de origem.

> 2.328: testes do servidor em PostgreSQL  
> 391: testes da interface  
> 87: percursos em navegador real  
> Aberto: Resultados, falhas achadas e o que não foi testado estão no repositório.  
> Ferramentas: Assertiva, Derivanta, desenho e execução de testes funcionais, todas de código aberto.

## 04:33 Instalar e continuar

Para usar no seu computador, baixe o projeto e inicie com o Docker. O guia explica cada passo, também sem Docker.

Não use dados reais, e não decida um tratamento por aqui. Explore, questione, e conte o que encontrou.

> Experimente, leia o código, participe  
> soturine.github.io/Prescripta  
> Projeto educacional. Não use para decidir tratamento.  
> `git clone https://github.com/Soturine/Prescripta`  
> `docker compose up --build`
