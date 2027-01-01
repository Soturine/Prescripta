# Inicio rápido

Elija un camino. Docker es el más sencillo para evaluar el proyecto. La instalación sin Docker es mejor para modificar el
código. En ambos casos, use solo datos ficticios.

## Evaluar con Docker

Necesita Docker con Compose v2.

```bash
git clone https://github.com/Soturine/Prescripta.git
cd Prescripta
docker compose up --build
```

| Qué | Dirección |
| --- | --- |
| Aplicación | <http://localhost:8080> |
| Documentación de la API | <http://localhost:8000/docs> |
| Listo para recibir tráfico | <http://localhost:8000/ready> |

Compose funciona sin `.env`. Copie `.env.example` a `.env` solo si quiere cambiar puertos u opciones. Los puertos se
publican únicamente en `127.0.0.1`.

Para detenerlo y conservar los datos, use `docker compose down`. Para borrar también la base de datos de demostración, use
`docker compose down --volumes`.

## Ejecutar sin Docker

Necesita Python 3.12 o posterior y Node.js 24 o posterior.

En Windows:

```powershell
.\scripts\prescripta.ps1 setup
.\scripts\prescripta.ps1 start --open
```

En Linux o macOS:

```bash
./scripts/prescripta.sh setup
./scripts/prescripta.sh start --open
```

Si Windows rechaza el script, ejecute
`powershell -ExecutionPolicy Bypass -File scripts\prescripta.ps1 setup`.

| Qué | Dirección |
| --- | --- |
| Aplicación | <http://127.0.0.1:5173> |
| Documentación de la API | <http://127.0.0.1:8000/docs> |

`Ctrl+C` detiene los dos procesos. Los demás comandos están en la
[instalación local](../getting-started/local-setup.md), en portugués.

## Iniciar sesión

La pantalla de inicio de sesión muestra los perfiles de demostración y rellena la contraseña con un clic. Para empezar por
el recorrido clínico, use `medico@prescripta.local` con la contraseña `Medico@12345`. Las cuentas son públicas, existen solo
en la base de datos de demostración y están en la [tabla de perfiles](../../README.es.md#perfiles-de-demostración).

Después, siga con el [primer acceso](getting-started.md). Si algo falla, consulte la
[solución de problemas](../setup/troubleshooting.md), en portugués.
