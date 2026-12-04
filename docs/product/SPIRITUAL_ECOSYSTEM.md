# Ecosistema espiritual de FaceSud — Etapa 1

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

## Próximas etapas

La siguiente ampliación propuesta es administrar y revisar el calendario desde una vista para responsables, con programación de fechas futuras. El diario, los grupos, los planes de lectura, los desafíos y la sincronización externa quedan para etapas posteriores.
