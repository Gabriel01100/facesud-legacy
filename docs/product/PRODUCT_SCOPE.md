# Alcance del producto

## Propósito
FaceSud busca facilitar la interacción comunitaria en un espacio social digital independiente. No debe presentarse como producto oficial ni insinuar integración institucional sin autorización formal.

## Lanzamiento
Piloto inicial en una rama local; expansión conceptual a barrios y estacas y, a futuro, otros países. La jerarquía debe ser configurable.

## MVP
- Registro, autenticación, recuperación de acceso y perfil básico.
- Solicitud de vinculación a unidad y consulta de estado.
- Publicaciones de texto e imágenes, feed, reacciones y comentarios.
- Solicitudes de amistad y gestión de amistades.
- Notificaciones internas.
- Chat bajo modalidad `request`, conforme a la decisión D-015.
- Aportes voluntarios bajo modalidad `both`, conforme a la decisión D-016.
- Reportes, bloqueos, moderación y límites contra spam.
- Revisión de solicitudes de unidad por responsables designados para el piloto.

## Primera entrega social implementada
- Publicaciones de texto de hasta 2.000 caracteres.
- Feed cronológico por unidad comunitaria aprobada.
- La vinculación aprobada permite elegir la unidad propia o una unidad superior activa. Cada feed de Comunidad muestra publicaciones de la unidad seleccionada. Una cuenta activa con correo verificado puede publicar y descubrir publicaciones en Inicio. El orden prioriza las amistades aceptadas, las interacciones previas con el autor y la actualidad del contenido.
- Solo el autor puede eliminar su publicación.
- Comentarios de texto de hasta 1.000 caracteres y una reacción positiva por cuenta/publicación, restringidos a cuentas con acceso a la unidad de la publicación.
- Las publicaciones admiten hasta cuatro imágenes privadas por publicación. Solo el autor puede adjuntarlas y solo las cuentas con acceso a la publicación pueden verlas. La fotografía de perfil se almacena como WebP privado y se comparte en la ficha comunitaria autorizada.

- Los miembros pueden reportar publicaciones y comentarios que tengan permiso de ver. Los moderadores configurados para el piloto pueden desestimar los reportes u ocultar el contenido.

- El autor recibe una notificación interna cuando otra cuenta comenta su publicación. Al abrir el aviso se registra como leído.

## Fuera del MVP
Marketplace, publicidad, integración con sistemas/directorios institucionales y verificación automática con número de miembro. Los grupos y las funciones avanzadas de eventos quedan pendientes de especificación. Los detalles de aportes y las salvaguardas operativas adicionales siguen pendientes.

## Privacidad de perfiles
- Los perfiles son privados por defecto.
- El titular puede consultar su propio perfil.
- Otros usuarios solo pueden consultar un perfil cuando su propia vinculación comunitaria haya sido aprobada.
- La autenticación de una cuenta no equivale a aprobación comunitaria.
- En el piloto, una vinculación provisional aprobada permite abrir una ficha de otro autor desde una publicación o comentario visible. La ficha muestra nombre visible, usuario, biografía y foto en el contexto de ese contenido.
- La autorización debe verificarse en el servidor para vistas individuales, listados, búsquedas y recursos relacionados.

## Restricciones
La verificación de unidad será provisional/administrativa, no institucional. No recopilar número de miembro ni documentos en esta etapa; nunca exponerlos en perfiles. Un número por sí solo no prueba identidad. El registro exige una edad declarada de al menos 12 años. Los mensajes aplican compatibilidad de edades y consentimiento del destinatario. Siguen pendientes las obligaciones legales de consentimiento, moderación reforzada y respuesta a incidentes.

## Criterios de aceptación
Las operaciones se autorizan en servidor; los perfiles respetan D-023 y no son visibles para usuarios sin vinculación comunitaria aprobada; las respuestas API solo exponen campos permitidos; usuarios pueden gestionar contenido propio, amistades, reportes y bloqueos; acciones de moderación quedan auditadas; funcionalidades críticas tienen pruebas automatizadas.

## Diferencia entre MVP y primera versión ejecutable
El MVP describe el alcance previsto. La aplicación actual incluye los flujos de identidad, comunidad, feed y revisión de reportes descritos en el README.

## Eventos comunitarios

Las cuentas autorizadas para revisar comunidades pueden publicar eventos en las unidades a las que tienen acceso. Cada evento incluye nombre, tipo, inicio y autoridad que preside. Aparece también en las agendas de unidades descendientes activas. Los miembros pueden aceptar o declinar y activar por separado un recordatorio en FaceSud durante las 24 horas previas al inicio.

## Ecosistema espiritual — Etapa 1

Escritura del día, exploración de referencias oficiales en español, favoritos, colecciones privadas y publicaciones de escrituras con reflexión opcional en Inicio. La lectura del texto se realiza en la Biblioteca del Evangelio. Ver el [alcance de Espiritualidad](SPIRITUAL_ECOSYSTEM.md).

## Ecosistema espiritual — Etapa 2

Mi estudio incluye diario, notas, preguntas, colecciones asociadas, historial, objetivos y recordatorios en la aplicación. El contenido y el progreso son accesibles únicamente desde la cuenta que los creó. Ver [Mi estudio](SPIRITUAL_ECOSYSTEM.md#etapa-2--mi-estudio).

## Ecosistema espiritual — Etapa 3

Planes de lectura individuales con catálogo de FaceSud, borradores privados, intentos, calendario configurable, hitos, progreso y reinicio con historial. Reutiliza escrituras, objetivos, recordatorios y actividad privada. Ver [Planes de lectura](SPIRITUAL_ECOSYSTEM.md#etapa-3--planes-de-lectura-y-recorridos).

## Administración de cuentas y comunidades

Seguridad permite eliminar la cuenta propia tras confirmar la contraseña. La administración global de cuentas se asigna por separado y permite suspender, reactivar y eliminar. Los revisores pueden cambiar nombre y ubicación de una comunidad y crear sectores en unidades a las que tienen acceso. Cada unidad tiene Comunidad general y sectores con publicaciones y agenda del mismo módulo. Los integrantes pueden publicar y organizar eventos en los sectores de la unidad. El directorio de miembros está disponible para cuentas autenticadas y muestra nombre visible y @usuario.
