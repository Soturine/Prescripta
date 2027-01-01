# Prescripta: un día en la clínica

## 00:00 Qué es Prescripta

Esto es Prescripta: un sistema abierto para clínicas en las que varias profesiones atienden a las mismas personas.

Es un proyecto educativo. No ha pasado por una validación clínica, y todas las personas que verá son inventadas.

> Un día en la clínica, con prescripciones más seguras  
> Proyecto educativo de código abierto. Solo datos ficticios.  
> Agenda, Registros, Portal, Farmacia, Finanzas, Investigación

## 00:14 Probarlo sin instalar nada

No necesita instalar nada para conocerlo. La demostración funciona entera en su navegador, en tres idiomas, con tema claro u oscuro.

Cada botón entra con una función de la clínica, y los recorridos muestran el camino paso a paso.

Vamos a seguir un día, con una paciente ficticia: Ana.

## 00:33 La paciente pide una cita

Desde el móvil, Ana entra en el portal de la clínica. Allí están sus citas y los documentos que el equipo ha compartido.

Elige el tipo de atención y una hora libre, y envía la petición. La hora queda reservada hasta que la clínica responda.

El portal nunca abre la historia clínica. Ana ve solo lo que se ha compartido, y el equipo puede retirarlo.

> Citas y documentos en el móvil  
> Hora reservada hasta la respuesta  
> Nunca abre la historia clínica

## 00:54 Recepción y agenda

En recepción, la agenda del día ya está abierta: quién viene, quién ha llegado y con qué profesional.

Las peticiones del portal llegan aquí. Con un clic se aprueba la cita, y el historial muestra lo que ha pasado.

Dar una cita no da acceso a la historia clínica. Para eso hay que participar en la atención de esa persona.

## 01:14 Registro por profesión

Cada profesión escribe en su propio modelo de registro. Este es el de fisioterapia, con dolor, función y plan.

Una vez firmado, el texto ya no cambia. Si hay un error, la corrección se añade al lado, con el motivo, y ambas versiones quedan visibles.

## 01:30 Un informe que llega en papel

Ana ha traído un informe antiguo. El médico adjunta el archivo, y el sistema lee el texto.

Separa posibles alergias y medicamentos, y muestra la frase y la página de donde sale cada uno. La diabetes es de la madre, así que queda fuera de la lista.

Nada entra solo en la ficha. El médico acepta la alergia, y lo que no ha marcado queda registrado como rechazado.

## 01:54 Una prescripción bloqueada

Ahora, la prescripción. El médico elige a Ana y Novalgina, un analgésico, e indica la dosis, la frecuencia y la vía.

La prescripción queda bloqueada. Ana tiene registrada una alergia a la dipirona, el principio activo de Novalgina. La aplicación está en español, pero el texto de la regla sigue en portugués.

Decide una regla fija, que da siempre la misma respuesta a los mismos datos. La inteligencia artificial puede explicarla, pero nunca cambia el resultado.

Y cuando falta información, avisa. Para Carlos, el sistema responde que no hay datos suficientes, en lugar de arriesgar una conclusión.

## 02:32 Farmacia, catálogo y existencias

La farmacia revisa el caso por su cuenta, registra una intervención y espera la respuesta de quien prescribió.

En el catálogo, cada medicamento muestra de dónde viene el dato y si alguien lo ha revisado. Lo que falta por revisar aparece como pendiente.

Los datos de otros sistemas pueden llegar en el estándar FHIR, y se aceptan uno por uno.

Y las existencias controlan guantes, gasas y otros materiales por lote y caducidad.

## 02:58 Cobros y pagos

De vuelta en recepción, la atención se convierte en un cobro. Se anota el pago, y el saldo de Ana queda a cero.

Nada se borra del historial: una corrección entra como una línea nueva. Y Prescripta solo anota lo que se ha pagado, no mueve dinero.

## 03:14 Dos clínicas, una cuenta

Esta psicóloga trabaja en dos clínicas con la misma cuenta. Al cambiar, cambian los pacientes, la agenda y los permisos.

## 03:22 Equipo, módulos e IA

En administración están el equipo, los módulos activos y los límites del plan. Administrar el sistema no da acceso clínico.

La inteligencia artificial externa viene apagada. Incluso sin ella, todo lo que ha visto sigue funcionando.

## 03:37 Investigación con datos sintéticos

Para quien investiga, hay estudios con protocolo, cohorte y análisis, hechos solo con datos sintéticos. Los resultados son exploratorios y no prueban causas.

## 03:47 Auditoría e informes

La auditoría guarda quién hizo qué, y cuándo.

El informe sale con un código de verificación, que permite comprobar si el archivo ha cambiado.

## 03:58 Cómo funciona por dentro

Por dentro, el camino es siempre el mismo. La pantalla habla con la API, y la API llama a los servicios, donde viven las reglas.

La base de datos comprueba la clínica en cada fila. Si el programa olvida un filtro, no entrega datos de otra.

La decisión vuelve con la evidencia que la sostiene, y puede convertirse en un informe. La inteligencia artificial queda al lado: explica, pero no decide.

> La petición entra  
> Pantalla: React y TypeScript  
> API: FastAPI, contratos verificados  
> Servicios y reglas: Python, sin IA en la decisión  
> PostgreSQL: Clínicas separadas fila a fila  
> La respuesta vuelve  
> Decisión: Bloquea, pide revisión o se abstiene  
> Evidencia: Regla, fuente y auditoría  
> Informe: PDF con código de verificación  
> IA de apoyo: Opcional. Explica con la fuente al lado y nunca cambia el resultado.

## 04:22 Cómo se verifica la calidad

Una versión solo se publica tras superar miles de pruebas: reglas, pantallas, accesibilidad, seguridad y recorridos completos en el navegador.

El proyecto también pone a prueba las herramientas de calidad que usa. Cuando encuentra un fallo en ellas, propone la corrección en su repositorio.

> 2.328: pruebas del servidor en PostgreSQL  
> 391: pruebas de la interfaz  
> 87: recorridos en un navegador real  
> Abierto: Resultados, fallos encontrados y lo que no se probó están en el repositorio.  
> Herramientas: Assertiva, Derivanta, diseño y ejecución de pruebas funcionales, todas de código abierto.

## 04:40 Instalarlo y seguir

Para usarlo en su ordenador, descargue el proyecto e inícielo con Docker. La guía explica cada paso, también sin Docker.

No use datos reales, ni decida un tratamiento con esto. Explore, cuestione y cuente lo que ha encontrado.

> Pruébelo, lea el código, participe  
> soturine.github.io/Prescripta/es  
> Proyecto educativo. No lo use para decidir un tratamiento.  
> `git clone https://github.com/Soturine/Prescripta`  
> `docker compose up --build`
