# Primer acceso

## Objetivo y acceso

Entrar en el entorno, conocer el alcance de la cuenta y llegar a la primera tarea autorizada. Necesita una cuenta activa. La
página inicial depende de los permisos asignados a su perfil profesional.

## Pasos

1. Abra `/login`, introduzca una cuenta de la [tabla pública de perfiles de demostración](../../README.es.md#perfiles-de-demostración)
   y elija **Iniciar sesión**.
2. Compruebe su nombre, su perfil y su organización en la cabecera.
3. Elija **Español (España)** en el selector de idioma.
4. Abra **Vista general** y vea los accesos directos disponibles para su perfil.
5. En las demostraciones, use solo pacientes y medicamentos sintéticos.

## Quien abre una clínica nueva

La página inicial de quien administra muestra **Primeros pasos de la clínica**: invitar al equipo, registrar el lugar y un
servicio, definir los horarios de quien atiende, publicar las condiciones del portal, confirmar el correo y activar el segundo
factor. Cada paso queda listo cuando el trabajo se ha hecho de verdad, en cualquier orden, y solo aparecen los de los módulos
activos.

La cuenta de administración no abre historias clínicas. Quien administra y además atiende necesita una segunda cuenta, con otro
correo.

## Ejemplo y errores frecuentes

Un médico puede empezar por **Pacientes** o por **Comprobación clínica**. En auditoría, es posible que solo se vean los
indicadores y los eventos. Si las credenciales no son válidas, el mensaje no revela si la cuenta existe. **Acceso denegado**
indica que falta un permiso o que el recurso queda fuera de su alcance. No es un fallo del navegador.

## Datos, auditoría y autoridad

El idioma elegido se guarda solo en el navegador. El servidor valida la sesión y los permisos, y su respuesta es la que
vale. Los intentos de acceso sujetos a control de abuso y los eventos de seguridad pueden quedar auditados. La IA no
interviene en la autenticación.

## Limitaciones

Las credenciales documentadas pertenecen solo a los datos de demostración locales y nunca deben reutilizarse en otro
entorno. No comparta cuentas de producción. Si su perfil no es el correcto, hable con administración en lugar de intentar
saltarse la restricción.
