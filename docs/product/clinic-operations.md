# Agenda e atendimento

A agenda é a porta de entrada opcional do Prescripta: organiza horários e liga a consulta ao
prontuário sintético e à checagem de segurança. Cobrança e estoque são módulos à parte
([financeiro](../user-guide/finance.md) e [estoque](../user-guide/stock.md)). Convênio, nota fiscal e telemedicina estão fora do
escopo.

Os dados são fictícios. Só o e-mail sai de verdade, e só com servidor configurado.

## O que dá para fazer

| Quem | O que vê e faz | Capacidade |
| --- | --- | --- |
| Recepção | Agenda da instituição, marcação, remarcação, cancelamento, chegada, falta, lista de espera, lembretes e convites | `schedule.read_unit`, `schedule.manage` |
| Médico, enfermagem, psicologia | A própria agenda; inicia e encerra o próprio atendimento | `schedule.read_own`, `encounter.conduct` |
| Administração | Unidades, serviços, salas, disponibilidade e bloqueios | `schedule.configure` |

A recepção encontra o paciente por nome em um diretório administrativo. Ela não abre prontuário,
laudos, alergias, prescrição ou pesquisa, nem digitando o endereço da tela.

## Reserva e atendimento são coisas diferentes

Um agendamento (`Appointment`) diz que há um horário reservado. Um atendimento (`Encounter`) diz que
a consulta aconteceu. Só o atendimento leva o agendamento a **Em atendimento** e **Atendido**.

```text
Solicitado → Marcado → Confirmado → Chegou → Em atendimento → Atendido
     └──────────┴──────────┴─────────┴→ Cancelado ou Faltou
```

- A chegada só pode ser registrada no mesmo dia, no fuso da unidade.
- A falta só pode ser registrada depois do horário marcado.
- Cancelar exige um motivo de uma lista fechada. O registro continua no histórico.
- Iniciar o atendimento dá ao profissional acesso ao prontuário daquele paciente por até 12 horas. O
  acesso termina quando o atendimento é encerrado, a menos que o profissional escolha continuar acompanhando por
  30, 90 ou 180 dias. A escolha fica na auditoria e aparece para a administração, que pode encerrar antes. Se a
  administração já tiver retirado o acesso daquele atendimento, continuar é recusado.
- Encerrar pode registrar um retorno sugerido em dias. O sistema não marca nada sozinho.

Marcar, atender ou encerrar não cria prescrição, não escreve na linha do tempo clínica e não alimenta
a pesquisa.

## Dupla reserva

Profissional, paciente e sala não podem ter horários sobrepostos. No PostgreSQL, a garantia é uma
restrição de exclusão no banco. No SQLite, usado só no desenvolvimento, as requisições que escrevem
entram em fila. Quem perde a disputa recebe um conflito explicado, e a reserva antiga não se perde
quando a remarcação falha.

A chave de idempotência evita duas reservas quando a rede repete o envio: a segunda resposta devolve
o mesmo agendamento.

O **encaixe** ignora a disponibilidade semanal, mas nunca permite sobreposição.

Um **bloqueio** (férias, feriado, reunião) impede novas marcações. Ele não cancela as que já existem:
a resposta informa quantas foram afetadas, para que uma pessoa decida.

## Séries

Uma série repete o mesmo horário local a cada 1 a 12 semanas, de 2 a 60 datas, em no máximo dois anos. A tela oferece
de 1 a 4 semanas. Cada data é um agendamento comum, com estado, versão e histórico próprios.

- **Antes de marcar**, a prévia mostra cada data e o que a impede: profissional, paciente ou sala ocupados, fora da
  disponibilidade, feriado ou bloqueio, ou hora que não existe por causa do horário de verão. Uma data só é pulada
  quando alguém decide.
- **Marcar é tudo ou nada.** Se uma data deixou de caber depois da prévia, nada é gravado e a resposta diz quais.
- **Remarcar esta e as próximas** leva todas ao mesmo dia da semana e à mesma hora local, mantendo o intervalo, também quando a data de partida tinha sido mudada à mão. Também é tudo ou nada.
- **Remarcar só uma data** a solta da série: mudanças em bloco posteriores não mexem nela.
- **Cancelar esta e as próximas** inclui as remarcadas à parte. O que já passou, começou ou terminou fica como está.
- A resposta das mudanças em bloco diz quantas datas mudaram e quais ficaram.

## Horário e fuso

Os instantes são gravados em UTC e cada unidade tem um fuso IANA, por padrão o da organização. A
disponibilidade semanal é definida no horário local da unidade, então uma mudança de fuso ou de
horário de verão não desloca a agenda. As datas aceitas vão de 2000 a 2100.

## Lembretes

O lembrete é preparado 24 horas antes e diz só data e hora: nem serviço, nem profissional, nem unidade. Só recebe quem
ligou um canal no [portal](../user-guide/patient-portal.md). A marca de lembrete na agenda registra a vontade do
paciente e não substitui essa escolha. O e-mail sai quando há servidor configurado; sem ele, nada
chega ao paciente. SMS e WhatsApp são simulados. Há nova tentativa e lista do que não saiu. Veja
[mensagens](../operations/messages.md).

## Pedido de horário pelo paciente

Há dois caminhos. Quem tem conta usa o [portal](../user-guide/patient-portal.md), escolhe entre os serviços oferecidos e
espera a recepção aprovar. Quem não tem conta pode receber um convite avulso, descrito a seguir.

O convite avulso fica desligado por padrão (`PRESCRIPTA_PUBLIC_BOOKING_ENABLED=false`). Quando ligado, a recepção gera
um convite de uso único com validade. O link leva o código no fragmento da URL, que não chega ao
servidor nem aos registros de acesso. O paciente escolhe um horário livre e faz um **pedido**; a
recepção aprova ou recusa.

A página pública não mostra nomes nem o motivo da consulta, responde da mesma forma para convite
inexistente, usado ou vencido, e avisa que não serve para urgência.

O limite de tentativas usa o endereço de origem visto pela API. Atrás de um proxy, todos os visitantes
podem compartilhar o mesmo endereço, e o limite passa a ser coletivo. Resolva isso no proxy antes de
expor o recurso.

## Indicadores

Ocupação, faltas e espera aparecem como contagens com o denominador à vista. Uma proporção sem
denominador aparece como não calculada, não como zero.

## O que não está incluído

- repetição mensal ou por regra livre e importação de calendário externo;
- sincronização FHIR `Appointment`/`Slot`: o modelo é compatível em conceito, mas não há adaptador;
- envio real de mensagens;
- classificação de urgência. A IA não marca, cancela nem prioriza pessoas.

Veja as decisões [ADR 013](../architecture/decisions.md#adr-013--agenda-como-porta-de-entrada-não-como-erp),
[ADR 014](../architecture/decisions.md#adr-014--o-banco-impede-a-dupla-reserva)
e [ADR 034](../architecture/decisions.md#adr-034--série-é-um-conjunto-de-agendamentos-não-uma-regra-viva), e o
[guia de uso](../user-guide/schedule.md).
