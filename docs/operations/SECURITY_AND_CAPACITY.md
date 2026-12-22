# Seguridad y capacidad de nexud

## Hallazgos de la revisión del código

| Prioridad | Hallazgo | Mitigación |
| --- | --- | --- |
| Alta | El procesamiento del formulario multipart empieza antes de que las rutas apliquen el máximo por archivo. Esto expone CPU, disco y memoria aun si el usuario no está autenticado. | Se limita el cuerpo al recibirlo, incluyendo peticiones sin longitud declarada. Cada proceso admite dos cargas de imágenes simultáneas por defecto y concede 45 segundos para recibir sus cuerpos. Los archivos conservan sus límites y la validación de imagen existente. |
| Alta | Dos rutas de imágenes ejecutaban procesamiento síncrono, consultas y almacenamiento en el bucle de eventos. Un proveedor de almacenamiento lento podía bloquear otras peticiones del proceso. | Los handlers síncronos se ejecutan en el pool de hilos. El cliente S3 tiene tiempos de conexión y lectura acotados, con hasta dos intentos. |
| Media | La web podía mostrarse dentro de marcos de otro sitio. | Las páginas web de entrada declaran `frame-ancestors 'none'`, `X-Frame-Options: DENY`, `base-uri 'none'`, `object-src 'none'` y `nosniff`. |
| Alta | Las versiones de Starlette, Python Multipart y Pillow tenían avisos de seguridad para entradas no confiables. Vite tenía avisos para su servidor de desarrollo, que no se ejecuta en la imagen productiva. | Se actualizan y fijan versiones corregidas, manteniendo FastAPI compatible con Starlette. |
| Alta para capacidad | Cada proceso podía abrir hasta quince conexiones de PostgreSQL y esperar treinta segundos por una conexión libre con los valores de SQLAlchemy. El sondeo de interacciones también cargaba los cuerpos de publicaciones y perfiles para comprobar acceso. | El pool queda en cinco conexiones más dos de desborde, con dos segundos de espera por defecto. Al agotarse responde 503 con `Retry-After`. El sondeo selecciona solo IDs aplicando las mismas reglas de acceso y distribuye el intervalo alrededor de cinco segundos, con espera creciente ante errores. |
| Alta para capacidad | En una consulta de Inicio sobre 10.000 publicaciones, PostgreSQL dedicó 918 ms a compilar el código del plan con JIT. Con JIT desactivado la misma consulta tardó 47 ms en ejecutarse. | Inicio consulta directamente el ámbito personal con las reglas de visibilidad vigentes y desactiva el JIT solo para esa transacción. |

El límite general del cuerpo de la API es 256 KiB. Espiritualidad admite hasta 3 MiB para conservar los máximos documentados de discursos y planes. Las rutas de imágenes admiten el tamaño configurado de sus archivos más 64 KiB de envoltorio de formulario. Los límites se aplican por proceso y deben complementarse con límites de tráfico en el ingreso para controlar clientes abusivos.

## Arquitectura para la siguiente etapa

Conservar el monolito modular. Servir HTTPS a través del proxy administrado y distribuir la carga entre réplicas del mismo contenedor. PostgreSQL sigue siendo la fuente de verdad para sesiones, permisos y datos. Usar Redis autenticado sobre TLS para las funciones operativas existentes y mantener el almacenamiento S3 privado. A futuro se pueden distribuir los recursos web versionados desde un CDN bajo el mismo dominio. Mantener fuera del caché compartido las páginas de sesión, las rutas de API y los archivos privados.

1. Preparar un entorno de preproducción separado con PostgreSQL, Redis, almacenamiento y correo de prueba. Usar dos procesos web y medir con 300 cuentas activas. Mantener la instancia gratuita actual para demostraciones. Para un servicio sostenido, usar instancias siempre activas y ajustar CPU y memoria con esta medición.
2. Para pasar a dos réplicas, ejecutar `alembic upgrade head` una vez como paso de release con conexión directa a PostgreSQL. Configurar `RUN_DB_MIGRATIONS=false` en los contenedores web solo después de automatizar ese paso. El piloto de una réplica conserva el arranque actual. Usar `WEB_CONCURRENCY` para fijar procesos por réplica y `/api/v1/health/ready` para comprobar el servicio.
3. Dimensionar conexiones como `réplicas × procesos × (DATABASE_POOL_SIZE + DATABASE_POOL_MAX_OVERFLOW)`. Con dos réplicas y dos procesos, el máximo de la app es 28 conexiones usando los valores predeterminados. Reservar conexiones para observabilidad y migraciones, y contrastar el total con el presupuesto real del proveedor. Dejar margen para coexistencia entre versiones durante el despliegue. Si se agrega un pooler externo, probar su modo de operación con SQLAlchemy y psycopg antes de usarlo. Mantener las migraciones en una conexión directa.
4. Medir latencia por ruta, errores 5xx/429, tiempos de espera del pool, CPU y memoria de la API, conexiones y consultas lentas en PostgreSQL, y latencia de Redis, SMTP y S3. Usar nombres de ruta y códigos. Excluir cuerpos, correos, cookies, tokens y URLs con datos privados de logs y monitoreo.
5. Agregar alertas y verificar restauración de backups. Repetir la prueba con datos sintéticos representativos durante al menos 30 minutos y picos de entrada, fotos y mensajería. Meta inicial para 300 cuentas activas durante carga sostenida: <1% de errores inesperados, p95 de Inicio inferior a 800 ms y p95 de interacciones inferior a 400 ms. Medir desde el ingreso de preproducción. Ajustar la infraestructura o las consultas antes de ampliar el tráfico cuando no se llegue a esas cifras.

## Riesgos abiertos

- El feed ordena por afinidad y antigüedad sobre el conjunto visible. Medir planes de ejecución con volúmenes crecientes y perfiles de interacción representativos antes de decidir si necesita un conjunto de candidatos acotado o una estrategia de lectura distinta.
- SMTP y las operaciones S3 todavía participan en flujos síncronos con la base de datos. Medir fallos de proveedor y ocupación del pool. Para desacoplar operaciones de escritura mediante un worker, registrar los trabajos pendientes en la misma transacción y garantizar reintentos idempotentes. Mantener la semántica de consumo de invitaciones y las reglas de acceso a fotos privadas.
- Validar en el proxy los límites por cliente y el encabezado usado para atribuir origen. Conservar los límites de identidad; verificar que los logs del proxy filtren parámetros con tokens. Probar el aislamiento de redes administrativas y de datos, TLS y restauración con la configuración efectiva del proveedor.
- Revisar con escáneres de dependencias y repetir la revisión de autorización cuando se amplíe el piloto. Esta revisión cubre los hallazgos descritos, y la capacidad del servicio actual depende del plan desplegado y de sus cuotas.

## Prueba local de capacidad

Usé PostgreSQL 17, dos procesos de Uvicorn y un generador HTTP en el mismo entorno de 2 vCPU. La base de prueba partió de las migraciones y contenía 300 cuentas con sesiones individuales, 10.000 publicaciones personales y 3.000 comentarios sintéticos. Simulé dos aperturas de Inicio por cuenta y sondeos cada 4 a 6 segundos; una de cada cinco cuentas consultó comentarios y una de cada veinte publicó texto. La rampa inicial fue de 8 segundos.

| Ejecución | Aperturas de Inicio correctas | p95 de apertura, incluyendo errores |
| --- | ---: | ---: |
| Después de limitar el pool, antes de optimizar la consulta de Inicio | 54 de 600 | 13.440 ms |
| Después de optimizar la consulta, pool predeterminado | 380 de 600 | 4.888 ms |
| Después de optimizar la consulta, pool de 24 conexiones totales y JIT desactivado para toda la sesión | 447 de 600 | 5.076 ms |

El escenario local excedió la capacidad con ambas configuraciones. Las respuestas 503 revelaron saturación del pool, y la prueba parcial excluyó transferencia de imágenes, SMTP, mensajería y un proxy de producción. El criterio de 300 cuentas activas queda pendiente de la prueba sostenida en infraestructura equivalente a producción. El servicio de Render Free conserva su plan y el JIT se desactiva solo para Inicio.

## Verificación antes de ampliar el piloto

La API confirma las transacciones antes de responder. En una prueba de regresión, forzar un fallo de confirmación devolvía HTTP 201 para una publicación que no se guardaba. La misma prueba ahora devuelve HTTP 500 y comprueba que la publicación no quedó registrada.

Las solicitudes que usan PostgreSQL esperan un turno asíncrono antes de entrar al pool de hilos. Esto permite que otras solicitudes terminen sus transacciones y liberen conexiones. Cada proceso admite hasta el tamaño del pool más el desborde configurado. Si se agota la espera, responde 503 con `Retry-After`. El chat distribuye sus sondeos y aumenta la espera cuando recibe errores temporales.

La prueba mixta local usó PostgreSQL 17, Redis, un proceso de Uvicorn, archivos locales y un generador en el mismo entorno de 2 vCPU. La base contenía 300 cuentas sintéticas, 10.000 publicaciones y 3.000 comentarios. Las dos rondas combinaron sesión, Inicio, sugerencias, reacciones y comentarios, chat, lectura de fotos y publicaciones con texto y fotos. Las cuentas se incorporaron durante 15 segundos y la simulación usó pausas de 4 a 6 segundos entre ciclos. Si una apertura de Inicio falló, se omitieron las consultas de interacciones de esa página, por lo que los totales difieren.

| Cuentas simuladas | Solicitudes exitosas antes | Solicitudes exitosas después | p95 de Inicio antes → después, incluyendo errores |
| --- | ---: | ---: | ---: |
| 100 | 612 de 856 | 1.004 de 1.004 | 5.301 ms → 230 ms |
| 300 | 472 de 2.194 | 1.736 de 2.454 | 12.511 ms → 2.450 ms |

La ronda de 300 cuentas todavía produjo 503. Con dos procesos en el mismo entorno, Inicio respondió correctamente a 176 de 300 solicitudes y su p95 subió a 11.322 ms. Para validar 300 cuentas para producción, repetir la prueba mixta durante 30 minutos desde fuera de la API de preproducción, con almacenamiento privado S3, SMTP de prueba y métricas de sus proveedores. Comprobar también el registro por invitación desde una red compartida. El límite vigente es de cinco intentos de registro por IP y por hora.
