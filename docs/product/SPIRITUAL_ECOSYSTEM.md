# Ecosistema espiritual de FaceSud

Espiritualidad reúne una escritura del día, un explorador de referencias, favoritos privados, colecciones de referencias y las escrituras que la cuenta compartió. Se accede desde el menú principal de una sesión activa.

## Catálogo y selección diaria

El catálogo inicial en español incluye 11 referencias del Antiguo Testamento, Nuevo Testamento, Libro de Mormón, Doctrina y Convenios y Perla de Gran Precio. Cada entrada identifica obra, libro, capítulo, versículos, fuente oficial e idioma. El explorador permite filtrar por obra y buscar por referencia.

El servidor usa `America/Argentina/Buenos_Aires` para determinar el día. Todas las cuentas reciben la misma selección. Una fecha programada en `spiritual_daily_scriptures` tiene prioridad. Las fechas sin programación usan una rotación fija de las referencias bíblicas con texto autorizado. Esta primera etapa prepara el calendario en base de datos sin exponer edición por interfaz o API.

## Favoritos, colecciones y publicaciones

La tabla de favoritos conserva una fila por cuenta y referencia. Las colecciones pertenecen a una sola cuenta; su titular puede crearlas, editar el nombre y la descripción, eliminarlas y gestionar sus referencias. Un favorito y una entrada de colección son independientes. Las rutas de administración aplican el filtro de titularidad y devuelven 404 si la colección es ajena. La vista de colecciones públicas tiene rutas de lectura separadas.

Compartir usa una publicación personal existente en Inicio. Los miembros con vinculación vigente pueden ver el enlace de la escritura y su reflexión opcional, según las reglas de visibilidad de Inicio. Los bloqueos, el ocultamiento, los comentarios, las reacciones, el acceso al perfil del autor, los reportes y la eliminación siguen las reglas de Social. El texto escrito por el usuario se identifica como reflexión personal. Mis publicaciones espirituales permite volver a abrir las publicaciones propias visibles y paginarlas.

## Arquitectura e integridad

El módulo Spiritual administra el catálogo, el calendario y la biblioteca de referencias. Una FK opcional en `social_posts` adjunta la referencia. PostgreSQL restringe las referencias inválidas y las adjunciones a publicaciones personales. Las claves compuestas hacen idempotente la incorporación a favoritos y colecciones. El borrado de colecciones o cuentas deja que las FKs eliminen las relaciones dependientes. Las lecturas requieren sesión y las escrituras requieren Origin permitido y CSRF.

Ver el inventario de rutas y formatos en [Contratos de API](../architecture/API_CONTRACTS.md). Para instalar el módulo, ejecutar las migraciones hasta `0023_spiritual_ecosystem`. Al revertir se pierden los datos de la biblioteca y la programación, y los posts conservan sus interacciones. Los posts que solo tenían una referencia conservan su cita como texto y los demás conservan su reflexión.

## Biblioteca del Evangelio y derechos de autor

La capa de enlaces genera URLs HTTPS al sitio oficial `www.churchofjesuschrist.org` con idioma `spa`, selector de versículos y ancla. El navegador abre la versión web, y el sistema operativo puede delegar el enlace si tiene una asociación válida. Esta versión no incluye un esquema propio de enlaces nativos. El catálogo guarda referencias y procedencia. La escritura del día puede mostrar citas de dominio público. Cada referencia conserva su enlace a la fuente oficial. Cualquier incorporación de nuevos textos requiere verificar los derechos de reproducción por fuente e idioma.

## Etapa 2 — Mi estudio

Mi estudio abre en **Discursos** y muestra accesos directos a Diario espiritual, Mis preguntas, Planes de lectura y Mis notas. Planes de lectura abre en otra pestaña. Resumen, Historial, Mis objetivos y Recordatorios están en el menú **Más**.

- **Resumen.** Muestra las tres entradas y notas más recientes, hasta tres preguntas pendientes y objetivos activos, y las cinco últimas actividades.
- **Mi diario.** Crear, abrir, editar y eliminar entradas con texto y título opcional. Si lo dejás en blanco, se usa la fecha de creación en Buenos Aires. La búsqueda permite combinar palabras, escritura y colección, y ordenar las entradas por fecha. El calendario y los recuerdos consultan el historial privado en la zona horaria de Buenos Aires. Las fotografías y los estados de ánimo quedan pendientes de soporte de guardado para el diario.
- **Mis notas.** Las notas pueden vincularse a una escritura. El ícono de nota rápida del encabezado permite guardar una nota privada desde cualquier vista del espacio autenticado. Se pueden crear varias notas para el mismo pasaje y abrirlas desde el catálogo, las favoritas o una colección. El diario y las preguntas admiten varias escrituras. Los tres tipos de registro admiten vínculos a las colecciones propias.
- **Mis preguntas.** Una pregunta puede pasar de pendiente a investigada o respondida, con referencias y una conclusión personal.
- **Historial.** Registra aperturas explícitas de enlaces oficiales y de colecciones, escrituras agregadas a favoritas, altas de registros personales, cambios de colecciones y objetivos completados. Se deduplica por cuenta, día local, actividad y recurso. Permite filtrar por rango de fechas y tipo y abrir el recurso relacionado. Al eliminar un registro, objetivo o colección, se quita su actividad asociada. Quitar una escritura de favoritas conserva el hecho histórico y el acceso a la referencia oficial.
- **Mis objetivos.** Cada objetivo tiene fechas, frecuencia opcional, estado y una meta de avances elegida por el usuario. Se puede pausar, reactivar, registrar avances o completar. La frecuencia sirve como referencia personal y no crea avances automáticos.
- **Recordatorios.** Se configuran con fecha inicial, hora de Buenos Aires y repetición única, diaria o semanal. Se pueden activar, desactivar y eliminar. El aviso aparece en FaceSud durante la hora posterior al horario elegido, mientras se consulta una sesión activa. Los avisos vencen incluso si la cuenta estaba fuera de la aplicación en ese momento.

### Datos y privacidad

`study_entries` concentra diario, notas y preguntas, con una referencia directa opcional para notas desde la migración `0035_standalone_study_notes`. Para revertir esa migración hay que resolver primero las notas sin escritura, ya que la restricción anterior requiere el vínculo. `study_entry_references` conecta otras entradas con el catálogo y `study_entry_collections` con colecciones propias. El borrado de una colección elimina solo los vínculos, y conserva las entradas. `study_goals`, `study_activity` y `study_reminders` conservan el avance, el historial sin copias de texto y las preferencias de recordatorio respectivamente. La migración `0024_personal_study` agrega estas tablas. Su reversión elimina los datos de estudio y conserva los datos de la Etapa 1.

El backend deriva el titular de la sesión y devuelve 404 ante identificadores ajenos. Las mutaciones y búsquedas requieren CSRF y origen permitido. Los términos de búsqueda viajan en el cuerpo y los errores de validación omiten los valores ingresados. React presenta el texto como texto plano. Las rutas son privadas, sin caché y separadas de Social, perfiles, moderación y avisos comunitarios. Los recordatorios se calculan en cada consulta en segundo plano y no renuevan la sesión.

### Próximas etapas

Los grupos, desafíos, sincronización externa y edición administrativa del calendario de escritura del día permanecen fuera de esta etapa.


## Etapa 3 — Planes de lectura y recorridos

En **Mi estudio → Planes de lectura**, Explorá el catálogo, creá un plan privado o abrí tus intentos activos, pausados, completados y cancelados. El resumen muestra próximos hitos y últimos avances. Los dos recorridos iniciales fueron preparados por FaceSud con referencias del catálogo oficial en español. La categoría de plan oficial se reserva para un recorrido con procedencia y enlace verificados. Los planes personales permanecen privados.

### Definición, intentos y calendario

La definición contiene título, descripción, objetivo, duración, fecha sugerida y frecuencia. Se puede guardar como borrador sin hitos. Para iniciar un intento, debe tener al menos uno. Un hito es un paso del plan de lectura con una o más escrituras del catálogo. La vista y el formulario explican cómo crearlo y registrar su avance. Se puede editar, reordenar o eliminar un borrador antes de iniciar su primer intento. Iniciar fija esa definición para conservar los recorridos anteriores y crea un intento personal con sus propias fechas y estados. Cada cuenta puede tener un solo intento activo o pausado de una definición. Volver a pedir el inicio abre el intento ya creado; reiniciar un intento terminado genera uno nuevo, con progreso, notas, objetivo y recordatorio propios. El anterior se mantiene en Mis planes.

El calendario usa fechas locales de Buenos Aires. Una frecuencia diaria avanza de a un día, la semanal de a siete, la de días elegidos usa los días de la semana indicados y la personalizada usa el día de plan especificado en cada hito. La fecha estimada de fin del intento es la última fecha programada. Los hitos pendientes se pueden reprogramar a partir del inicio. Los atrasos orientan el calendario y no alteran el progreso. Pausar conserva las fechas y el avance; reanudar restablece el seguimiento. Cancelar conserva el intento como historial.

Para cada hito se puede indicar pendiente, en progreso o completado, seleccionar referencias estudiadas y guardar una nota privada. El servidor calcula el progreso por la cantidad de hitos completados y finaliza el intento al completar el último. Los hitos completados conservan su estado y fecha. Los intentos terminados quedan disponibles para consulta. Las referencias se abren en la Biblioteca del Evangelio y permiten usar favoritas, colecciones y notas por escritura de las etapas anteriores.

### Objetivos, recordatorios e historial

Cada intento puede crear un objetivo o vincular uno propio activo, con meta igual al número de hitos, sin avances y sin otro intento asociado. Se sincroniza el avance ya acumulado y cada hito completado suma una sola unidad. Mientras el intento está activo o en pausa, los avances se administran desde el plan; la ficha de Mi estudio enlaza al intento.

Se usa el recordatorio existente de Mi estudio, con fecha, horario y frecuencia única, diaria o semanal. El aviso se muestra dentro de FaceSud en su ventana ordinaria de una hora, si el intento está activo y tiene un hito pendiente para hoy, mañana o atrasado. Se puede modificar, desactivar o borrar desde Mi estudio. Los sucesos de inicio, pausa, reanudación, cierre y avance se guardan en el historial privado con acceso al intento o hito.

### Datos, permisos y límites

La migración `0025_reading_plans` agrega las definiciones, hitos, referencias a escrituras, intentos, estados de hito y referencias estudiadas. Vincula intentos con objetivos y recordatorios existentes, y amplía los tipos del historial. Su reversión conserva los datos de las etapas anteriores y elimina los intentos, recordatorios vinculados y sucesos de lectura. Las definiciones de catálogo se publican mediante migraciones y las rutas de edición solo operan sobre borradores del titular. La API valida la pertenencia de cada intento e hito, y toma el progreso de sus propios estados persistidos. Requiere sesión, origen permitido y CSRF para mutaciones.

Los planes usan las referencias disponibles en el catálogo de Espiritualidad. La lectura completa se hace en la fuente oficial. La carga de imágenes en planes y la importación de programas oficiales quedan pendientes de un flujo propio de almacenamiento privado y verificación de procedencia. La siguiente ampliación puede agregar más referencias y recorridos editoriales, conservando los intentos anteriores.

## Escritura del día y visibilidad de colecciones

Inicio muestra una vista breve de la escritura del día antes del feed. Desde la tarjeta se puede guardar, compartir o abrir el pasaje completo en Espiritualidad. La rotación automática usa las referencias bíblicas con texto de la edición Reina Valera 1909 de dominio público distribuida por eBible. Las fechas programadas mantienen la selección editorial, y se muestra el texto solo cuando existe una cita autorizada para el pasaje programado. [Datos de la edición](https://ebible.org/bible/details.php?id=spaRV1909)

Podés compartir una colección de referencias con otras cuentas de FaceSud desde Mis colecciones. Si volvés a marcarla como privada, su vista pública queda deshabilitada. Las notas y otros registros personales vinculados a la colección se mantienen privados.
