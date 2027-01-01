# Agenda

A tela **Agenda** reúne marcações, chegadas e atendimentos da unidade. O que você pode fazer depende do
seu perfil. As regras completas estão em [agenda e atendimento](../product/clinic-operations.md).

![Agenda do dia com dois profissionais e horários fictícios](../assets/current/pt-BR/schedule.webp)

## Ver a agenda

- **Dia** mostra uma coluna por profissional. **Semana** e **Lista** ajudam em períodos maiores.
- **Ir para a data** pula para qualquer dia. O endereço da página guarda o dia e a visualização.
- A área cinza é horário sem atendimento. A linha horizontal marca a hora atual.
- Os horários estão no fuso da unidade, escrito ao lado dos filtros.

## Marcar um horário

1. Escolha **Marcar horário**.
2. Busque o paciente pelo nome. Se ele não existir, escolha **Cadastrar paciente** e preencha nome e nascimento.
   Depois escolha serviço e profissional.
3. Escolha um dos horários livres. O sistema mostra apenas os que cabem na disponibilidade.
4. Reserve uma sala se precisar. A marca de lembrete anota o que o paciente quer. O aviso só sai se ele ligar um canal no [portal](patient-portal.md).
5. Confirme.

Se outra pessoa ocupar o horário antes, você vê o conflito e continua no formulário. Um **encaixe**
ignora a disponibilidade semanal, mas não permite sobreposição.

## Repetir o mesmo horário

1. Escolha o primeiro horário livre.
2. Em **Repetir**, escolha o intervalo e a **quantidade de datas**.
3. Confira a lista. Uma data que não cabe mostra o motivo. Marque **Pular** nela ou escolha outro horário.
4. Confirme. O botão mostra quantos horários serão marcados.

Ao abrir uma data da série, você vê a posição dela, como "Data 3 de 10". Em **Remarcar** e **Cancelar horário**,
escolha **Só esta data** ou **Esta e as próximas**. Uma data remarcada sozinha não acompanha remarcações futuras da
série.

## No dia

1. Abra o compromisso e escolha **Registrar chegada** quando o paciente chegar.
2. O profissional escolhe **Iniciar atendimento**. O prontuário fica acessível para ele.
3. Ao terminar, o profissional escolhe **Encerrar atendimento**. O acesso termina junto, a menos que ele mude
   **Continuar acompanhando esta pessoa** para 30, 90 ou 180 dias.

Quem acompanha vê o prazo no alto da ficha e pode usar **Encerrar acompanhamento** quando quiser. A administração
vê todos os prazos em **Acessos e perfis** e pode encerrar antes.

**Registrar falta** aparece só depois do horário marcado. **Cancelar horário** pede um motivo da lista.

## Remarcar

Abra o compromisso, escolha **Remarcar** e um novo horário. A reserva antiga só é liberada quando a nova
está garantida.

## Lista de espera

Registre quem quer um horário antes do disponível. Quando surgir uma vaga, marque a partir da própria
lista. O sistema não escolhe quem passa na frente.

## Indicadores e configuração

**Indicadores** mostra ocupação, faltas e espera com o total usado no cálculo. **Configuração** aparece
para a administração: unidades, serviços, salas, disponibilidade e bloqueios.

## Ver os seus horários em outro calendário

Quem atende pode mostrar os próprios horários no Google Agenda, no Outlook ou no calendário do celular.

1. Abra **Segurança da conta** e, em **Agenda no seu calendário**, escolha **Criar endereço**.
2. Copie o endereço. Ele aparece só nessa hora.
3. No outro calendário, escolha assinar ou adicionar por URL.

Aparecem quando e onde, de 30 dias atrás a 180 dias à frente, e nunca o paciente nem o motivo. É só leitura: o que for marcado lá não
entra aqui. Cada calendário decide de quanto em quanto tempo relê, e alguns levam horas.

Trate o endereço como uma senha. **Trocar endereço** desliga o anterior, e **Desligar** acaba com ele.

## O que a recepção não vê

Prontuário, laudos, alergias, prescrições e pesquisa. O servidor recusa o acesso mesmo quando o endereço
é digitado à mão.
