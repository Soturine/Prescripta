# Limitações conhecidas

Uma função demonstrativa aprovada em testes não está validada para uso
clínico.

**Não use com pacientes.** O Prescripta não é regularizado como dispositivo médico em nenhum país, e nenhuma regra dele foi
aprovada por especialista.

## Uso e enquadramento

- Pacientes, fontes, regras e doses são sintéticos, demonstrativos ou pendentes de revisão.
- Análise automática de interações, bloqueio por dose e execução de protocolo podem ser enquadrados
  como software como dispositivo médico. É o que descreve a segunda edição das
  [perguntas e respostas da Anvisa](https://www.gov.br/anvisa/pt-br/centraisdeconteudo/publicacoes/produtos-para-a-saude/manuais/p-r-software.pdf)
  (outubro de 2026), que também esclarece que distribuição gratuita ou piloto não dispensa a
  regularização. O Prescripta não é regularizado e não deve ser usado com pacientes.
- Não emite receita válida nem se comunica com o SNCR, a RNDS ou conselhos profissionais.
- Uma dose única acima do máximo por vez é alerta alto, e não bloqueio. Infusão contínua é comparada só pela taxa. Mudar isso
  exige decisão clínica.
- Uma instituição que queira adaptar o projeto precisa de sistema de qualidade, gestão de risco,
  avaliação clínica, base legal para dados pessoais e teste de invasão independente.

## Segurança de medicamentos

- O catálogo tem poucas dezenas de substâncias. Substância fora dele gera dados insuficientes.
- "Penicilina", "sulfa", "insulina" e "anti-inflamatórios" escritos sozinhos ficam sem correspondência:
  definir a que substâncias eles se aplicam depende de fonte e revisão clínica.
- A lista DCB não vem com o projeto: cada instalação importa a sua. Ela reconhece o nome, mas não cria regra.
- Dez princípios ativos do catálogo não têm a mesma escrita da DCB, como "amlodipino" e "valproato". Os nomes
  esperam revisão.
- O efeito da idade no risco agregado (ADR 010) espera revisão de especialista.

## Documentos

- Sem antivírus, sem leitura de letra de mão e sem tabelas com células mescladas.
- A leitura de imagem pode trocar letras e perder vírgulas sem perceber. Item com número é conferido um a um.
- A extração por regras reconhece frases comuns em português, inglês e espanhol e pode deixar itens de fora. Os
  números de acerto vêm de um conjunto sintético escrito pela própria equipe, não de documentos reais.

## Inteligência artificial

- Nenhum provedor real foi testado: faltam credenciais autorizadas. Os testes simulam as
  respostas na camada de rede.
- A conferência do texto da IA compara números com unidade e recusa frases conhecidas de liberação ou de
  mudança de tratamento. A lista é finita: uma frase nova pode passar, e uma frase correta pode ser recusada.
- Modelos da OpenAI que só aceitam `max_completion_tokens` não são atendidos.

## Demonstração no navegador

- Baixa cerca de 20 MB na primeira vez, e o computador ainda leva alguns segundos para iniciar o sistema. Não foi medida em celulares reais, só em tamanho de tela de celular.
- As comparações estatísticas da Pesquisa não funcionam nela. O resto usa a API do projeto, com as diferenças
  descritas em [demonstração no navegador](browser-demo.md).

## Portal do paciente e mensagens

- Só o e-mail sai de verdade, e só com servidor configurado. SMS e WhatsApp são simulados. Veja
  [e-mails e avisos](../operations/messages.md).
- A posse do e-mail só é confirmada quando o convite é aberto pelo endereço recebido por e-mail. A do telefone, nunca. O portal não oferece segundo fator.
- O sistema não confere documento de responsável, não calcula maioridade e não encerra o acesso no aniversário de 18
  anos. O prazo do vínculo, de até um ano, é a única proteção automática.
- Retirar um documento não apaga cópias já baixadas.
- "Novo" e "aberto pela primeira vez" valem para a liberação, não para cada pessoa. Se o responsável abre antes, o paciente
  não vê mais a marca de novo.
- O e-mail do acesso não pode ser trocado. Para corrigir, a recepção encerra o acesso e convida de novo.
- Ciência e autorização no portal não são assinatura com validade legal. Os textos são da clínica.
- Pedido de exclusão é respondido por uma pessoa. Nada é apagado sozinho.
- Foto em HEIC só é aceita quando o próprio navegador sabe abri-la.

## Aplicativo instalado e falta de rede

- Sem conexão não dá para consultar nem registrar nada. É de propósito ([ADR 051](../architecture/decisions.md)). A instituição
  precisa de um procedimento em papel.
- Não está em loja de aplicativos e não manda notificação para o aparelho.
- Foi testado com telas e toque simulados em Chromium. Não foi testado em iPhone, Android ou leitor de tela reais.
- Um navegador sem suporte a instalação continua funcionando como página comum.

## Extensões e avisos

- Pacote de modelos não é assinado: o arquivo vale o que vale quem o enviou. Tudo entra como rascunho por isso.
- Aviso a outro sistema pode chegar mais de uma vez e fora de ordem, e não sai se esperar mais de sete dias. Não foi testado com produto de terceiros.

## Financeiro, assinatura e estoque

- Nenhum dinheiro passa pelo sistema. O financeiro registra o que já aconteceu no banco, no caixa ou na maquininha.
- Não emite nota fiscal, guia de convênio nem cálculo de imposto. O recibo é interno.
- Cada organização usa uma moeda, fixada no primeiro lançamento. Não há câmbio.
- A conciliação lê só CSV com data, valor e descrição. OFX e conexão com banco não existem.
- A assinatura é simulada ou usa a Stripe em modo de teste. O formato dos pedidos foi conferido com o `stripe-mock`; nenhuma
  conta da Stripe foi usada.
- A conferência periódica das assinaturas é um comando que quem opera precisa deixar rodando.
- O resumo do período fechado acusa mudança feita por fora. Quem controla o banco pode refazê-lo.
- O estoque não dá baixa sozinho pelo atendimento e não tem compras nem custo.

## Outros países e idiomas

- Só existe catálogo e regra do Brasil. Fora dele, a conferência nunca sai favorável, e o sistema serve para agenda, registros e
  financeiro.
- Há perfis de Brasil, Espanha e Estados Unidos, e um genérico. CPF, CNS, DNI e NIE têm o dígito conferido. Nenhum foi revisado por
  profissional ou advogado do país.
- O texto das regras de prescrição, os protocolos e os relatórios só existem em português, e as telas dizem isso.
- A tradução para o espanhol foi revisada por uma segunda leitura automática, não por tradutor da área da saúde.

## Conexões com outros sistemas

- FHIR R4, CDS Hooks e SMART foram testados com simuladores e com o validador oficial do FHIR, nunca com produto de terceiros.
- A busca por SMART só existe no modo local. RNDS, TISS, HL7 v2 e DICOM não têm código.
- Não há aviso automático quando uma conexão é usada fora do comum. A auditoria mostra cada leitura.
- Mudar uma organização de instalação exige uma instalação vazia da mesma versão. Duas organizações não podem ser juntadas.

## Implantação

- O ensaio com HTTPS e cópia cifrada roda em um computador e em um conjunto pequeno de dados. Os tempos medidos não valem para uma
  clínica com anos de registro.
- As medidas de uso ficam na memória de um processo e recomeçam quando ele reinicia.
- Edge e uso sem internet não existem.

## Agenda

- A repetição é só semanal. O calendário externo só lê os próprios horários: nada marcado nele entra na Agenda.
- O pedido público de horário limita tentativas pelo endereço de origem. Atrás de um proxy, o limite
  passa a ser coletivo. Está desligado por padrão.

## Interoperabilidade e pesquisa

- FHIR R4 cobre um recorte: importação em JSON e leitura de quatro recursos. Não é um servidor FHIR completo.
- O adaptador OMOP é parcial e segue o CDM 5.4. A versão corrente da comunidade OHDSI é a 5.5. DQD,
  Achilles e ATLAS não foram executados.
- PSM e IPTW são experimentais e não sustentam inferência causal. O ajuste usa o solver `liblinear`,
  que o scikit-learn retira na versão 1.12; a dependência está fixada em uma versão anterior.

## Operação

- A barreira entre organizações no banco só existe no PostgreSQL com o usuário comum (ADR 029). No SQLite, o
  isolamento é só da aplicação.
- Sem servidor de e-mail, o convite é um endereço para copiar, a senha esquecida depende da administração e a posse do e-mail
  não é confirmada.
- A entrada com conta externa foi testada com um provedor de mentira, nunca com Google, Microsoft ou outro de verdade.
- **Quem administra e atende precisa de duas contas, com e-mails diferentes.** A administração não vê prontuário, e quem atende não
  muda permissões. Isso pesa para quem trabalha sozinho, e juntar os dois papéis é uma decisão de segurança em aberto.
- Dar a alguém acesso avulso a um prontuário, fora do atendimento e da equipe de cuidado, só existe pela API.
- Quem opera a plataforma não tem acesso de suporte ao conteúdo.
- Planos e limites são exemplos. O projeto não define preço, e a cobrança da assinatura é simulada.
- Apagar uma organização não alcança cópias de segurança, e o sistema não controla o prazo legal de guarda.
- O hash da decisão revela alteração acidental ou parcial. Quem controla o banco pode trocar o registro e
  recalcular o hash.
- Os números de desempenho valem para uma máquina e um conjunto sintético. Não são SLA.
- A imagem do backend com a parte de pesquisa passa de 700 MB. Sem ela, [fica bem menor](../operations/deployment.md).
- Dependências sem correção disponível ficam em [riscos aceitos](../security/accepted-risks.md).
