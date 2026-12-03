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
- La vinculación aprobada permite elegir la unidad propia o una unidad superior activa. Cada feed de Comunidad muestra publicaciones de la unidad seleccionada. Inicio muestra publicaciones visibles de amistades aceptadas.
- Solo el autor puede eliminar su publicación.
- Comentarios de texto de hasta 1.000 caracteres y una reacción positiva por cuenta/publicación, restringidos a cuentas con acceso a la unidad de la publicación.
- Las publicaciones admiten hasta cuatro imágenes privadas por publicación. Solo el autor puede adjuntarlas y solo las cuentas con acceso a la publicación pueden verlas. La fotografía de perfil se almacena como WebP privado y solo el titular puede consultarla; no se expone en el feed ni a otros usuarios hasta definir el acceso a perfiles ajenos conforme a D-023.

- Los miembros pueden reportar publicaciones y comentarios que tengan permiso de ver. Los moderadores configurados para el piloto pueden desestimar los reportes u ocultar el contenido.

- El autor recibe una notificación interna cuando otra cuenta comenta su publicación. Al abrir el aviso se registra como leído.

## Fuera del MVP
Marketplace, publicidad, integración con sistemas/directorios institucionales y verificación automática con número de miembro. Grupos y eventos quedan pendientes de especificación. Los detalles funcionales del chat y de los aportes deben especificarse antes de sus respectivas implementaciones.

## Privacidad de perfiles
- Los perfiles son privados por defecto.
- El titular puede consultar su propio perfil.
- Otros usuarios solo pueden consultar un perfil cuando su propia vinculación comunitaria haya sido aprobada.
- La autenticación de una cuenta no equivale a aprobación comunitaria.
- En el piloto, una vinculación provisional aprobada permite abrir una ficha de otro autor desde una publicación o comentario visible. La ficha muestra el nombre visible y el usuario en el contexto de esa publicación.
- La autorización debe verificarse en el servidor para vistas individuales, listados, búsquedas y recursos relacionados.

## Restricciones
La verificación de unidad será provisional/administrativa, no institucional. No recopilar número de miembro ni documentos en esta etapa; nunca exponerlos en perfiles. Un número por sí solo no prueba identidad. No habilitar menores hasta resolver edad/consentimiento, obligaciones legales, moderación reforzada y respuesta a incidentes.

## Criterios de aceptación
Las operaciones se autorizan en servidor; los perfiles respetan D-023 y no son visibles para usuarios sin vinculación comunitaria aprobada; las respuestas API solo exponen campos permitidos; usuarios pueden gestionar contenido propio, amistades, reportes y bloqueos; acciones de moderación quedan auditadas; funcionalidades críticas tienen pruebas automatizadas.

## Diferencia entre MVP y primera versión ejecutable
El MVP describe el alcance previsto. La aplicación actual incluye los flujos de identidad, comunidad, feed y revisión de reportes descritos en el README.
