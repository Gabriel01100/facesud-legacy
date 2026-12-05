# Ecosistema espiritual de FaceSud

Espiritualidad reúne una escritura del día, un explorador de referencias, favoritos privados, colecciones privadas y las escrituras que la cuenta compartió. Se accede desde el menú principal de una sesión activa.

## Catálogo y selección diaria

El catálogo inicial en español incluye 11 referencias del Antiguo Testamento, Nuevo Testamento, Libro de Mormón, Doctrina y Convenios y Perla de Gran Precio. Cada entrada identifica obra, libro, capítulo, versículos, fuente oficial e idioma. El explorador permite filtrar por obra y buscar por referencia.

El servidor usa `America/Argentina/Buenos_Aires` para determinar el día. Todas las cuentas reciben la misma selección. Una fecha programada en `spiritual_daily_scriptures` tiene prioridad. Las fechas sin programación usan una rotación fija de las referencias iniciales. En operación, los cambios de calendario se preparan para fechas futuras y se conservan el orden y los identificadores de la rotación original. Esta primera etapa prepara el calendario en base de datos sin exponer edición por interfaz o API.

## Favoritos, colecciones y publicaciones

La tabla de favoritos conserva una fila por cuenta y referencia. Las colecciones pertenecen a una sola cuenta; su titular puede crearlas, editar el nombre y la descripción, eliminarlas y gestionar sus referencias. Un favorito y una entrada de colección son independientes. Las rutas de colecciones aplican el filtro de titularidad incluso para lectura y devuelven 404 si la colección es ajena.

Compartir usa una publicación personal existente en Inicio. Las amistades aceptadas que conservan acceso pueden ver el enlace de la escritura y la reflexión personal opcional. Los bloqueos, el ocultamiento, los comentarios, las reacciones, el acceso al perfil del autor, los reportes y la eliminación siguen las reglas de Social. El texto escrito por el usuario se identifica como reflexión personal. Mis publicaciones espirituales permite volver a abrir las publicaciones propias visibles y paginarlas.

## Arquitectura e integridad

El módulo Spiritual administra el catálogo, el calendario y la biblioteca privada. Una FK opcional en `social_posts` adjunta la referencia. PostgreSQL restringe las referencias inválidas y las adjunciones a publicaciones personales. Las claves compuestas hacen idempotente la incorporación a favoritos y colecciones. El borrado de colecciones o cuentas deja que las FKs eliminen las relaciones dependientes. Las lecturas autenticadas son privadas y las escrituras requieren Origin permitido y CSRF.

Ver el inventario de rutas y formatos en [Contratos de API](../architecture/API_CONTRACTS.md). Para instalar el módulo, ejecutar las migraciones hasta `0023_spiritual_ecosystem`. Al revertir se pierden los datos de la biblioteca y la programación, y los posts conservan sus interacciones. Los posts que solo tenían una referencia conservan su cita como texto y los demás conservan su reflexión.

## Biblioteca del Evangelio y derechos de autor

La capa de enlaces genera URLs HTTPS al sitio oficial `www.churchofjesuschrist.org` con idioma `spa`, selector de versículos y ancla. El navegador abre la versión web, y el sistema operativo puede delegar el enlace si tiene una asociación válida. Esta versión no incluye un esquema propio de enlaces nativos. Solo almacena referencias y procedencia; la lectura del texto se hace en la fuente oficial. No utiliza una API de terceros ni extrae textos. Cualquier integración futura deberá verificar el formato oficial de navegación y los derechos de reproducción por fuente e idioma antes de incorporar textos.

## Etapa 2 — Mi estudio

- **Resumen.** Muestra las tres entradas y notas más recientes, hasta tres preguntas pendientes y objetivos activos, y las cinco últimas actividades.
- **Diario espiritual.** Crear, abrir, editar y eliminar entradas con título opcional y texto. La búsqueda permite combinar palabras, escritura y colección, y ordenar las entradas por fecha.
- **Mis notas.** Cada nota tiene una escritura. Se pueden crear varias notas para el mismo pasaje y abrirlas desde el catálogo, las favoritas o una colección. El diario y las preguntas admiten varias escrituras. Los tres tipos de registro admiten vínculos a las colecciones privadas de la Etapa 1.
- **Mis preguntas.** Una pregunta puede pasar de pendiente a investigada o respondida, con referencias y una conclusión personal.
- **Historial.** Registra aperturas explícitas de enlaces oficiales y de colecciones, escrituras agregadas a favoritas, altas de registros personales, cambios de colecciones y objetivos completados. Se deduplica por cuenta, día local, actividad y recurso. Permite filtrar por rango de fechas y tipo y abrir el recurso relacionado. Al eliminar un registro, objetivo o colección, se quita su actividad asociada. Quitar una escritura de favoritas conserva el hecho histórico y el acceso a la referencia oficial.
- **Mis objetivos.** Cada objetivo tiene fechas, frecuencia opcional, estado y una meta de avances elegida por el usuario. Se puede pausar, reactivar, registrar avances o completar. La frecuencia sirve como referencia personal y no crea avances automáticos.
- **Recordatorios.** Se configuran con fecha inicial, hora de Buenos Aires y repetición única, diaria o semanal. Se pueden activar, desactivar y eliminar. El aviso aparece en FaceSud durante la hora posterior al horario elegido, mientras se consulta una sesión activa. Los avisos vencen incluso si la cuenta estaba fuera de la aplicación en ese momento.

### Datos y privacidad

`study_entries` concentra diario, notas y preguntas, con una referencia directa obligatoria para notas. `study_entry_references` conecta otras entradas con el catálogo y `study_entry_collections` con colecciones propias. El borrado de una colección elimina solo los vínculos, y conserva las entradas. `study_goals`, `study_activity` y `study_reminders` conservan el avance, el historial sin copias de texto y las preferencias de recordatorio respectivamente. La migración `0024_personal_study` agrega estas tablas. Su reversión elimina los datos de estudio y conserva los datos de la Etapa 1.

El backend deriva el titular de la sesión y devuelve 404 ante identificadores ajenos. Las mutaciones y búsquedas requieren CSRF y origen permitido. Los términos de búsqueda viajan en el cuerpo y los errores de validación omiten los valores ingresados. React presenta el texto como texto plano. Las rutas son privadas, sin caché y separadas de Social, perfiles, moderación y avisos comunitarios. Los recordatorios se calculan en cada consulta en segundo plano y no renuevan la sesión.

### Próximas etapas

Una próxima etapa puede ofrecer planes de lectura individuales con hitos y referencias oficiales elegidas por el usuario. Los grupos, desafíos, sincronización externa y edición administrativa del calendario de escritura del día permanecen fuera de esta etapa.
