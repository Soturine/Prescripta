<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/logo-dark.png">
  <img src="docs/assets/readme/logo-light.png" alt="Prescripta" width="300">
</picture>

**Gestión de clínicas con varias profesiones, y una comprobación de prescripciones que dice lo que no sabe.**

[**Probar en el navegador**](https://soturine.github.io/Prescripta/demo/?lang=es-ES) | [**Ver el vídeo**](https://soturine.github.io/Prescripta/es/#video) | [Instalar](#instalar) | [Documentación](#documentación) | [Para quien evalúa el proyecto](#para-quien-evalúa-el-proyecto)<br>
[Ler em português](README.md) | [Read in English](README.en.md)

[![CI](https://github.com/Soturine/Prescripta/actions/workflows/ci.yml/badge.svg)](https://github.com/Soturine/Prescripta/actions/workflows/ci.yml)
[![Security](https://github.com/Soturine/Prescripta/actions/workflows/security.yml/badge.svg)](https://github.com/Soturine/Prescripta/actions/workflows/security.yml)
[![Container](https://github.com/Soturine/Prescripta/actions/workflows/container.yml/badge.svg)](https://github.com/Soturine/Prescripta/actions/workflows/container.yml)
[![Licencia Apache 2.0](https://img.shields.io/badge/licencia-Apache--2.0-143d8d)](LICENSE)

</div>

Prescripta es un proyecto educativo de código abierto para clínicas en las que psicología, fisioterapia, medicina, farmacia y
enfermería atienden a las mismas personas. Reúne agenda, registros de visitas, portal del paciente, cobros y existencias. Cuando
alguien prescribe un medicamento, comprueba alergia, dosis e interacción, muestra la regla usada y avisa si falta información.

<p align="center">
  <a href="https://soturine.github.io/Prescripta/es/#video"><img src="docs/assets/readme/es-ES/video.webp" width="760" alt="Vídeo narrado: un día en la clínica, con una prescripción bloqueada por alergia"></a>
</p>

<p align="center">
  <a href="https://soturine.github.io/Prescripta/es/#video"><b>Vea el vídeo narrado en español</b></a>
</p>

Un día en la clínica, 4 min 56 s con subtítulos y capítulos. También puede [descargar el archivo](https://github.com/Soturine/Prescripta/releases/download/media-2.1.0/prescripta-tour.es-ES.mp4) o [leer la transcripción](docs/assets/video/es-ES/transcript.md).

<p align="center">
  <a href="https://soturine.github.io/Prescripta/demo/?lang=es-ES"><b>Abra la demostración</b></a> y entre como recepción, psicología, farmacia, medicina o paciente, con recorridos que muestran el camino.<br>Son unos 20 MB la primera vez, y lo que haga desaparece al recargar.
</p>

> [!WARNING]
> **No lo use con pacientes.** Prescripta no es un producto sanitario, no tiene validación clínica ni
> regulatoria y no emite recetas válidas. Use solo datos ficticios.

## Para quién está pensado

| Quién | Qué encuentra |
| --- | --- |
| Consulta de psicología | Agenda, registro propio de la profesión y un registro restringido que solo se abre para quien lo custodia. El módulo de medicamentos se puede desactivar. |
| Clínica con varias profesiones | Cada profesión escribe en su modelo. Quien da las citas no ve la historia clínica. |
| Farmacia clínica | Intervenciones con respuesta de quien prescribió, y un catálogo con fuentes y pendientes a la vista. |
| Recepción y gestión | Peticiones del portal, cobros, liquidaciones, existencias por lote, equipo, módulos y límites del plan. |
| Paciente | Citas, documentos compartidos y peticiones, en el móvil y con cuenta aparte. |
| Investigación y auditoría | Estudios solo con datos sintéticos y el historial de quién hizo qué. |

## En pocas palabras

Imagine que alguien es alérgico al ibuprofeno y recibe una receta con el nombre de una marca. Quien lee la marca
puede no darse cuenta de que es el mismo medicamento. Prescripta lo detecta, lo bloquea y muestra de dónde ha salido
la información.

Los sistemas de este tipo suelen fallar de dos maneras. O avisan demasiado y las personas dejan de leer: los estudios miden
entre un [46 % y un 96 % de alertas ignoradas](docs/benchmark/external-references-2026-12.md#segurança-de-medicamentos). O
se quedan en silencio cuando falta información, y el silencio parece una aprobación. Prescripta sigue tres reglas:

- **Un dato que falta aparece como un dato que falta.** Un nombre no reconocido, una unidad ausente o una alergia
  sin informar nunca se convierten en un resultado favorable.
- **Todo aviso tiene regla, fuente y versión.** El resultado se guarda con los datos usados, y el informe lee ese
  registro en lugar de recalcular.
- **La inteligencia artificial no decide.** Puede explicar un resultado ya calculado o proponer elementos para
  revisar. El riesgo, la dosis y el bloqueo salen del código.

Con el catálogo de demostración, la respuesta favorable no aparece: ningún especialista ha validado las reglas, y
el sistema lo trata como falta de cobertura.

## Un ejemplo de principio a fin

Todos los nombres siguientes son inventados.

1. Recepción da una cita a Ana Exemplo. Ve la agenda, pero no la historia clínica.
2. El médico inicia la visita y obtiene acceso temporal a la historia clínica sintética de Ana.
3. Adjunta un informe en PDF. El sistema propone «alergia: ibuprofeno» y muestra la frase y la página de donde lo ha
   sacado. «Madre con diabetes» queda fuera, porque no se refiere a la paciente.
4. El médico acepta solo la alergia. Los demás elementos quedan registrados como rechazados.
5. Comprueba Ibuvida, una marca ficticia de ibuprofeno. La prescripción queda bloqueada.
6. El resultado muestra la alergia, la regla, la fuente y lo que todavía no se sabe de la paciente.
7. La auditoría guarda quién hizo qué, sin copiar nombres ni datos clínicos en el evento.

### Las tres pantallas que cuentan la historia

**1. Se lee el informe y una persona elige qué aceptar.** Cada elemento muestra la frase y la página de origen.

<img src="docs/assets/readme/es-ES/document-review.webp" width="676" alt="Elementos encontrados en un informe ficticio; la alergia al ibuprofeno está marcada, con el fragmento y la página de origen">

**2. La alergia aceptada bloquea el medicamento,** aunque se prescriba por el nombre de la marca.

<img src="docs/assets/readme/es-ES/blocked.webp" width="620" alt="Prescripción bloqueada: Ibuvida para Ana Exemplo, nivel crítico, con la lista de acciones necesarias">

**3. Cuando falta información, el sistema lo dice.** La franja partida indica que no ha habido conclusión.

<img src="docs/assets/readme/es-ES/missing-data.webp" width="620" alt="Datos insuficientes: Metfor para Ana Exemplo, con la lista de lo que hay que completar">

En medio minuto: entra el informe, una persona acepta la alergia, y la receta con el nombre de la marca queda bloqueada.

<p align="center">
  <img src="docs/assets/readme/es-ES/demo.gif" width="760" alt="Se adjunta un informe ficticio, se acepta la alergia al ibuprofeno y la prescripción de ibuprofeno queda bloqueada">
</p>

### El resto de la clínica

| | |
| :---: | :---: |
| <img src="docs/assets/current/es-ES/schedule.webp" width="400" alt="Agenda del día por profesional"><br>Agenda del día por profesional | <img src="docs/assets/current/es-ES/clinical-record.webp" width="400" alt="Registro firmado de fisioterapia"><br>Registro firmado de fisioterapia |
| <img src="docs/assets/current/es-ES/portal-phone.webp" width="400" alt="Portal del paciente en el móvil"><br>Portal del paciente en el móvil | <img src="docs/assets/current/es-ES/finance-charge.webp" width="400" alt="Cobro y pago"><br>Cobro y pago |
| <img src="docs/assets/current/es-ES/pharmacy.webp" width="400" alt="Intervención de farmacia"><br>Intervención de farmacia | <img src="docs/assets/current/es-ES/research-workspace.webp" width="400" alt="Estudio con datos sintéticos"><br>Estudio con datos sintéticos |

Hay 46 pantallas en cada idioma, con tema oscuro, tableta y móvil: vea la [galería en el sitio](https://soturine.github.io/Prescripta/es/#screens) o los [archivos](docs/assets/current/). Todas salen del sistema real, mediante un [script](docs/assets/README.md). Las explicaciones de las reglas siguen en portugués, y las pantallas lo avisan.

## Para quien evalúa el proyecto

**Tecnologías:** Python, FastAPI, SQLAlchemy, PostgreSQL, React, TypeScript, Tailwind, Docker y GitHub Actions.

| Qué ver | Dónde está |
| --- | --- |
| Reglas de negocio fuera de la ruta y de la pantalla | [Orquestador](backend/app/services/clinical_decision_orchestrator.py) y [decisiones de arquitectura](docs/architecture/decisions.md) |
| Concurrencia resuelta en la base de datos | [Conflictos reales entre conexiones](backend/tests/test_cds_idempotency_concurrency_pg.py) y la [protección contra la doble reserva](docs/architecture/decisions.md#adr-014--o-banco-impede-a-dupla-reserva) |
| Seguridad y privacidad | [Autorización por objeto](backend/app/services/object_authorization.py) y [modelo de amenazas](docs/security/threat-model.md) |
| Varias clínicas en la misma base de datos | [Una política de fila en cada tabla con propietario](docs/architecture/decisions.md#adr-029--o-banco-protege-tudo-o-que-tem-dono), [probada tabla por tabla](backend/tests/test_row_level_security.py) |
| Portal del paciente sin atajos a la historia clínica | [Solo aparece lo que alguien ha compartido](docs/architecture/decisions.md#adr-040--só-aparece-o-que-alguém-liberou), con [intentos de acceso cruzado](backend/tests/test_portal_content.py) |
| Dinero en asientos que no se borran | [El libro de la clínica solo crece](docs/architecture/decisions.md#adr-043--o-livro-da-clínica-só-cresce), con [pagos simultáneos en PostgreSQL](backend/tests/test_finance.py) |
| Lectura de documentos medida | [Aciertos y errores por tipo de página](docs/validation/document-reading.md), del PDF limpio al escaneo sucio |
| Límites para la IA | [El contexto del paciente no sale hacia una IA externa](docs/architecture/decisions.md#adr-017--contexto-de-paciente-não-sai-para-ia-externa) |
| Rendimiento medido | [Lista de informes: el 95 % de las respuestas en hasta 31 ms](docs/performance/http-benchmark.md) |
| Pruebas que demuestran que fallan | [Protecciones rotas a propósito](docs/audits/saas-evolution/DOGFOOD.md#controles-negativos) |
| Lo que todavía no está bien | [Limitaciones](docs/product/known-limitations.md) y [riesgos aceptados](docs/security/accepted-risks.md) |

Son más de 2300 pruebas en el servidor, 391 en la interfaz y 87 recorridos en el navegador, que la
[CI](https://github.com/Soturine/Prescripta/actions) repite con cada cambio. La
[demostración](docs/product/browser-demo.md) ejecuta la misma API en el navegador y se prueba en Chromium, Firefox y WebKit.

## Qué incluye

La interfaz funciona en portugués, inglés y español, en tema claro y oscuro, en el ordenador y en el móvil. Se instala
como aplicación sin guardar pacientes ni agenda en el dispositivo. Sin red, una acción falla al momento en lugar de enviarse
después sin que nadie la vea. Ctrl+K abre una pantalla o un paciente desde el teclado.
El estado real de cada función, con su límite y la prueba que la cubre, está en la
[matriz de capacidades](docs/product/capability-matrix.md). Las [guías esenciales](docs/es/README.md) están en español; el
resto de la documentación está en portugués.

<details>
<summary>Ver todas las pantallas y para qué sirve cada una</summary>

### Atención y seguridad

| Pantalla | Para qué sirve |
| --- | --- |
| [Agenda](docs/es/schedule.md) | Dar y reprogramar citas, registrar llegadas y ausencias, lista de espera y series que se repiten. La base de datos impide dos reservas a la misma hora. |
| [Registros de visitas](docs/es/records.md) | El formulario de cada profesión, con una firma que impide cambiar el texto. El registro restringido de psicología solo se abre para quien tiene su custodia. Los modelos ya preparados entran con [un archivo](docs/interoperability/extending.md), como borrador. |
| [Portal del paciente](docs/user-guide/patient-portal.md) | Invitar a quien entra, compartir cada documento y responder solicitudes. El paciente tiene [dirección y cuenta propias](docs/es/portal-for-patients.md). |
| [Finanzas](docs/user-guide/finance.md) | Crear el cargo de una visita, cobrar por partes, devolver y cerrar el mes. El historial no se borra. Por el sistema no pasa dinero. |
| [Pacientes](docs/user-guide/patients.md) | Perfil, cronología y equipo. Solo se abre para quien tiene una relación asistencial. |
| [Informes y documentos clínicos](docs/user-guide/clinical-documents.md) | Leer un PDF, un texto o una página escaneada y aceptar elemento por elemento, con el fragmento de origen. |
| Medicamentos | Catálogo brasileño por principio activo, marcas, políticas de dosis y cola de revisión. Solo sirve de referencia para Brasil. |
| [Comprobación clínica](docs/user-guide/prescription-check.md) | Dosis, alergia, interacción, enfermedad, edad y cobertura en un solo resultado. |
| [Farmacia clínica](docs/user-guide/pharmacy.md) | Registrar intervenciones y revisar excepciones con un segundo profesional. |
| [Conciliación](docs/user-guide/medication-reconciliation.md) | Importar JSON, CSV o una parte de FHIR R4 y decidir sobre cada diferencia. |
| [Conexiones](docs/interoperability/connecting.md) | Permitir que otro sistema lea, envíe datos para revisar o pregunte antes de firmar, por un plazo y con aprobación. También puede recibir avisos firmados de que algo ha cambiado, sin el dato. |
| [Protocolos](docs/user-guide/protocols.md) | Pasos educativos de emergencia, con registro de su ejecución. |

### Evidencia, investigación y gobernanza

| Pantalla | Para qué sirve |
| --- | --- |
| [Evidencia](docs/user-guide/evidence.md) | Fuentes con versión y vínculos explícitos con las reglas. |
| [Investigación y RWE](docs/user-guide/research/README.md) | Estudios con datos sintéticos: cohorte, exclusiones, calidad y comparación. Sin conclusiones causales. |
| Informes | PDF, JSON y CSV generados a partir del registro de la decisión, con código de verificación. |
| [Auditoría](docs/user-guide/audit.md) | Eventos con filtros, perfil y recurso. |
| [IA de apoyo](docs/user-guide/ai-assistant.md) | Proveedor, modelo y clave, que solo configura administración. |
| [Organización](docs/user-guide/organization.md) | Invitaciones, módulos y límites de cada clínica. Quien trabaja en dos cambia desde el menú, y los datos no se mezclan. |
| [Plataforma](docs/operations/organizations.md) | Para quien mantiene la instalación: crear y suspender clínicas, sin ver pacientes. |
| [Seguridad de la cuenta](docs/user-guide/account-security.md) | Segundo factor, códigos de recuperación y otras sesiones. |

</details>

## Instalar

### Con Docker

Necesita Docker con Compose v2.

```bash
git clone https://github.com/Soturine/Prescripta.git
cd Prescripta
docker compose up --build
```

Abra <http://localhost:8080>. La documentación de la API está en <http://localhost:8000/docs>. Para detenerlo, use
`docker compose down`.

### Sin Docker

Necesita Python 3.12 o posterior y Node.js 24 o posterior.

```powershell
# Windows
.\scripts\prescripta.ps1 setup
.\scripts\prescripta.ps1 start --open
```

```bash
# Linux o macOS
./scripts/prescripta.sh setup
./scripts/prescripta.sh start --open
```

El [inicio rápido](docs/es/quickstart.md) explica los dos caminos. Los puertos, las variables y los demás comandos están en
la [instalación local](docs/getting-started/local-setup.md). Si algo falla, consulte la
[solución de problemas](docs/setup/troubleshooting.md).

## Perfiles de demostración

La pantalla de inicio de sesión muestra estas cuentas y rellena la contraseña con un clic. Son públicas y existen solo
en la base de datos de demostración.

| Perfil | Correo electrónico y contraseña | Empiece por |
| --- | --- | --- |
| Medicina | `medico@prescripta.local`<br>`Medico@12345` | Pacientes y comprobación |
| Recepción | `recepcao@prescripta.local`<br>`Recepcao@12345` | Agenda |
| Enfermería | `enfermagem@prescripta.local`<br>`Enfermagem@12345` | Protocolos |
| Fisioterapia | `fisioterapia@prescripta.local`<br>`Fisioterapia@12345` | Registros de visitas |
| Farmacia | `farmacia@prescripta.local`<br>`Farmacia@12345` | Intervenciones |
| Investigación | `pesquisa@prescripta.local`<br>`Pesquisa@12345` | Estudios |
| Auditoría | `auditor@prescripta.local`<br>`Auditor@12345` | Eventos |
| Administración | `admin@prescripta.local`<br>`Admin@12345` | Accesos e IA |

La paciente ficticia entra en `/portal/demo`, con `ana@portal.local` y `Portal@12345`.

El menú cambia según el perfil, y el servidor comprueba cada acceso. Elija español en la cabecera y siga la guía de
[primer acceso](docs/es/getting-started.md).

## Cómo funciona

```mermaid
flowchart LR
    A[Navegador<br>React y TypeScript] -->|cookie HttpOnly| B[API FastAPI<br>comprueba permiso y relación]
    B --> C[Reglas en Python<br>dosis, alergia, interacción, cobertura]
    C --> D[(Registro de la decisión<br>datos, reglas, fuentes y hash)]
    D --> E[Pantalla, informe y auditoría]
    D -.->|solo lectura| F[IA opcional<br>explica o propone]
    F -.->|propuesta| G[Una persona revisa]
    G --> D
```

- **Las reglas están en un solo lugar.** Ni la ruta ni la pantalla calculan el riesgo. El
  [orquestador](docs/architecture/decisions.md) es la única autoridad de la decisión.
- **El registro es la fuente del informe.** La decisión, los eventos y los datos usados se guardan en la misma
  transacción y se verifican mediante hash.
- **El contexto del paciente no sale hacia una IA externa.** El
  [gateway](docs/architecture/decisions.md#adr-017--contexto-de-paciente-não-sai-para-ia-externa) lo rechaza antes de
  llegar a la red. Sin IA configurada, todo sigue funcionando.
- **PostgreSQL es la base de datos de referencia.** SQLite sirve solo para el desarrollo local.

Los detalles están en la [arquitectura](docs/architecture/overview.md), el
[modelo de amenazas](docs/security/threat-model.md) y el
[registro de peligros clínicos](docs/security/clinical-safety-hazard-log.md).

## Lo que no hace

- No atiende a personas reales, no emite recetas y no se conecta a hospitales ni a la RNDS o el SNCR, los sistemas
  nacionales de Brasil.
- No cubre todos los medicamentos: el catálogo tiene unas pocas decenas de sustancias. Es brasileño y solo sirve de
  referencia para Brasil.
- Se comunica con otros sistemas en FHIR R4 y CDS Hooks, sin certificado de conformidad y probado solo con simuladores. SMART
  App Launch funciona únicamente para pruebas locales, y el adaptador OMOP CDM 5.4 es parcial.
- No lee textos manuscritos. Las páginas impresas y escaneadas se leen en el propio servidor, y hay que revisar cada cifra.
- No mueve dinero, no emite facturas y no factura a aseguradoras. Finanzas anota lo que ya se ha pagado, y la
  suscripción al propio sistema es simulada o pasa por Stripe en modo de prueba.
- SMS y WhatsApp son simulados: no sale ningún mensaje. La invitación, la contraseña nueva y los avisos del portal se envían
  por correo solo si la instalación tiene un servidor configurado.

Las [limitaciones conocidas](docs/product/known-limitations.md) recogen la lista completa. El contexto
regulatorio está en las [referencias externas](docs/benchmark/external-references-2026-12.md).

## Pruebas

```powershell
.\scripts\prescripta.ps1 test      # lint, tipos, pruebas y cobertura
cd frontend
npm run test:e2e                   # navegador real
```

La CI también ejecuta todo el backend en PostgreSQL, con conflictos reales entre conexiones, además de accesibilidad
con axe, comparación visual, contrato OpenAPI, ensayo de copia de seguridad y análisis de dependencias, secretos e
imágenes. Una prueba superada demuestra que el software hace lo especificado, no que la especificación sirva
para atender a nadie. Consulte los [controles](docs/testing/ci-and-release-gates.md).

## Documentación

Las [guías esenciales](docs/es/README.md) están en español. El [índice completo](docs/README.md), en portugués, lo
organiza todo por público y tema. Para contribuir, lea [CONTRIBUTING.md](CONTRIBUTING.md). Para informar de una
vulnerabilidad, siga [SECURITY.md](SECURITY.md). Los cambios de cada versión están en el [CHANGELOG](CHANGELOG.md), y lo
que viene después, en la [hoja de ruta](docs/ROADMAP.md).

## Licencia

[Apache License 2.0](LICENSE). Las tipografías y los iconos mantienen
[sus propias licencias](docs/assets/credits.md). Aquí no se distribuye contenido de SNOMED CT, LOINC, RxNorm ni de
bases de datos comerciales.
