# Arquitectura

## Enfoque
Monorepo con límites modulares claros. Comenzar con una aplicación modular y pocos despliegues; no adoptar microservicios distribuidos prematuramente. La separación lógica de dominios no autoriza a un módulo a escribir directamente en las tablas privadas de otro.

## Stack de la primera versión ejecutable
- API: Python 3.12, FastAPI y Pydantic Settings.
- Persistencia: PostgreSQL 17, SQLAlchemy 2 y Alembic.
- Cache/infraestructura: Redis 7, obligatorio en el entorno local de esta etapa.
- Web: React 19, TypeScript 5 y Vite 6.
- Pruebas: Pytest.
- Entorno: Docker Compose v2.

Las versiones exactas se mantienen en `apps/api/pyproject.toml`, `apps/web/package.json` y `docker-compose.yml`.

## Servicios implementados
- `web`: interfaz React servida por Vite en desarrollo.
- `api`: API FastAPI.
- `db`: PostgreSQL con volumen persistente.
- `redis`: Redis con persistencia AOF y volumen persistente.
- `media_data`: volumen privado para archivos de imágenes en desarrollo local; producción usa un bucket S3-compatible privado.

PostgreSQL y Redis se mantienen en la red interna de Docker Compose y no publican puertos al host. La API espera a que ambos servicios estén saludables antes de iniciar.

## Uso inicial de Redis
Redis forma parte obligatoria de la infraestructura inicial, pero no se incorpora como dependencia funcional de los módulos de producto. En esta etapa solo se comprueba su conectividad mediante `PING` en `GET /api/v1/health/ready`.

No se implementan colas, workers, sesiones, caché de negocio ni pub/sub. La adopción de esos patrones requiere una necesidad y una decisión específicas.

## Módulos y capacidades de producto previstas
Los límites de dominio conceptuales son Identity, Community, Social, Trust & Safety y Notifications. El MVP también contempla chat bajo modalidad `request` y aportes voluntarios bajo modalidad `both`, según D-015 y D-016. Estas capacidades no están implementadas en la primera versión ejecutable y sus detalles deben especificarse antes de desarrollarlas.

## Identidad, autenticación y membresía
Identity administra cuentas internas, credenciales locales, identidades externas vinculadas y sesiones. La autenticación web tendrá dos métodos: correo electrónico/contraseña y Google mediante OpenID Connect (D-018). Google es un proveedor de identidad, no una prueba de membresía.

Las sesiones web usarán cookie `HttpOnly` con identificador opaco. El backend generará el identificador con aleatoriedad criptográfica, persistirá únicamente su hash en PostgreSQL y validará la sesión en cada petición protegida. La cookie tendrá `Secure` en HTTPS, `HttpOnly`, `SameSite=Lax`, `Path=/` y no tendrá atributo `Domain`. El prefijo `__Host-` se reservará para entornos compatibles con sus requisitos.

Las sesiones tendrán expiración y revocación del lado servidor. El logout invalidará la sesión antes de borrar la cookie. Las operaciones que modifican estado deberán validar el origen y usar una defensa CSRF explícita. No se guardarán credenciales de sesión en `localStorage` ni `sessionStorage`.

PostgreSQL será el almacén inicial de sesiones. Redis no se utilizará para sesiones, de acuerdo con D-013.

La elegibilidad comunitaria se modelará separadamente de la cuenta y la autenticación. La cédula de miembro será un requisito obligatorio para participar en FaceSud, pero la verificación queda diferida hasta disponer de un procedimiento y fuentes de datos legítimos. No se presume integración institucional ni se almacenará el número de cédula hasta aprobar su necesidad, protección y ciclo de vida.

## Comunicación y contratos
REST para operaciones síncronas. FastAPI publica OpenAPI. Los contratos actualmente implementados se describen en [API_CONTRACTS.md](API_CONTRACTS.md). No se incorpora Kafka ni RabbitMQ.

## Diagrama de ejecución local
Navegador → Vite/React → FastAPI → PostgreSQL y Redis.

La API también recibe comprobaciones de salud. El módulo Media usa almacenamiento local privado en desarrollo y un adaptador S3-compatible en producción; los archivos nunca se sirven desde una ruta pública del bucket. La API autoriza cada descarga según la audiencia de la publicación o los permisos del perfil que muestra la foto. Los videos se validan y remultiplexan con FFmpeg dentro del contenedor API. La reproducción solicita rangos privados a través de Media y los transmite en bloques desde el almacenamiento.

## Estructura actual
- `apps/api/app/core`: configuración y conexiones a dependencias.
- `apps/api/app/media`: validación, normalización y almacenamiento privado de imágenes.
- `apps/api/app/api`: endpoints HTTP.
- `apps/api/migrations`: revisiones Alembic.
- `apps/web/src/api`: cliente HTTP centralizado.
- `apps/web/src`: interfaz y estilos.

Las convenciones del cliente se detallan en [FRONTEND_GUIDELINES.md](FRONTEND_GUIDELINES.md).

## Moderación de contenido

Trust & Safety administra los reportes y guarda sus resoluciones. Social valida que el contenido se pueda reportar y aplica el ocultamiento. Media verifica la visibilidad de las imágenes consultando a Social. La resolución y el ocultamiento se guardan juntos en una transacción PostgreSQL. La cola muestra el contenido actual, incluidas las imágenes de las publicaciones reportadas mediante rutas de revisión privadas. La identidad de quien reportó se mantiene en el registro interno.

Notifications registra reacciones y distribuye avisos de publicaciones a las cuentas suscritas a cada comunidad mediante una inserción por conjunto en la misma transacción de Social. El buzón unifica esa actividad con solicitudes, comentarios y mensajes. La lectura de un aviso de mensaje se registra por separado del visto de la conversación. Al salir de una unidad se revoca la vinculación y se vuelven a evaluar las preferencias y el acceso heredado.

Trust & Safety también administra los bloqueos voluntarios entre cuentas. Social aplica un predicado bilateral de visibilidad antes de paginar o contar interacciones. Media aplica esa política mediante la comprobación compartida de visibilidad de publicaciones. El bloqueo se mantiene aunque cambie la vinculación comunitaria y su titular puede quitarlo desde su sesión.

## Notificaciones internas

Cada módulo registra el aviso en la misma transacción que el comentario, la creación de la solicitud o su aprobación. Notifications combina ambos tipos de registros en una bandeja con orden por fecha e identificador. Conserva referencias a los registros de origen y aplica las reglas actuales de visibilidad de Social, Comunidad, Mensajes y Amistades al listar o marcar como leído. Los avisos de solicitudes se generan desde la migración `0034_request_notifications`, sin crear avisos retroactivos.

### Eventos de comunidad

El módulo de eventos reutiliza los permisos de Comunidad y la jerarquía activa de unidades. Cada evento pertenece a una unidad de origen. Las agendas de unidades descendientes consultan los eventos de sus superiores, por lo que una modificación de la jerarquía se refleja sin duplicar eventos. La asistencia y la preferencia de recordatorio se almacenan por evento y cuenta. El recordatorio se calcula al consultar eventos próximos y aparece durante una sesión activa, sin un proceso de entrega externo.

### Espiritualidad

Spiritual administra un catálogo de referencias oficiales, un calendario por fecha local y bibliotecas privadas por cuenta. Social conserva el ciclo de vida y los permisos de sus publicaciones; el adjunto de una escritura es una FK opcional y su reflexión sigue siendo el cuerpo de la publicación. Se mantiene una única implementación de reacciones, comentarios, moderación y visibilidad. La procedencia y el generador de enlaces están en la capa de catálogo. Las colecciones y los discursos reutilizan referencias personalizadas de las cinco obras. Los rangos iguales comparten un identificador y las referencias nuevas quedan fuera de las sugerencias iniciales.

### Estudio personal

Study usa la sesión de Identity y las referencias y colecciones privadas de Spiritual. Study es dueño de entradas, objetivos, historial y recordatorios. Las mutaciones de favoritos y colecciones pueden incorporar un evento privado en la misma transacción. Un índice único impide repetir la misma actividad por destino en el día. Las modificaciones del progreso bloquean la fila del objetivo y validan el avance esperado. Las búsquedas privadas usan cuerpos POST para que sus términos queden fuera de las URL. Los avisos se calculan a partir de las preferencias y la hora local durante una sesión visible, sin infraestructura de entrega adicional.

### Planes de lectura

Reading conserva definiciones con hitos y referencias existentes de Spiritual. Las definiciones se estabilizan al crear el primer intento. Los intentos son de una cuenta y sus pasos guardan estados, fechas y notas propias. Un índice parcial impide intentos activos duplicados; un reinicio apunta al intento anterior con unicidad. Las transiciones de estado bloquean el intento. La finalización escribe el avance de su objetivo asociado y los eventos del historial de Study en la misma transacción. Los avisos pasan por la consulta pasiva de recordatorios de Study, que filtra los planes activos con lecturas próximas o pendientes.

### Administración de cuentas y sectores

Las acciones globales de cuentas usan una lista de correos separada de los revisores comunitarios. Identity registra quién hizo cada acción con identificadores internos. Una eliminación usa la integridad referencial de PostgreSQL y encola las claves de medios privados antes de confirmar la misma transacción. El módulo Media elimina los objetos después del commit; los fallos quedan pendientes de reintento. Los registros de auditoría y moderación conservan el tratamiento de trazabilidad definido para el sistema.

Un sector se vincula a una unidad y reutiliza su audiencia y políticas de moderación. Social y Events referencian el sector con una clave foránea compuesta que verifica la unidad de origen. El valor nulo representa Comunidad general y conserva la ubicación de publicaciones y eventos previos. El directorio para cuentas autenticadas expone solo identidad visible y aplica el mismo alcance jerárquico de vinculación y los bloqueos.

La creación multipart conserva la autorización de Social y el almacenamiento privado de Media. Normaliza las imágenes antes de crear la publicación, persiste la publicación y los medios en la misma transacción y registra las cargas para limpieza si se revierte. La migración `0027_image_only_posts` admite publicaciones de solo imágenes iniciadas por este flujo. Al revertir, preserva los medios y coloca un texto descriptivo en esas publicaciones para compatibilidad con el esquema previo.

Las notas de voz usan el almacenamiento privado de Media y el mismo control de acceso que los mensajes de texto. La grabación se normaliza a AAC mono con FFmpeg. El retiro del permiso de conversación y la eliminación de cuentas encolan ambos lados de la conversación para borrar sus archivos después del commit y reintentar si el almacenamiento falla.

Las confirmaciones de lectura reutilizan la autorización de conversación, registran un instante por mensaje y conservan el primer visto al reintentar. El navegador registra solo mensajes entrantes visibles con la conversación abierta. Las colecciones públicas exponen su descripción y referencias mediante rutas de lectura separadas; los registros vinculados en Mi estudio conservan la autorización de titular. La presentación opcional se guarda en Profiles y su visibilidad se evalúa al consultar un perfil autorizado.

Inicio reutiliza el predicado de Social para autorizar publicaciones, medios e interacciones. La audiencia de Inicio se basa en cuentas activas. Comunidad usa el acceso vigente a la unidad de cada publicación. La migración `0031_discoverable_home_posts` marca cuándo se amplió la audiencia de cada publicación personal anterior. Las interacciones previas al corte mantienen su alcance y los perfiles abiertos únicamente desde el nuevo feed muestran la misma identidad visible que la tarjeta. El orden usa la antigüedad del contenido, las amistades aceptadas y la cantidad de publicaciones distintas de cada autor con una reacción propia o un comentario propio visible en los últimos 30 días. El puntaje de afinidad tiene un tope y la paginación desempata por fecha e identificador.

Inicio reúne un resumen de amistades conectadas, eventos futuros y comunidades accesibles. La presencia usa marcas efímeras por sesión en Redis; Friends comprueba amistades y bloqueos en PostgreSQL antes de consultarlas. En el panel, las comunidades y los eventos siguen cargando si la consulta de presencia falla. El módulo de eventos conserva la autorización por unidad y sector para la agenda resumida.

Mi perfil y los perfiles abiertos desde contenido o amistades comparten las secciones de publicaciones, fotos y colecciones públicas. El perfil resuelve al titular por sesión o por el origen autorizado, Social aplica la audiencia a cada publicación y Espiritualidad vuelve a aplicar la visibilidad pública y los bloqueos. La galería reutiliza las descargas de medios privados de Social.

La edición de Social conserva la publicación original. Media autoriza al titular sobre una fila bloqueada y valida la versión antes de combinar texto y fotos. El ciclo transaccional de Media elimina las fotos descartadas después del commit y limpia cargas nuevas si hay rollback. Profiles permite a las cuentas activas buscar por nombre o usuario entre cuentas activas con @usuario. El alta crea el perfil inicial en la transacción de registro y las cuentas anteriores pueden elegir su usuario al iniciar sesión. Se vuelve a autorizar el perfil, su actividad y su foto en cada consulta.

Profiles guarda un historial privado de hasta cinco términos por cuenta. Las escrituras del historial se serializan por titular. Las acciones de contacto resuelven al destinatario con los permisos de perfil y delegan las solicitudes a Friends y Messaging. Mi perfil usa el mismo formulario de publicación personal y los mismos endpoints que Inicio.

### Panel interno de nexud

Admin usa la sesión de Identity, aplica una matriz de capacidades en servidor y guarda asignaciones internas de plataforma. Las decisiones se registran en una auditoría sin operaciones de edición en la API. Las acciones de cuentas, vinculación, reportes, medios y catálogo público reutilizan los dominios respectivos. La migración `0036_admin_panel` incorpora asignaciones y auditoría y amplía registros existentes. Ver [Panel interno](../product/ADMIN_PANEL.md).

### Espacios de clase y discursos privados

La migración `0038_classes_talks` agrega las asignaciones y los temas de clase ligados al sector, los discursos ligados al titular y la autorización explícita para compartir asistencia. Las asignaciones de clase se comprueban junto al alcance comunitario existente. Los discursos permanecen en Mi estudio y no se incluyen en búsquedas ni en vistas de Comunidad.
