# Agenda

La pantalla **Agenda** reúne las citas, las llegadas y las visitas del centro. Lo que puede hacer depende de su perfil. Las
reglas completas están en [agenda y atención](../product/clinic-operations.md), en portugués.

![Agenda del día con dos profesionales y citas ficticias](../assets/current/es-ES/schedule.webp)

## Ver la agenda

- **Día** muestra una columna por profesional. **Semana** y **Lista** ayudan con periodos más largos.
- **Ir a la fecha** le lleva a cualquier día. La dirección de la página guarda el día y la vista.
- La zona gris es tiempo sin consulta. La línea horizontal marca la hora actual.
- Las horas están en la zona horaria del centro, indicada junto a los filtros.

## Dar una cita

1. Elija **Dar cita**.
2. Busque al paciente por el nombre. Si no existe, elija **Registrar paciente** y escriba el nombre y la fecha de nacimiento.
   Después, elija el servicio y el profesional.
3. Elija una de las horas libres. El sistema solo muestra las que caben en la disponibilidad.
4. Reserve una sala si la necesita. La casilla **El paciente quiere recordatorio** anota lo que desea la persona. El aviso
   solo se envía si ella activa un canal en el [portal](portal-for-patients.md#cuenta).
5. Confirme.

Si otra persona ocupa la hora antes, usted ve el conflicto y sigue en el formulario. Una **cita forzada** no tiene en cuenta
la disponibilidad semanal, pero no permite solapamientos.

## Repetir la misma hora

1. Elija la primera hora libre.
2. En **Repetir**, elija el intervalo y el **número de fechas**.
3. Revise la lista. Si una fecha no cabe, se muestra el motivo. Marque **Omitir** en ella o elija otra hora.
4. Confirme. El botón indica cuántas citas se van a dar.

Al abrir una fecha de la serie, se ve su posición, por ejemplo «Fecha 3 de 10». En **Reprogramar** y **Cancelar cita**, elija
**Solo esta fecha** o **Esta y las siguientes**. Una fecha reprogramada por separado no sigue los cambios posteriores de la
serie.

## El día de la cita

1. Abra la cita y elija **Registrar llegada** cuando llegue el paciente.
2. El profesional elige **Iniciar visita**. Desde ese momento puede abrir la historia clínica.
3. Al terminar, el profesional elige **Finalizar visita**. El acceso termina a la vez, salvo que cambie **Seguir atendiendo a
   esta persona** a 30, 90 o 180 días.

Quien sigue al paciente ve el plazo en la parte superior de la ficha y puede usar **Finalizar seguimiento** cuando quiera.
Administración ve todos los plazos en **Accesos y perfiles** y puede terminarlos antes.

**Registrar ausencia** aparece solo después de la hora de la cita. **Cancelar cita** pide un motivo de la lista.

## Reprogramar

Abra la cita, elija **Reprogramar** y una hora nueva. La reserva anterior solo se libera cuando la nueva está asegurada.

## Lista de espera

Anote a quien quiera una cita antes de la disponible. Cuando quede un hueco, dé la cita desde la propia lista. El sistema no
elige a quién le toca antes.

## Indicadores y configuración

**Indicadores** muestra la ocupación, las ausencias y la espera, con el total usado en el cálculo. **Configuración** aparece
para administración: centros, servicios, salas, disponibilidad y bloqueos.

## Ver sus citas en otro calendario

Quien atiende puede mostrar sus propias citas en Google Calendar, en Outlook o en el calendario del móvil.

1. Abra **Seguridad de la cuenta** y, en **Agenda en su calendario**, elija **Crear dirección**.
2. Copie la dirección. Aparece solo en ese momento.
3. En el otro calendario, elija suscribirse o añadir por URL.

Se ve cuándo y dónde, desde 30 días atrás hasta 180 días adelante, y nunca el paciente ni el motivo. Es solo lectura: lo que se
anote allí no entra aquí. Cada calendario decide cada cuánto vuelve a leer, y algunos tardan horas.

Trate la dirección como una contraseña. **Cambiar dirección** anula la anterior y **Desactivar** la elimina.

## Lo que recepción no ve

La historia clínica, los informes, las alergias, las prescripciones y la investigación. El servidor deniega el acceso aunque
se escriba la dirección a mano.
