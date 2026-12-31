# Contratos de API — FaceSud

## Convenciones
- Base path: /api/v1.
- Transporte: HTTP; JSON para respuestas.
- OpenAPI: /docs y /openapi.json.
- Rutas autenticadas: cookies de sesión opacas; no se aceptan tokens Bearer para la aplicación web.
- Todas las respuestas de /api/v1/auth/* llevan Cache-Control: no-store, incluso errores de autenticación.
- Los endpoints de perfiles también usan Cache-Control: no-store y Vary: Cookie.

## Salud
### GET /api/v1/health
Comprueba que el proceso HTTP responde. Respuesta HTTP 200: {"status":"ok"}.

### GET /api/v1/health/ready
Comprueba PostgreSQL mediante SELECT 1 y Redis mediante PING. Respuesta HTTP 200: {"status":"ready","postgres":"ok","redis":"ok"}.

## Identity

### POST /api/v1/auth/register
Requiere Origin permitido. Recibe `email`, `username`, `birth_date` y `password` de al menos 12 caracteres. Admite `display_name` opcional como nombre visible y buscable. Crea una cuenta pendiente y reserva su usuario único en la misma transacción en la que se envía la verificación. Devuelve HTTP 202 genérico, HTTP 409 para un usuario ocupado y HTTP 503 si falla el envío. En caso de error se conserva la invitación.

### POST /api/v1/auth/email-verification/verify
Requiere Origin permitido. Token válido, no vencido y no usado activa la cuenta. HTTP 200; no inicia sesión. Token inválido/vencido/usado: HTTP 400 genérico.

### POST /api/v1/auth/email-verification/resend
Requiere Origin permitido. Recibe email; invalida tokens anteriores y envía uno nuevo solo para cuentas pendientes. HTTP 202 genérico.

### POST /api/v1/auth/login
Requiere Origin permitido. Autentica una cuenta activa mediante el correo o el usuario, y la contraseña. El usuario admite un @ inicial y se normaliza a minúsculas.

El cuerpo usa `identifier` y `password`. El campo anterior `email` se acepta por compatibilidad.

Respuesta HTTP 200: {"id":"uuid","email":"persona@example.com","username":"persona","csrf_token":"token-aleatorio"}.

Límite inicial:
- Máximo 5 intentos en 15 minutos por combinación de IP y cuenta. El correo y el usuario de la misma cuenta comparten el límite. Los identificadores sin cuenta tienen su propio límite.
- Máximo 30 intentos en 15 minutos por IP.
- Exceso: HTTP 429 y encabezado Retry-After.
- Un login exitoso limpia los buckets IP+correo e IP.
- Las claves de bucket se almacenan como SHA-256 en PostgreSQL.

Un login exitoso revoca la sesión asociada a la cookie entrante (si existe) antes de crear la nueva.

Cookie:
- facesud_session en development/test.
- __Host-facesud_session en cualquier otro entorno.
- HttpOnly, SameSite=Lax, Path=/, sin Domain.
- Secure en cualquier entorno distinto de development/test.

El token CSRF se devuelve en JSON y solo su hash se guarda en PostgreSQL. El cliente lo conserva en memoria y lo envía como X-CSRF-Token.

Credenciales incorrectas, cuenta inexistente o cuenta no activa: HTTP 401 genérico. Cuenta pendiente no puede iniciar sesión.

### POST /api/v1/auth/password-reset/request
Requiere Origin permitido. Recibe email y devuelve HTTP 202 con respuesta genérica, independientemente de si existe una cuenta activa. Si corresponde, envía un token opaco de un solo uso con TTL de 30 minutos. Rate limit: 3 por hora por IP+correo y 10 por hora por IP.

### POST /api/v1/auth/password-reset/confirm
Requiere Origin permitido. Recibe token y new_password (mínimo 12 caracteres). Token válido actualiza la credencial, invalida tokens de recuperación pendientes y revoca todas las sesiones. Token inválido, vencido o usado: HTTP 400 genérico.

### POST /api/v1/auth/password/change
Requiere sesión válida, Origin permitido, CSRF y contraseña actual. Recibe current_password y new_password (mínimo 12 caracteres). Límite: 5 intentos/15 minutos por IP+correo y 20/15 minutos por IP. Actualiza la credencial, invalida tokens de recuperación pendientes y revoca todas las sesiones; devuelve HTTP 204 y elimina la cookie actual.

### GET /api/v1/auth/me
Requiere sesión válida. Devuelve UUID, correo normalizado y `username`, que puede ser `null` para cuentas anteriores al cambio.

### POST /api/v1/auth/csrf
Requiere sesión y Origin permitido. Rota el token CSRF y devuelve el valor nuevo. Cache-Control: no-store.

### POST /api/v1/auth/logout
Requiere Origin permitido. Si la sesión sigue activa, exige X-CSRF-Token válido. Si no hay sesión vigente o ya venció, devuelve igualmente HTTP 204. Siempre elimina la cookie cuando la solicitud tiene Origin permitido. Una sesión activa con CSRF incorrecto devuelve 403 y no revoca la sesión.

## Profiles

El perfil completo se consulta desde la propia sesión. La ficha comunitaria de otro autor se puede abrir a partir de contenido que el lector tenga permiso de ver. Las rutas de perfil respetan D-023.

### GET /api/v1/profile/me
Requiere sesión válida. Devuelve el perfil propio o valores vacíos si todavía no se guardó información. No crea un registro de perfil al consultar.

Campos de respuesta permitidos:
- display_name: nombre visible o null.
- username: identificador normalizado sin @. Puede ser `null` en cuentas creadas antes de que fuera obligatorio.
- identity_display: formato de presentación del perfil en nexud. Admite `name`, `username` o `both`; el valor predeterminado es `both`.
- bio: biografía o null.
- account_created_at: fecha de creación derivada de Identity.Account; solo lectura.
- avatar_url: ruta relativa autenticada `/api/v1/profile/me/avatar` cuando existe fotografía; null cuando no existe. No es una URL pública.
- community_unit: objeto con name y kind de la vinculación directa activa más antigua; null cuando no existe ninguna. No es editable desde Profiles.

Respuesta privada: Cache-Control: no-store y Vary: Cookie.

### PATCH /api/v1/profile/me
Requiere sesión válida, Origin permitido y X-CSRF-Token válido. Admite `display_name`, `username`, `identity_display`, `bio`, `calling`, `member_label` y `mission`. Los campos desconocidos devuelven 422. La etiqueta predeterminada es `member`; también admite `young_man`, `jas` y `mas`. `mission` admite `null` para quitarla o un objeto con `place`, `start` y `end` obligatorios, con fechas ISO en orden.

Validaciones:
- display_name: 2 a 60 caracteres después de normalizar espacios; null permite dejarlo sin configurar.
- username: 3 a 24 caracteres ASCII entre letras, números y guion bajo; se normaliza a minúsculas y se acepta un @ inicial opcional. Debe ser único. Si se envía el campo, debe contener un valor válido. Un conflicto devuelve HTTP 409.
- bio: máximo 280 caracteres; null permite limpiarla.
- Debe enviarse al menos un campo.
- No se aceptan avatar_url, account_created_at, community_unit, account_id ni campos internos.

La fila de perfil se crea al guardar por primera vez. La unicidad se garantiza también mediante restricción de base de datos. Respuesta limitada a los campos permitidos indicados en GET.

Las vistas sociales aplican `identity_display` a los campos `display_name` y `username`. Si falta el dato elegido, se usa el que esté disponible. El titular conserva acceso a los dos campos en su configuración. La preferencia no modifica las credenciales, los términos con que una cuenta puede encontrarse ni los identificadores operativos del panel interno.

La unidad comunitaria se administra mediante el flujo de vinculación.

### POST /api/v1/profile/me/avatar
Requiere sesión válida, Origin permitido y X-CSRF-Token válido. Recibe un archivo multipart `file`. Acepta JPEG, PNG y WebP estáticos; el servidor valida, recodifica a WebP y elimina EXIF mediante el normalizador compartido con imágenes sociales. El límite de entrada es 5 MiB y 20 megapíxeles. Reemplaza la fotografía anterior de forma transaccional. Devuelve HTTP 201 y una ruta relativa autenticada. Archivo inválido HTTP 422; tamaño excedido HTTP 413.

### GET /api/v1/profile/me/avatar
Requiere sesión válida y solo entrega la fotografía de la cuenta autenticada. No existe un endpoint por ID ni username. Devuelve WebP con `Cache-Control: private, no-store`, `Vary: Cookie` y `X-Content-Type-Options: nosniff`. Sin fotografía: HTTP 404.

### DELETE /api/v1/profile/me/avatar
Requiere sesión válida, Origin permitido y CSRF. Elimina la metadata y programa la eliminación del objeto privado después del commit. HTTP 204; operación idempotente.

### GET /api/v1/profile/from-content/{kind}/{content_id}

Requiere sesión activa. `kind` es `post` o `comment`. El servidor autoriza la publicación o el comentario según las reglas vigentes del feed y devuelve nombre, usuario, biografía, enlace privado a la foto, llamamiento, etiqueta y misión. La ruta de foto agrega `/avatar` y vuelve a comprobar la visibilidad antes de entregar la imagen privada. Devuelve 404 para contenido inexistente, oculto o inaccesible por unidad, vinculación o bloqueo. Responde con `Cache-Control: no-store` y `Vary: Cookie`.

### GET /api/v1/profile/from-friend/{friendship_id}

Devuelve los mismos campos que la vista desde contenido. El identificador corresponde a una amistad aceptada del lector. El servidor vuelve a comprobar esa amistad, la cuenta activa y los bloqueos en cada consulta y en la ruta de foto `/avatar`. Las respuestas de perfil omiten el correo y la fecha de nacimiento.

## Community

Las rutas de Community aplican `Cache-Control: no-store` y `Vary: Cookie` cuando corresponda. Las operaciones mutables requieren sesión, Origin permitido y CSRF.

### GET /api/v1/community/units
Lista unidades activas disponibles. No expone cuentas ni vinculaciones.

### POST /api/v1/community/units
Solo cuentas cuyo correo figure en `COMMUNITY_REVIEWER_EMAILS` pueden crear unidades. Request: `name`, `unit_type` (branch/ward/stake), `country_code` ISO alpha-2, y ubicación opcional. Una unidad hija solo puede tener como padre una unidad compatible del mismo país. La respuesta incluye `joined`. La creación concede al creador una vinculación provisional a la unidad nueva en la misma transacción. Las vinculaciones y solicitudes de otras unidades se conservan. No hay borrado físico ni edición pública de unidades.

### POST /api/v1/community/membership-requests
Requiere sesión y CSRF. Request: `unit_id`. Solo cuentas activas pueden solicitar. Cada cuenta puede tener solicitudes y vinculaciones en varias unidades. Se permite una solicitud pendiente o una vinculación aprobada por unidad. La respuesta marca `provisional: true`; no se solicita ni almacena cédula ni documentos.

### GET /api/v1/community/membership/me
Devuelve únicamente el historial de vinculaciones de la cuenta autenticada.

### GET /api/v1/community/review/requests
Solo revisores configurados en `COMMUNITY_REVIEWER_EMAILS`. Devuelve hasta 100 solicitudes pendientes con correo de referencia y unidad. No expone notas internas ni IDs de revisor.

### POST /api/v1/community/review/requests/{request_id}
Solo revisores con sesión y CSRF. Acepta `decision` approved/rejected y nota interna opcional. Registra reviewer y fecha. Una aprobación es administrativa y provisional, no una verificación institucional.

La asignación de revisores se controla por configuración de entorno, nunca por datos enviados por el cliente. En Compose local se configura `COMMUNITY_REVIEWER_EMAILS` con correos de cuentas previamente registradas y verificadas. Mantener la variable vacía por defecto.

## Social

Las rutas sociales aplican `Cache-Control: no-store` y `Vary: Cookie`. El backend exige una cuenta activa. Para una publicación comunitaria también valida el acceso vigente a su unidad.

### GET /api/v1/social/feed
Requiere sesión y vinculación aprobada. Por defecto, devuelve publicaciones cronológicas descendentes de la unidad vinculada del lector. Query: `limit` (1-50, default 20), `before` y `before_id` (cursor compuesto, ambos obligatorios si se pagina). La consulta excluye autores inactivos o que hayan perdido acceso a la unidad de la publicación. La respuesta solo expone UUID de publicación, texto, fecha, nombre visible/username opcionales y `is_mine`; nunca correo ni UUID de cuenta del autor. HTTP 403 cuando no existe vinculación aprobada. Respuesta privada no cacheable.

### POST /api/v1/social/posts
Requiere sesión, Origin permitido y CSRF. Recibe `{"body":"texto"}`; texto normalizado, no vacío, máximo 2.000 caracteres. La unidad se deriva exclusivamente de la vinculación aprobada del autor en el servidor. HTTP 201. Sin vinculación aprobada: HTTP 403.

### DELETE /api/v1/social/posts/{post_id}
Requiere sesión, Origin permitido y CSRF. Solo permite eliminar publicaciones propias; publicaciones ajenas e inexistentes responden HTTP 404 para no revelar su existencia. HTTP 204 al eliminar.

### GET /api/v1/social/posts/{post_id}/comments
Requiere sesión y acceso a la unidad de la publicación. Devuelve hasta 100 comentarios cronológicos con nombre visible/username opcionales, texto, fecha e indicador is_mine. No expone correo ni UUID de cuenta. Una publicación inexistente o fuera de alcance responde HTTP 404. Respuesta no cacheable.

### POST /api/v1/social/posts/{post_id}/comments
Requiere sesión, Origin permitido y CSRF. Recibe un objeto con body; normaliza espacios y admite entre 1 y 1.000 caracteres. Solo cuentas activas con acceso a la publicación pueden comentar. HTTP 201. No se admite edición de comentarios.

### DELETE /api/v1/social/comments/{comment_id}
Requiere sesión, Origin permitido y CSRF. Solo el autor puede eliminar su comentario; los comentarios ajenos e inexistentes responden HTTP 404. HTTP 204 al eliminar.

### PUT /api/v1/social/posts/{post_id}/reaction
Requiere sesión, Origin permitido y CSRF. Agrega una reacción positiva única (Me gusta) de la cuenta autenticada. La operación es idempotente; la unicidad se garantiza en la base de datos. Devuelve comment_count, reaction_count e is_reacted.

### DELETE /api/v1/social/posts/{post_id}/reaction
Requiere sesión, Origin permitido y CSRF. Elimina la reacción de la cuenta autenticada si existe. Operación idempotente. Devuelve el resumen actualizado.

### GET /api/v1/social/interactions

Requiere sesión activa. Recibe entre 1 y 50 valores `post_ids` y devuelve un mapa de publicaciones visibles a sus conteos y la reacción del lector. Omite publicaciones inaccesibles. El endpoint de comentarios acepta `latest=true` para devolver el tramo más reciente en orden cronológico. Las consultas de resúmenes y los comentarios con `background=true` no renuevan la inactividad.

El feed incluye comment_count, reaction_count e is_reacted. No se ofrece un listado de personas que reaccionaron. Todos los endpoints de comentarios y reacciones respetan D-025 y aplican Cache-Control: no-store y Vary: Cookie.

### POST /api/v1/social/posts/{post_id}/media
Requiere sesión, Origin permitido y CSRF. Recibe un archivo multipart `file`. Solo el autor con cuenta activa puede adjuntar imágenes. Para una publicación comunitaria también debe conservar el acceso a la unidad. Máximo 4 imágenes por publicación; máximo 5 MiB por archivo. Se aceptan JPEG, PNG y WebP estáticos; GIF animado, SVG y otros formatos se rechazan. El servidor decodifica y vuelve a codificar a WebP, elimina metadatos EXIF y limita la resolución a 20 megapíxeles. Devuelve metadatos y una ruta relativa de la API, nunca una URL directa del almacenamiento. HTTP 201; archivo inválido HTTP 422; tamaño excedido HTTP 413; límite de adjuntos HTTP 409.

### GET /api/v1/social/media/{media_id}
Requiere sesión válida y acceso a la publicación. El autor debe conservar cuenta activa y acceso a la unidad de origen. Una imagen inexistente o no visible responde HTTP 404. Devuelve bytes WebP con `Cache-Control: private, no-store`, `Vary: Cookie` y `X-Content-Type-Options: nosniff`. No hay URL pública ni URL presignada.

El feed incluye un arreglo `images` con identificador de medio, ruta relativa, dimensiones, tamaño y fecha. El navegador descarga cada imagen mediante el cliente autenticado, no mediante una URL pública. Al eliminar una publicación se programan las eliminaciones de objetos para después del commit de base de datos.

La edición y el buscador de personas tienen rutas dedicadas.

## Política de sesiones
- Expiración absoluta: 7 días.
- Inactividad: 30 minutos.
- Máximo: 5 sesiones activas por cuenta; al crear una sexta se revoca la más antigua.
- PostgreSQL almacena hashes de sesión y CSRF.
- El límite de 5 sesiones se valida bajo bloqueo de fila de cuenta; una prueba concurrente PostgreSQL cubre creación paralela.
- La fila de cuenta se bloquea y revalida al crear sesión, después de verificar Argon2.
- Redis no almacena sesiones ni rate limits.

## CSRF y navegador
Las operaciones mutables validan Origin y CSRF. Ante 403 con detalle CSRF validation failed, el cliente solicita un token nuevo y reintenta la solicitud una sola vez. El reintento debe usar un cuerpo reproducible.

## Correo
El transporte es SMTP configurable y compartido por verificación de correo y recuperación de contraseña. Variables: SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, SMTP_STARTTLS, EMAIL_FROM, FRONTEND_BASE_URL. Registro y recuperación devuelven HTTP 503 si falta configuración.

En desarrollo Compose, Mailpit captura correos en `mailpit:1025`, sin TLS ni autenticación; su UI se publica únicamente en `127.0.0.1:8025`. En producción se exige SMTP autenticado con STARTTLS y credenciales reales. El proveedor sugerido es Resend mediante SMTP; requiere dominio emisor verificado y registros DNS de autenticación. Mailpit nunca debe usarse como proveedor de producción.

Las direcciones se normalizan en NFC y se validan con email-validator antes de persistir; se conserva el comportamiento case-insensitive vigente.

## Limpieza de Identity
Ejecutar python -m app.identity.cleanup periódicamente. El comando elimina sesiones revocadas, vencidas por TTL absoluto o inactivas por más de 30 minutos; tokens de verificación/recuperación usados o vencidos con más de 7 días; y buckets antiguos de login, registro, reenvío y recuperación. Programación sugerida: cada hora mediante cron/scheduler externo.

## Producción
REDIS_URL debe contener contraseña; REDIS_PASSWORD protege el servicio Redis en Compose. Los valores secretos se inyectan desde el entorno/secret manager.

## Pendientes
- Google OpenID Connect y vinculación explícita.

- Verificación institucional de membresía, pendiente de procedimiento y datos autorizados.
- Cuenta y dominio emisor verificado del proveedor SMTP transaccional; credenciales, SPF, DKIM y DMARC.
- Pruebas E2E de navegador para registro, verificación, login, logout, recuperación, cambio de contraseña y CSRF multi-pestaña.
- Pruebas de concurrencia del rate limiting y carga sostenida.
- Revisión de umbrales de rate limiting y retención de tokens con métricas/política de privacidad.

La elegibilidad comunitaria por cédula de miembro es independiente de la autenticación. Google o contraseña no acreditan membresía. No se solicita ni almacena el número de cédula en esta etapa.


## Moderación

Las respuestas usan `Cache-Control: no-store` y `Vary: Cookie`. Todas las rutas requieren sesión activa y los POST también validan origen y CSRF.

- `GET /api/v1/moderation/access` devuelve `can_review`. Para moderar se requiere una vinculación aprobada a una unidad activa y una asignación explícita a esa unidad.
- `POST /api/v1/moderation/reports` recibe `target_kind` (`post` o `comment`), `target_id`, `reason` (`spam`, `harassment`, `inappropriate`, `other`) y `note` opcional de hasta 500 caracteres. Devuelve 204. Los reportes ordinarios se deduplican por cuenta y contenido. Un aviso de riesgo para menores abre un nuevo caso si el anterior se cerró, o eleva la prioridad del caso abierto. Devuelve 404 si el contenido no es visible para esa cuenta.
- `GET /api/v1/moderation/queue` devuelve hasta 50 reportes pendientes de la unidad, del más antiguo al más reciente. Incluye el texto actual y las rutas privadas de imágenes de la publicación reportada. Si el autor eliminó el contenido, `body` es nulo. La respuesta omite la identidad de quien reportó.
- `GET /api/v1/moderation/queue/{report_id}/media/{media_id}` sirve una imagen WebP cuando pertenece a la publicación de ese reporte pendiente y el moderador está autorizado en la unidad.
- `POST /api/v1/moderation/queue/{report_id}/resolve` recibe `decision` (`dismiss` o `hide`) y `note` obligatoria de 1 a 500 caracteres. Devuelve 204 al resolver o al repetir la misma resolución con la misma cuenta y nota. Devuelve 409 si hay una resolución incompatible o si se intenta ocultar contenido eliminado. La resolución registra moderador, fecha, acción y motivo.

Las rutas de revisión devuelven 403 sin permiso de moderación y 404 cuando el reporte o la imagen quedan fuera de la unidad autorizada. Ocultar una publicación revoca el acceso social a su contenido, comentarios, reacciones e imágenes. Ocultar un comentario lo retira del listado y del conteo.

## Bloqueos entre cuentas

Las rutas bajo `/api/v1/safety/blocks` requieren sesión activa y responden con `Cache-Control: no-store` y `Vary: Cookie`. Las operaciones de escritura validan origen y CSRF.

- `POST /api/v1/safety/blocks` recibe `target_kind` (`post` o `comment`) y `target_id` de contenido visible. El servidor deduce la cuenta del autor. Devuelve 204 al crear el bloqueo, 404 si el contenido queda fuera de la vista y 422 al intentar bloquear la propia cuenta.
- `GET /api/v1/safety/blocks` devuelve los bloqueos iniciados por el titular. Acepta `after` y `limit`; devuelve `items` y `next_after`. Usa el identificador del bloqueo y los mismos nombres visibles en el feed cuando ambas cuentas siguen activas y aprobadas en la misma unidad activa.
- `DELETE /api/v1/safety/blocks/{block_id}` devuelve 204 y solo elimina bloqueos propios.

Mientras exista un bloqueo, ambas cuentas dejan de ver las publicaciones y los comentarios de la otra. Los conteos de interacciones reflejan lo visible para cada cuenta, y los endpoints de imágenes, comentarios y reacciones aplican la misma regla. La cola de moderación conserva su autorización específica y puede tramitar reportes previos.

## Notificaciones internas

La bandeja requiere sesión vigente y usa `Cache-Control: no-store` y `Vary: Cookie`. Cada aviso devuelve `id`, `kind`, `created_at`, `read` y los campos opcionales de destino `post_id`, `conversation_id` y `unit_name`.

`GET /api/v1/notifications/summary` devuelve tres indicadores booleanos para la cuenta autenticada, `unread_notifications`, `pending_friend_requests` y `unread_messages`. Respeta la visibilidad y los permisos vigentes, y no renueva la sesión. La solicitud de amistad sigue pendiente aunque su aviso se haya leído. El indicador de mensajes se aplica únicamente a mensajes recibidos sin leer en conversaciones aceptadas.

`PUT /api/v1/notifications/read` acepta entre 1 y 50 identificadores en `notification_ids`. Marca como leídos los avisos visibles de la cuenta y es idempotente. La web envía los avisos que cargó al salir de Notificaciones, de modo que los avisos nuevos que no llegaron a la vista conservan su estado.

- `comment` avisa al autor de una publicación cuando comenta otra cuenta e incluye `post_id`.
- `community_request` avisa a los revisores autorizados al crear la solicitud, salvo a su autor. `community_accepted` avisa al solicitante al aprobar la vinculación. Ambos incluyen `unit_name`.
- `message_request` y `friend_request` avisan al destinatario. `message_accepted` y `friend_accepted` avisan a quien envió la solicitud. `message_accepted` incluye `conversation_id`.

- `reaction` avisa al autor por los Me gusta de otras cuentas. Quitar la reacción retira el aviso. `message` avisa al destinatario de mensajes recibidos en conversaciones con acceso vigente, incluyendo notas de voz. Leer el aviso no equivale al visto del chat.
- `community_rejected` y `community_needs_info` avisan al titular del resultado o del pedido de información. `community_post` avisa de publicaciones nuevas en unidades donde se activó la preferencia. Las publicaciones propias quedan fuera de ese aviso.
- `GET /api/v1/notifications` lista avisos del titular, del más reciente al más antiguo. Acepta `limit` de 1 a 50 y el par `before` (fecha con zona horaria) y `before_id`. Devuelve el siguiente par en `next_before` y `next_before_id` si hay más resultados.
- `PUT /api/v1/notifications/{id}/read` valida origen y CSRF. Devuelve 204 al marcar el aviso como leído o repetir la operación. Devuelve 404 para avisos ajenos o cuyo contenido ya no es visible.
- `GET /api/v1/social/posts/{post_id}` devuelve una publicación con el mismo formato y reglas de visibilidad que el feed. Devuelve 404 si queda fuera de alcance.

La bandeja omite avisos de solicitudes que dejaron de estar pendientes o cuyo destino pierde visibilidad. Para mensajes aplica los requisitos vigentes de edad, comunidad compartida y bloqueos. Para revisar vinculaciones vuelve a comprobar el permiso de revisión. Abrir un aviso en la web lo marca como leído y lleva a la publicación, la sección de solicitudes, la conversación o la vinculación correspondiente.

## Selección de comunidad y amistades

- `GET /api/v1/community/access` devuelve el permiso de revisión de la sesión. La web solo consulta la cola con ese permiso.
- `GET` y `PUT /api/v1/community/units/{unit_id}/preferences` consultan o guardan `notify_posts` para la cuenta autenticada, con acceso directo o heredado vigente. La preferencia está desactivada por defecto. Activarla aplica a publicaciones nuevas de esa unidad.
- `DELETE /api/v1/community/units/{unit_id}/membership` revoca la vinculación directa del titular y devuelve 204. Limpia los avisos de la unidad y las preferencias de unidades que pierden acceso. El acceso que deriva de otras vinculaciones aprobadas sigue vigente. Recuperar la vinculación directa requiere una solicitud nueva.
- `GET /api/v1/community/units/me` devuelve todas las unidades con vinculación aprobada y sus unidades superiores activas, sin duplicados.
- `GET /api/v1/social/feed?unit_id={id}` devuelve publicaciones de esa unidad. Sin selector usa la unidad vinculada. Con `friends_only=true` el feed devuelve publicaciones personales propias y de amistades aceptadas. Una publicación personal carece de unidad comunitaria. Las actualizaciones en segundo plano verifican nuevamente la visibilidad de los identificadores solicitados.
- `GET /api/v1/social/home-feed` devuelve publicaciones personales visibles en el orden personalizado y `can_publish: true` para la sesión activa, por compatibilidad con clientes anteriores. Para continuar, el cliente envía los cuatro campos de `next_cursor` como parámetros de consulta (`as_of`, `before_score`, `before`, `before_id`). Las publicaciones y las señales creadas después del corte se incorporan cuando se abre un nuevo feed. Los permisos y bloqueos se comprueban en cada solicitud.
- `POST /api/v1/social/posts` acepta `audience: "members"` sin unidad para publicar en Inicio con una cuenta activa, `audience: "friends"` sin unidad para compatibilidad con clientes anteriores o `audience: "community"` con una unidad accesible. Si se omite la audiencia se conserva el comportamiento comunitario. Los comentarios, medios, perfiles desde contenido y avisos respetan la visibilidad de la publicación. La audiencia `members` es visible para cuentas activas y respeta los bloqueos, el contenido oculto y el alcance de interacciones históricas.
- `GET /api/v1/friends` lista amistades y solicitudes de la sesión. Admite cursor `after` y devuelve `next_after`.
- `POST /api/v1/friends` crea una solicitud mediante `kind` y `content_id` de una publicación o comentario visible. Solo el destinatario puede aceptarla mediante `PUT /api/v1/friends/{id}/accept`. Cualquiera de los participantes puede cancelar, rechazar o quitar la relación con `DELETE /api/v1/friends/{id}`.

## Solicitudes de mensajes

El prefijo `/api/v1/messaging/requests` requiere sesión vigente. Las escrituras validan origen y CSRF. Las respuestas son privadas y varían por cookie.

- `GET` usa `section=conversations` para solicitudes aceptadas y `section=requests` para pendientes. Sin filtro devuelve ambos tipos. Admite `after` y `limit`, y devuelve `next_after`.
- `POST` recibe `kind` y `content_id` de contenido visible. Solo registra una solicitud por pareja de cuentas. La amistad no es un requisito.
- `PUT /{id}/accept` acepta la solicitud. Solo puede hacerlo el destinatario mientras ambas cuentas sigan compartiendo una comunidad y puedan interactuar.
- `DELETE /{id}` permite a un participante rechazar, cancelar o retirar el permiso anterior.

La bandeja aplica acceso comunitario vigente, bloqueos y compatibilidad de edades. Indica solo al titular si debe completar su fecha con `needs_birth_date`. Tras aceptar la solicitud, `GET /api/v1/messaging/requests/{id}/messages` lista mensajes paginados y `POST` envía texto de hasta 2.000 caracteres. La API vuelve a comprobar el acceso al listar, aceptar, leer y enviar. Una conversación inaccesible devuelve 404.

Las notas de voz se envían por `POST /api/v1/messaging/requests/{id}/messages/audio` con una parte multipart `audio`, sesión activa y CSRF. El máximo es 4 MiB y dos minutos. Se aceptan las grabaciones del navegador en WebM, Ogg o MP4 y se normalizan a AAC mono en M4A. Los mensajes de voz incluyen `audio.url` y `audio.duration_ms`, y conservan la paginación y los vistos del chat.

`GET /api/v1/messaging/requests/{id}/messages/{message_id}/audio` vuelve a comprobar consentimiento, edad, bloqueos y acceso comunitario. Responde con `audio/mp4`, `Cache-Control: private, no-store` y soporte de rangos simples. Retirar el permiso de conversación o eliminar cualquiera de las cuentas encola la eliminación de sus grabaciones privadas.

La bandeja y el detalle de conversación incluyen `avatar_url` cuando la conversación está aceptada y el interlocutor tiene foto. `GET /api/v1/messaging/requests/{id}/avatar` verifica la sesión y las mismas reglas de acceso que el chat antes de servir la foto privada, sin renovar la sesión.

El registro requiere `birth_date` en formato `AAAA-MM-DD` y una edad declarada de al menos 12 años. Cuentas anteriores pueden completar el dato una vez con `PUT /api/v1/auth/me/birth-date`, con sesión y CSRF. La fecha se usa internamente y no se devuelve en sesión, perfiles, solicitudes ni conversaciones. La edad se calcula al consultar, con el día UTC.

Los nombres de unidad se reservan por tipo después de normalizar espacios, mayúsculas y variantes Unicode. Un duplicado nuevo devuelve 409. La migración conserva unidades históricas duplicadas y reserva el nombre de la unidad más antigua de cada conjunto.

Los avatares del feed apuntan a rutas privadas ligadas al contenido. Los reportes de publicaciones personales requieren una asignación explícita en `PERSONAL_MODERATOR_ACCOUNTS` para ser visibles en la cola.


La lectura de conversaciones admite `before` para historial y `after` para recuperar mensajes posteriores a un identificador de la misma conversación. `forward=true` sin cursor inicia por el primer mensaje. La respuesta indica si hay más resultados en esa dirección con `next_before` o `next_after`. Retirar el permiso de una conversación aceptada elimina también sus mensajes.

### Eventos comunitarios

- `GET /api/v1/community/units/{unit_id}/events` lista los próximos eventos de la unidad y de sus superiores activos. Requiere acceso vigente a la unidad seleccionada; cada elemento incluye la unidad de origen y las preferencias del solicitante.
- `POST /api/v1/community/units/{unit_id}/events` requiere CSRF, permiso de revisión comunitaria y acceso vigente a la unidad. Recibe `title`, `event_type`, `starts_at` (fecha futura ISO 8601 con zona horaria) y `presiding_authority`. El evento se almacena una vez y aparece en las agendas descendientes activas.
- `PUT /api/v1/community/events/{event_id}/response` requiere CSRF y acceso al evento vigente. Guarda `attendance` (`accepted`, `declined` o `null`) y `reminder_enabled` (booleano, independiente de la asistencia). La preferencia es única por cuenta y evento. Solo se comparte la asistencia aceptada con autorización explícita.
- `GET /api/v1/community/events/reminders` devuelve los eventos todavía accesibles que empiezan en las próximas 24 horas y cuyo recordatorio activó la cuenta. La consulta no renueva la inactividad de la sesión. El recordatorio se muestra dentro de la aplicación.

### Espiritualidad

Las rutas bajo `/api/v1/spiritual` requieren sesión activa, responden con `Cache-Control: no-store` y `Vary: Cookie`, y las mutaciones requieren Origin permitido y CSRF.

| Método y ruta relativa | Operación |
| --- | --- |
| `GET /daily` | Devuelve `day`, `timezone` y `scripture`. La consulta no renueva la inactividad. |
| `GET /references` | Lista las referencias sugeridas. Con hasta 40 parámetros `ids` repetidos, recupera esos pasajes, incluidos los personalizados. Acepta `work`, uno de `old_testament`, `new_testament`, `book_of_mormon`, `doctrine_covenants`, `pearl_great_price`. |
| `GET /books` | Lista los libros de las cinco obras, con código, nombre en español y cantidad de capítulos. |
| `POST /references` | Resuelve o crea una referencia por `book_code`, `chapter`, `verse_start` y `verse_end` opcional. Requiere CSRF. Valida el capítulo, los límites numéricos y el orden del rango. Devuelve el mismo ID al repetir una selección. |
| `GET /favorites` | Lista las referencias guardadas por el titular. |
| `PUT /favorites/{reference_id}` | Agrega una referencia del catálogo. Devuelve 204, incluso si ya estaba guardada. |
| `DELETE /favorites/{reference_id}` | Quita el favorito de la cuenta. Devuelve 204. |
| `GET /collections` | Lista las colecciones privadas del titular. |
| `POST /collections` | Crea una colección y devuelve 201. Recibe `name` (1–80 caracteres) y `description` (opcional, hasta 300). |
| `PUT /collections/{id}` | Actualiza nombre y descripción con el mismo formato. |
| `DELETE /collections/{id}` | Elimina la colección y sus entradas. Devuelve 204. |
| `GET /collections/{id}/references` | Lista las referencias de una colección propia. |
| `PUT /collections/{id}/references/{reference_id}` | Agrega una referencia del catálogo a la colección. Devuelve 204. |
| `DELETE /collections/{id}/references/{reference_id}` | Quita la referencia de la colección. Devuelve 204. |

La referencia incluye `id` numérico, `work`, `book`, `chapter`, `verse_start`, `verse_end`, `source`, `language` y `official_url`. El servidor genera el enlace desde el catálogo. Las colecciones inexistentes o ajenas devuelven 404. Agregar una referencia inexistente a favoritos o colecciones devuelve 404.

`POST /api/v1/social/posts` acepta `scripture_id` con la audiencia `members` o `friends`. El campo `body` puede quedar vacío si la escritura es válida, o contener una reflexión de hasta 2000 caracteres. Una referencia inválida devuelve 422. Feed, publicación individual y cola de moderación devuelven `scripture` cuando corresponda. `GET /api/v1/social/feed?mine_scriptures=true` devuelve las publicaciones espirituales propias que siguen visibles y admite los cursores habituales.

### Mi estudio

Las rutas bajo `/api/v1/spiritual/study` requieren una sesión válida. Usan `Cache-Control: no-store` y `Vary: Cookie`. Las solicitudes POST, PUT y DELETE requieren Origin permitido y CSRF. El backend obtiene el titular de la sesión y responde 404 para recursos ajenos o inexistentes. Los errores por datos inválidos devuelven 422 sin repetir el contenido.

| Método y ruta relativa | Operación |
| --- | --- |
| `GET /summary` | Diario y notas recientes, preguntas pendientes, objetivos activos y actividad reciente. |
| `POST /entries/search?limit=25` | Lista por `kind` (`journal`, `note`, `question`). Filtros opcionales `text`, `reference_id`, `collection_id`, `order` (`recent` o `oldest`) y `offset`. El texto viaja en el cuerpo. |
| `POST /entries`, `GET /entries/{id}`, `PUT /entries/{id}`, `DELETE /entries/{id}` | Alta, detalle, edición y eliminación. Los cuerpos de alta/edición incluyen `kind`, `title`, `body`, `reference_ids` y `collection_ids`. Solo las preguntas aceptan `question_status` (`pending` o `answered`) y `conclusion`. El tipo permanece fijo. |
| `POST /visits` | Registra una apertura explícita. Envía `kind: scripture` con `reference_id` o `kind: collection` con `collection_id`. |
| `GET /history` | Historial propio con `kind`, `start`, `end`, `limit` y `offset`. Los límites de fecha son inclusivos en Buenos Aires. |
| `GET /goals`, `POST /goals`, `GET /goals/{id}`, `PUT /goals/{id}`, `DELETE /goals/{id}` | Lista paginada, alta, detalle, edición y borrado. El objetivo incluye `title`, `description`, `start_date`, `target_date`, `frequency` y `target`. La respuesta añade estado y progreso. |
| `POST /goals/{id}/actions` | `action` admite `pause`, `resume`, `advance` y `complete`. Para `advance`, informar `amount` y `expected_progress`. Un avance repetido con los mismos datos no modifica dos veces el progreso. Un estado incompatible devuelve 409. |
| `GET /reminders`, `POST /reminders`, `PUT /reminders/{id}`, `DELETE /reminders/{id}` | Gestionan título, fecha de inicio (`start_date`), hora local (`at_time`), frecuencia (`once`, `daily`, `weekly`) y activación (`enabled`). |
| `GET /reminders/due` | Avisos propios activos dentro de su ventana de una hora. La consulta es pasiva y no renueva la inactividad. |

El contenido y la conclusión de cada entrada admiten hasta 12.000 caracteres cada uno. Una entrada acepta hasta 20 escrituras y 10 colecciones. Las notas admiten hasta una escritura. Si una entrada de diario no tiene título, usa su fecha de creación en Buenos Aires. La actividad guarda el tipo, fecha, hora y un identificador de destino, sin títulos ni textos privados.

### Planes de lectura

Las rutas de `/api/v1/spiritual/reading` requieren sesión y responden con `Cache-Control: no-store` y `Vary: Cookie`. Las mutaciones requieren Origin permitido y CSRF. Recursos ajenos o desconocidos devuelven 404; estados incompatibles, 409; datos inválidos, 422.

| Método y ruta relativa | Operación |
| --- | --- |
| `GET /plans`, `GET /plans/{id}` | Explorar catálogo o consultar un plan visible. El listado acepta `mine`, `limit` y `offset`. Incluye categoría, fuentes si corresponde e hitos ordenados. |
| `POST /plans`, `PUT /plans/{id}`, `DELETE /plans/{id}` | Crear y gestionar borradores personales con `title`, `description`, `objective`, `estimated_days`, `preferred_start`, `frequency`, `weekdays` y `milestones`. Cada hito tiene `title`, `description`, `day_offset` desde cero y `reference_ids`. El arreglo de hitos puede estar vacío al guardar un borrador. Para iniciar un intento se requiere al menos un hito. El orden del arreglo es el orden del recorrido. |
| `POST /plans/{id}/start` | Crea o abre el intento existente. Acepta `start_date` opcional. |
| `GET /runs`, `GET /runs/{id}`, `GET /steps/{id}/run` | Consultar intentos propios, sus hitos, progreso derivado, fechas, objetivo y recordatorio. El listado acepta `status`, `limit` y `offset`. |
| `POST /runs/{id}/actions` | Solicita `pause`, `resume`, `cancel` o confirma `complete` sobre un intento finalizado por sus hitos. |
| `POST /runs/{id}/restart` | Inicia un nuevo intento desde uno completado o cancelado, con `start_date` opcional. Conserva el anterior. |
| `PUT /runs/{id}/steps/{step_id}` | Actualiza `status`, `scheduled_date`, `note` o `studied_ids`. Los estados son `pending`, `in_progress` y `completed`. La nota admite 4.000 caracteres. |
| `PUT /runs/{id}/goal` | Vincula un `goal_id` propio compatible. Si es nulo, crea un objetivo existente del módulo de estudio para el intento. |
| `PUT /runs/{id}/reminder` | Crea o actualiza el recordatorio de estudio ligado al intento con el mismo formato que Mi estudio. |

Las frecuencias de calendario son `daily`, `weekly`, `weekdays` (lunes=0) o `custom`. El servidor valida todas las referencias, incluido que las estudiadas pertenezcan al hito. El inicio repetido devuelve el intento existente y la repetición de un reinicio devuelve el mismo sucesor. Completar un hito repetidamente no suma más avances ni duplica actividad.

### Administración de cuentas

- `DELETE /api/v1/auth/me` recibe `current_password`, confirma la credencial con el límite de intentos de cambio de contraseña, elimina la cuenta y sus datos vinculados, y cierra las sesiones. Devuelve 204 y limpia la cookie de sesión.
- `GET /api/v1/auth/admin/access` informa `can_manage_accounts` según `ACCOUNT_ADMIN_EMAILS` y `can_manage_invites` para administradores cuando el registro por invitación está habilitado.
- `GET /api/v1/auth/admin/accounts` requiere administración global. Acepta `q`, `offset` y `limit`. Devuelve correo, UUID, estado y capacidad de administrar cada cuenta.
- `POST /api/v1/auth/admin/accounts/{id}/actions` requiere administración global, origen permitido y CSRF. Recibe `action` como `suspend`, `reactivate` o `delete`. Suspender revoca sesiones y tokens de recuperación existentes. Reactivar una cuenta suspendida exige iniciar sesión de nuevo. Las cuentas de administración global están protegidas frente a acciones de este panel.

### Edición, directorio y sectores de comunidad

- `PUT /api/v1/community/units/{id}` requiere revisión comunitaria y CSRF. Edita `name`, `administrative_area` y `locality`. Se mantiene la unicidad normalizada por tipo.
- `GET /api/v1/community/units/{id}/members` está disponible para sesiones activas con o sin vinculación a la unidad. Acepta `limit` y `offset`. Devuelve solo `display_name` y `username` de cuentas activas con acceso vigente a la unidad, sin duplicarlas por múltiples vinculaciones. Respeta bloqueos bilaterales.
- `GET /api/v1/community/units/{id}/sectors` lista los sectores que pueden abrir las cuentas con acceso vigente a la unidad. `POST` en la misma ruta requiere además permiso de revisión, y recibe nombre y descripción opcional.
- `GET /api/v1/social/feed` admite `sector_id` junto con `unit_id`. `POST /api/v1/social/posts` admite `sector_id` para publicaciones comunitarias. Las consultas y publicaciones sin sector usan Comunidad general.
- La agenda acepta `sector_id` como filtro al listar y como campo al crear. Los miembros con acceso a la unidad pueden crear eventos de sus sectores. Los eventos generales siguen requiriendo permiso de revisión y se heredan por la jerarquía existente. Un evento de sector queda en la agenda de ese sector y utiliza la respuesta y el recordatorio habituales.

### Publicación con imágenes en una solicitud

`POST /api/v1/social/posts/with-images` requiere sesión, origen permitido y CSRF. Usa `multipart/form-data` con una o más partes repetidas `images`, `body` opcional y los mismos campos de audiencia (`audience`, `unit_id`, `sector_id`). Aplica el límite y la normalización WebP existentes. El resultado 201 incluye la publicación y sus medios privados. El contenido y las imágenes se confirman juntos. Un error de validación o almacenamiento revierte la publicación y limpia las cargas ya realizadas mediante el mecanismo de rollback de Media. El endpoint JSON conserva la validación de texto o referencia.

### Videos de publicaciones

- `POST /api/v1/social/posts/with-media` admite hasta un archivo `video` y las fotos permitidas. Usa los mismos campos multipart, permisos y transacción que `/posts/with-images`. Se puede publicar solo con un video.
- Los videos admiten archivos MP4 o MOV de hasta 20 MiB, dos minutos y 1080p, con H.264 de 8 bits y audio AAC opcional. Media valida los streams, los guarda como MP4 sin transcodificar y descarta metadatos de origen y pistas adicionales.
- El feed y los perfiles devuelven `video` junto con `images`. `GET /api/v1/social/media/{id}` entrega video privado con soporte de rangos simples (`206` o `416`). Cada consulta revalida la sesión y la visibilidad de la publicación. Las vistas de moderación autorizadas también permiten reproducir el video reportado.
- `PATCH /api/v1/social/posts/{id}` conserva el video actual por defecto. Acepta `keep_video=false` para quitarlo y `video` para reemplazarlo. Las eliminaciones y los reemplazos reutilizan la limpieza transaccional de archivos.

### Enlaces de video externos

Los enlaces compartidos forman parte del texto de la publicación. El reproductor web reconoce YouTube, Vimeo, Dailymotion, TikTok, la Biblioteca del Evangelio y enlaces HTTPS directos a MP4, WebM u Ogg Video. Se muestra el primer video compatible y todos los enlaces siguen disponibles.

`GET /api/v1/social/video-links/gospel?url=...` requiere sesión y devuelve `src` para páginas oficiales con un video MP4 publicado. Se consulta solo el HTML de la página oficial, con caché breve y sin seguir redirecciones. El navegador reproduce desde el CDN oficial. El servidor no descarga ni retransmite archivos de video externos.

### Vistos, colecciones públicas y presentación

- `PUT /api/v1/messaging/requests/{id}/messages/read` requiere sesión, CSRF y acceso vigente a la conversación. Recibe hasta 50 `message_ids`. Registra lecturas del destinatario de mensajes de esa conversación. La consulta de mensajes incluye `is_read` y `seen_message_id`, el mensaje propio más reciente que el otro participante vio. Consultar la API por sí solo no marca mensajes como vistos.
- Cada colección tiene `visibility` (`private` o `public`). Las nuevas y existentes son privadas por defecto. `GET /api/v1/spiritual/public-collections` pagina con `offset` y `limit`. `GET /api/v1/spiritual/public-collections/{id}` muestra nombre, descripción y referencias. Requiere sesión y respeta bloqueos; los registros de estudio y las mutaciones son de uso exclusivo del titular.
- `PATCH /api/v1/profile/me` acepta `presentation` con `member_activity` (`active` o `inactive`), `presentation_age` (12 a 120), `temple_recommend` (booleano) y `marital_status` (`married`, `single`, `widowed` o `divorced`). Los campos completados son visibles para quienes ya tienen acceso al perfil. La edad de presentación es declarada y está separada de la fecha privada que se usa para autorizar mensajes.
- `GET /api/v1/spiritual/daily` incluye `excerpt` con texto, edición y fuente cuando existe una cita autorizada. El calendario explícito conserva su prioridad. La rotación automática usa pasajes bíblicos de Reina Valera 1909, de dominio público.

### Actualización de bandejas

Las consultas GET de `/api/v1/notifications`, `/api/v1/notifications/warnings`, `/api/v1/friends` y `/api/v1/messaging/requests` admiten `passive=true` para refrescar los datos sin renovar el plazo de inactividad de la sesión. Conservan los mismos permisos, cursores y reglas de caché. El resumen de actividad y la consulta de amistades conectadas son siempre pasivos.

### Panel de Inicio

- `PUT /api/v1/friends/presence` registra presencia temporal de la sesión autenticada durante 90 segundos. La solicitud usa un método que requiere preflight CORS y exige un origen permitido. Una pestaña visible renueva la marca cada 30 segundos.
- `GET /api/v1/friends/online` devuelve hasta seis amistades aceptadas conectadas por defecto. Aplica bloqueos bilaterales y omite sesiones revocadas, vencidas o inactivas. Cada elemento contiene solo el identificador de amistad y el nombre y usuario visibles.
- `GET /api/v1/community/events/upcoming` devuelve hasta cinco eventos futuros por defecto, en orden de inicio, de las unidades y sectores accesibles. Cada evento aparece una vez. La interfaz también quita los eventos cuando llega su hora de inicio, incluso si queda abierta entre consultas.
- El panel reutiliza `GET /api/v1/community/units/me` para las vinculaciones vigentes y sus unidades superiores activas. Las consultas periódicas de presencia y eventos son pasivas y no renuevan la sesión.
- `GET /api/v1/community/units/suggested` requiere sesión activa y devuelve hasta cinco unidades del directorio. Excluye las comunidades a las que ya se tiene acceso y las solicitudes pendientes de la cuenta. Ordena por cantidad de amistades activas con acceso aprobado directo o heredado, y después por nombre e ID. Respeta bloqueos en ambos sentidos y devuelve únicamente los datos públicos de las unidades.

### Actividad de perfiles

- `GET /api/v1/profile/activity/posts` lista publicaciones visibles del perfil por fecha y admite `photos_only=true` para la galería. Usa `before` y `before_id` como cursor. Las fotos se abren desde los medios autenticados de cada publicación.
- `GET /api/v1/profile/activity/collections` devuelve solo las colecciones públicas del perfil y pagina con `offset` y `next_offset`. Los enlaces abren la vista pública de Espiritualidad.
- Ambas rutas usan el perfil propio cuando se omiten `kind` y `source_id`. Para un perfil ajeno se pasan ambos parámetros y se autoriza el contenido visible (`post` o `comment`) o la amistad aceptada (`friend`) en cada consulta. Las rutas mantienen las reglas de audiencia y bloqueo de cada recurso.

### Edición de publicaciones y búsqueda de personas

- `PATCH /api/v1/social/posts/{post_id}` usa `multipart/form-data`. Recibe `body`, `version` con el valor de `updated_at`, los identificadores repetidos `keep_image_ids` de las fotos que se conservan y las nuevas partes `images`. Requiere autoría, acceso vigente y CSRF. Devuelve 409 si la versión cambió y 422 si se intenta dejar sin contenido la publicación. Se conservan la audiencia, la referencia de escritura y las interacciones.
- `POST /api/v1/profile/people/search` recibe `term` en el cuerpo, acepta nombre, apellido o @usuario. La búsqueda por nombre ignora mayúsculas y diacríticos del español. Pagina con `offset` y `next_offset`. Requiere sesión activa y CSRF. Devuelve nombre visible, usuario y foto de cuentas activas con nombre de usuario, con exclusión de bloqueos bilaterales. Los detalles del perfil se conceden según las reglas de amistad y comunidad compartida.
- `GET /api/v1/profile/people/suggestions` usa la visibilidad del directorio, admite `limit` de 1 a 20 (6 por defecto) y excluye cualquier amistad o solicitud existente. Prioriza cuentas con más amistades activas en común y luego coincidencias de vinculaciones aprobadas a unidades o a sus unidades superiores activas. Aplica bloqueos bilaterales al resultado y a los contactos que sirven de vínculo. Devuelve la identidad visible y dos indicadores, `mutual_friends` y `related_community`.
- `GET /api/v1/profile/from-directory/{profile_id}` y su ruta `/avatar` aplican los mismos permisos de búsqueda. Los detalles adicionales requieren una amistad o comunidad compartida. La actividad de perfil admite `kind=person` y el identificador de perfil.

### Búsquedas recientes y contacto desde perfiles

- `GET /api/v1/profile/people/history` devuelve las cinco búsquedas más recientes de la sesión. Una búsqueda válida de primera página actualiza el historial, sin duplicados por mayúsculas o prefijo @. `DELETE` en la misma ruta permite borrarlo y requiere CSRF.
- `GET /api/v1/profile/contact` recibe el origen autorizado del perfil (`kind`, `source_id`) y devuelve los estados de amistad y conversación. `POST` acepta el mismo origen y una acción (`friendship`, `accept_friendship`, `message`). Reutiliza los permisos de amistad, aceptación, edad y comunidad compartida.
- `GET /api/v1/messaging/requests/{id}` permite abrir una conversación aceptada cuando el lector conserva acceso.

## Invitaciones de registro del piloto

Con `REGISTRATION_INVITE_ONLY=true`, `POST /api/v1/auth/register` requiere un `invitation_token` para abrir una cuenta. Los correos de `ACCOUNT_ADMIN_EMAILS` pueden registrarse sin enlace para iniciar la administración. El alta crea una cuenta pendiente de verificación y consume el enlace en la misma transacción. Si falla el envío o el correo ya tiene cuenta, la invitación permanece disponible. Un enlace inválido, revocado, vencido o usado devuelve HTTP 400.

- `POST /api/v1/auth/admin/invitations` devuelve HTTP 201 con ID, fecha de creación, fecha de vencimiento y el enlace. Requiere administración global, origen permitido y CSRF.
- `GET /api/v1/auth/admin/invitations` lista las invitaciones pendientes para administradores globales. La lista contiene ID y fechas.
- `DELETE /api/v1/auth/admin/invitations/{id}` revoca una invitación pendiente. Requiere administración global, origen permitido y CSRF. Devuelve HTTP 204 al revocar y 404 cuando ya no está disponible.

Los enlaces vencen a los 7 días. La URL lleva el token en el fragmento y PostgreSQL almacena su hash. El comando de limpieza de identidad elimina las invitaciones una semana después de su vencimiento.

## Panel interno

Las operaciones bajo `/api/v1/admin` reutilizan la sesión y la protección CSRF de Identity. `GET /access` entrega capacidades sin datos de terceros. El resto declara un permiso específico en backend. Las mutaciones exigen confirmación de contraseña reciente mediante `POST /session`; ante una autorización vencida devuelven 403. La búsqueda global y la de cuentas aplican CSRF y toman los términos en el cuerpo. Las listas usan `offset`, `limit` y `next_offset`.

`POST /api/v1/profile/report/{kind}/{source_id}` reporta un perfil ya visible desde su fuente autorizada. El endpoint de reportes admite además `image` (imagen de una publicación accesible) y `sector` (sector de una unidad del usuario). `minor_safety` genera prioridad sensible. `POST /api/v1/community/membership-requests/{id}/reply` acepta un mensaje breve exclusivamente del solicitante cuando el caso requiere información adicional. `GET /api/v1/notifications/warnings` devuelve advertencias del titular sin datos de operadores.

El inventario de rutas, permisos y alcance figura en [Panel interno](../product/ADMIN_PANEL.md).

### Temas de clase, actividades y discursos

- `GET` y `POST /api/v1/community/units/{unit_id}/sectors/{sector_id}/classes` listan y comparten temas por sector. Requieren acceso vigente a la unidad y una asignación al espacio de clase de ese sector. Cada tema tiene título, fecha de clase y texto opcional. `DELETE /classes/{topic_id}` requiere autoría. La asignación a otro sector no habilita estos temas.
- Los revisores con acceso vigente a la unidad administran asignaciones en `GET` y `POST /classes/members` y `DELETE /classes/members/{account_id}`. El alta usa un @usuario con acceso a la unidad. El permiso de revisión habilita la gestión de accesos. Para leer temas, también se requiere una asignación explícita.
- La agenda conserva las rutas `/events`. La respuesta a una actividad admite `share_attendance`, falso por defecto. Solo las confirmaciones compartidas exponen el nombre visible o @usuario en la agenda, sujeto al acceso vigente y los bloqueos. Los recordatorios siguen siendo privados.
- `GET` y `POST /api/v1/spiritual/study/talks` listan y crean discursos privados. `GET`, `PUT` y `DELETE /talks/{id}` operan exclusivamente sobre discursos del titular. Se guardan el título, la fecha opcional, pensamientos, el texto y las fuentes en orden. Cada fuente admite una nota propia y apunta a una escritura sugerida o personalizada, o a un enlace HTTPS oficial.
