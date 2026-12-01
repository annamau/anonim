'use strict';

// Only explicitly marked UI copy is translated. Case data never enters a DOM scan.
(() => {
  const english = {
    'Ir al contenido': 'Skip to content',
    'Documento': 'Document',
    'Modelo': 'Model',
    'Revisión': 'Review',
    'Copia': 'Copy',
    'Privacidad y ayuda': 'Privacy and help',
    'Nuevo archivo': 'New file',
    'Cerrar aviso': 'Dismiss message',
    'Preparar documento': 'Prepare document',
    'Carga un PDF': 'Upload a PDF',
    'Suelta un PDF': 'Drop a PDF',
    'Elegir archivo': 'Choose file',
    'Hasta 15 MiB · 50 páginas': 'Up to 15 MiB · 50 pages',
    'Continuar': 'Continue',
    'Elige un modelo': 'Choose a model',
    'Lecturas de': 'Readings for',
    'Borrar marcas': 'Erase marks',
    'Borrar marcas: pulsa una sugerencia o arrastra para rodear las que quieras retirar. Sólo se borran las totalmente incluidas.': 'Erase marks: click a suggestion or drag around the marks you want to remove. Only fully enclosed marks are erased.',
    '{count} marcas dentro del área. Suelta para borrarlas.': '{count} marks inside the area. Release to erase them.',
    'Modelo de detección': 'Detection model',
    'Rápido y ligero.': 'Fast and lightweight.',
    'Empieza aquí.': 'Start here.',
    'Especialista': 'Specialist',
    'Una segunda opinión.': 'A second opinion.',
    'Tarda más.': 'Takes longer.',
    'CPU automática': 'Automatic CPU usage',
    'Volver a analizar reinicia las áreas y la copia anterior.': 'Analysing again resets the areas and the previous copy.',
    'Atrás': 'Back',
    'Analizar': 'Analyse',
    'Analizar →': 'Analyse →',
    'Analizando…': 'Analysing…',
    'Analizando': 'Analysing',
    'No se ha podido completar.': 'Could not complete.',
    'Reintentar': 'Try again',
    'Volver a la revisión': 'Return to review',
    'Revisión visual del documento': 'Visual document review',
    'Herramientas de revisión': 'Review tools',
    'Ajustar': 'Adjust',
    'Rodear': 'Draw area',
    'Borrar marca': 'Erase mark',
    'Categoría del área nueva': 'New area category',
    'Páginas': 'Pages',
    'Páginas del documento': 'Document pages',
    'Página anterior': 'Previous page',
    'Página siguiente': 'Next page',
    'Ajustar a la página': 'Fit to page',
    'Vista de documento': 'Document view',
    'Original': 'Original',
    'Cambiar modelo': 'Change model',
    'Cargando…': 'Loading…',
    'Áreas del documento': 'Document areas',
    'Áreas y copia': 'Areas and copy',
    'Áreas': 'Areas',
    'Áreas de esta página': 'Areas on this page',
    'Elige qué cubrir': 'Choose what to cover',
    'Las repeticiones de una etiqueta se seleccionan juntas.': 'Repeated occurrences of a label are selected together.',
    'Se cubrirá': 'Will be covered',
    'Sin áreas.': 'No areas.',
    'Marca seleccionada': 'Selected mark',
    'Etiqueta y ajustes': 'Label and adjustments',
    'Etiqueta / grupo': 'Label / group',
    'Comparte etiqueta con otra aparición de la misma persona, empresa o dato.': 'Share a label with another occurrence of the same person, company or detail.',
    'Arrastra la marca o sus puntos. Supr borra la marca, no el contenido original.': 'Drag the mark or its handles. Delete removes the mark and preserves the original content.',
    'Color de cobertura': 'Cover colour',
    'Cobertura blanca': 'White cover',
    'Cobertura negra': 'Black cover',
    'Páginas revisadas': 'Reviewed pages',
    'Anonimizar': 'Anonymize',
    'Áreas seleccionadas verificadas': 'Selected areas verified',
    'Descargar PDF': 'Download PDF',
    'Otras descargas': 'Other downloads',
    'Texto': 'Text',
    'Un producto de Halconia': 'A product by Halconia',
    '¿Descartar esta revisión?': 'Discard this review?',
    'Cancelar': 'Cancel',
    'Descartar': 'Discard',
    'Cerrar privacidad y ayuda': 'Close privacy and help',
    'Los documentos se procesan localmente. La configuración inicial puede descargar componentes públicos; el documento no se envía a un servicio externo para analizarlo.': 'Documents are processed locally. Initial setup may download public components; the document is never sent to an external service for analysis.',
    'Archivos temporales': 'Temporary files',
    'Durante el trabajo se crean archivos temporales en este equipo. Nuevo archivo, la caducidad del caso y el cierre normal los eliminan. Un cierre forzado puede dejar archivos pendientes de limpieza. Esto no equivale a un borrado seguro.': 'Temporary files are created on this computer during processing. New file, case expiry and normal shutdown remove them. A forced shutdown may leave files awaiting cleanup. This is not secure erasure.',
    'Las descargas permanecen donde las guardes. Las copias de seguridad, la sincronización y el antivirus tienen su propio comportamiento, ajeno a Anonim.': 'Downloads remain where you save them. Backups, synchronisation and antivirus software operate independently of Anonim.',
    'Tu revisión': 'Your review',
    'Los modelos pueden omitir datos, firmas o códigos. Rodear añade una zona para cubrirla. Borrar marca retira una sugerencia incorrecta; no borra contenido del original. Revisa todas las páginas, incluido el texto leído por OCR. Selecciona al menos un área y pulsa Anonimizar para crear y verificar la copia.': 'Models may miss details, signatures or codes. Draw area adds an area to cover. Erase mark removes an incorrect suggestion and preserves the original content. Review every page, including text read by OCR. Select at least one area and press Anonymize to create and verify the copy.',
    'Las repeticiones de una etiqueta se seleccionan juntas. Al volver a analizar o ajustar áreas, tendrás que anonimizar y verificar una nueva copia.': 'Repeated occurrences of a label are selected together. After analysing again or adjusting areas, you must anonymize and verify a new copy.',
    'La copia': 'The copy',
    'Se crea un PDF rasterizado, sin el texto oculto original, búsquedas ni firmas digitales del PDF de origen. La verificación comprueba las áreas seleccionadas; no garantiza una anonimización exhaustiva. Revisa la copia antes de compartirla.': 'A rasterised PDF is created without the source PDF’s hidden text, search functionality or digital signatures. Verification checks the selected areas; it does not guarantee exhaustive anonymization. Review the copy before sharing it.',
    'Entendido': 'Got it',
    'Ajustes': 'Settings',
    'Idioma': 'Language',
    'Deshacer · Ctrl/⌘ Z': 'Undo · Ctrl/⌘ Z',
    'Términos del documento': 'Document terms',
    'Restaurar un Word': 'Restore a Word document',
    'Cerrar términos': 'Close terms',
    'Nombre o texto exacto': 'Name or exact text',
    'Acción': 'Action',
    'Cubrir': 'Cover',
    'Conservar': 'Keep',
    'Tipo': 'Type',
    'Se buscan palabras completas, también con diferencias de mayúsculas o tildes. La ñ se distingue de la n. «Conservar» solo retira sugerencias automáticas completas; las marcas manuales se mantienen.': 'Matches whole words, allowing differences in case or accents. The letters ñ and n remain distinct. “Keep” only removes complete automatic suggestions; manual marks remain.',
    'Aplicar': 'Apply',
    'Términos aplicados': 'Applied terms',
    'Deshacer revierte el último cambio, incluidos los términos.': 'Undo reverses the last change, including terms.',
    'Todavía no hay términos.': 'No terms yet.',
    'Guardar equivalencias': 'Save mappings',
    'Cerrar equivalencias': 'Close mappings',
    'Comprueba el dato que debe volver a cada etiqueta. Si hay varias lecturas, elige o corrige el valor mirando el documento original. Las imágenes, firmas y códigos gráficos no se restituyen en Word.': 'Check the value to restore for each label. If there are several readings, choose or correct the value using the original document. Images, signatures and graphical codes are not restored in Word.',
    'He comprobado todas las equivalencias con el original.': 'I have checked every mapping against the original.',
    'Contraseña · mínimo 12 caracteres': 'Password · at least 12 characters',
    'Repite la contraseña': 'Repeat password',
    'El archivo .anonim se guarda cifrado. Conserva la contraseña: no podemos recuperarla. No compartas este archivo con la IA.': 'The .anonim file is saved encrypted. Keep the password: we cannot recover it. Do not share this file with AI.',
    'Proteger equivalencias': 'Protect mappings',
    'Cerrar restauración': 'Close restoration',
    'Usa el Word de la IA, el archivo .anonim y su contraseña. El Word debe conservar la marca de caso del «Texto para IA» y las etiquetas entre corchetes. Todo se procesa en este equipo.': 'Use the AI Word document, the .anonim file and its password. The Word document must preserve the case marker from “Text for AI” and the labels in square brackets. Everything is processed on this computer.',
    'Equivalencias protegidas': 'Protected mappings',
    'Borrador Word': 'Word draft',
    'Contraseña': 'Password',
    'Hasta 10 MiB. Se guarda una copia nueva. No se modifican el borrador ni el original.': 'Up to 10 MiB. A new copy is saved. The draft and original remain unchanged.',
    'Ver cambios': 'Preview changes',
    'Comprueba que corresponde al caso correcto. La marca evita mezclar archivos por error; no acredita el contenido de un borrador que alguien haya alterado.': 'Check that this is the correct case. The marker prevents accidentally mixing files; it does not authenticate the content of a draft that someone has altered.',
    'He revisado los cambios y corresponden a este caso.': 'I have reviewed the changes and they belong to this case.',
    'Confirmar cambios': 'Confirm changes',
    'Guardar Word': 'Save Word document',
    'Esta vista previa caduca a los cinco minutos. Al cerrar se descarta.': 'This preview expires after five minutes. Closing discards it.',
    'Equivalencias (.anonim)': 'Mappings (.anonim)',
    'Texto para IA': 'Text for AI',
    'Persona': 'Person',
    'Empresa': 'Company',
    'DNI / NIF': 'DNI / NIF',
    'Dirección': 'Address',
    'Seguridad Social': 'Social Security',
    'Cuenta bancaria': 'Bank account',
    'Referencia': 'Reference',
    'Código': 'Code',
    'Correo': 'Email',
    'Correo electrónico': 'Email',
    'Teléfono': 'Phone',
    'Otro dato': 'Other detail',
    'Otra área': 'Other area',
    'Elige una lectura o escribe el dato correcto': 'Choose a reading or enter the correct value',
    'No hay etiquetas de texto para guardar. Las áreas gráficas no tienen una equivalencia de Word.': 'There are no text labels to save. Graphical areas have no Word mapping.',
    'La vista previa ha caducado. Vuelve a cargar los archivos.': 'The preview has expired. Upload the files again.',
    'Las contraseñas no coinciden.': 'The passwords do not match.',
    'Equivalencias protegidas. Descarga el archivo .anonim y el «Texto para IA» desde la flecha de descargas.': 'Mappings protected. Download the .anonim file and “Text for AI” using the download arrow.',
    'No se guardaron las equivalencias. Comprueba los datos y vuelve a introducir la contraseña.': 'The mappings were not saved. Check the values and enter the password again.',
    'Sin documento': 'No document',
    'En revisión': 'Under review',
    'Verificando copia': 'Verifying copy',
    'Copia verificada': 'Verified copy',
    'Proceso detenido': 'Process stopped',
    'Cancelado': 'Cancelled',
    'No se pudo conectar con el proceso local. Comprueba que Anonim sigue abierto.': 'Could not connect to the local process. Check that Anonim is still open.',
    'El proceso local devolvió una respuesta no válida. Vuelve a intentarlo.': 'The local process returned an invalid response. Try again.',
    'No se pudo completar la operación.': 'Could not complete the operation.',
    'El estado recibido no es válido. Recarga la página para recuperar el caso.': 'The received status is invalid. Reload the page to recover the case.',
    '04 — PREPARANDO TU COPIA': '04 — PREPARING YOUR COPY',
    'MODELO CONFIRMADO': 'MODEL CONFIRMED',
    'Preparando copia…': 'Preparing copy…',
    'Creando una copia y comprobando las áreas seleccionadas. La descarga aparecerá cuando termine la verificación.': 'Creating a copy and checking the selected areas. The download will appear once verification is complete.',
    'El documento se está leyendo en tu equipo. Enseguida podrás revisar cada sugerencia.': 'The document is being read on your computer. You will soon be able to review each suggestion.',
    'No se ha podido completar el proceso. Puedes volver a intentarlo o empezar con otro archivo.': 'Could not complete the process. You can try again or start with another file.',
    'Elige un PDF para empezar': 'Choose a PDF to start',
    'Especialista · más recursos': 'Specialist · more resources',
    'Lite · menor consumo': 'Lite · fewer resources',
    'A tu ritmo, en tu equipo': 'At your pace, on your computer',
    'Tú tienes la última palabra': 'You have the final say',
    'Verificando áreas seleccionadas': 'Verifying selected areas',
    'Verifica y descarga': 'Verify and download',
    'Preparando nuevo archivo': 'Preparing new file',
    'Reintentar nuevo archivo': 'Retry new file',
    'Preparando…': 'Preparing…',
    'Elegir otro archivo': 'Choose another file',
    'Listo ✓': 'Ready ✓',
    'Documento PDF': 'PDF document',
    'Tu documento, bajo revisión': 'Your document, under review',
    'Ligero (Lite)': 'Lightweight (Lite)',
    'Ligero': 'Lightweight',
    'Comprueba las sugerencias y añade las áreas que falten.': 'Check the suggestions and add any missing areas.',
    'Comprobando la copia': 'Checking the copy',
    'Leyendo páginas con OCR': 'Reading pages with OCR',
    'Detectando posibles datos': 'Detecting possible details',
    'Nuevo archivo cancela el proceso y elimina el caso local.': 'New file cancels processing and removes the local case.',
    'Copia verificada. Vuelve a Original para ajustar marcas y verificar una nueva copia.': 'Verified copy. Return to Original to adjust marks and verify a new copy.',
    'Rodear: arrastra un rectángulo que incluya el dato, la firma o el código completo. Esta zona se cubrirá en la copia.': 'Draw area: drag a rectangle around the entire detail, signature or code. This area will be covered in the copy.',
    'Borrar marca: pulsa una sugerencia incorrecta para retirarla. Su contenido quedará visible en la copia; el original se conserva.': 'Erase mark: click an incorrect suggestion to remove it. Its content will remain visible in the copy; the original is preserved.',
    'Ajustar: selecciona una marca y arrastra sus bordes. Comprueba también los datos sin marcar.': 'Adjust: select a mark and drag its edges. Also check unmarked details.',
    'No se ha podido cargar la página.': 'Could not load the page.',
    'No se ha podido mostrar esta página. Vuelve a seleccionarla o recarga el caso antes de anonimizar.': 'Could not display this page. Select it again or reload the case before anonymizing.',
    'Cargando página…': 'Loading page…',
    'No hay áreas en esta página. Revisa el contenido y dibuja las que sean necesarias.': 'There are no areas on this page. Review the content and draw any areas needed.',
    'Las sugerencias aparecerán aquí. También puedes dibujar un área manual.': 'Suggestions will appear here. You can also draw an area manually.',
    'Revisar': 'Review',
    'Área sin etiqueta': 'Unlabelled area',
    'Área dibujada manualmente': 'Manually drawn area',
    'Lectura OCR': 'OCR reading',
    'Añadida manualmente': 'Added manually',
    'Sugerencia del detector': 'Detector suggestion',
    'Ajusta el área para incluir el dato completo sin cubrir el contenido que quieras conservar.': 'Adjust the area to include the complete detail without covering content you want to keep.',
    'seleccionada para cubrir': 'selected for covering',
    'sin cubrir': 'uncovered',
    'La copia está lista. Compruébala antes de compartirla.': 'The copy is ready. Check it before sharing.',
    'Comprueba las áreas seleccionadas y anonimiza la copia.': 'Check the selected areas and anonymize the copy.',
    'Selecciona al menos un área para anonimizar.': 'Select at least one area to anonymize.',
    'Elige un archivo PDF.': 'Choose a PDF file.',
    'El PDF está vacío. Elige otro archivo.': 'The PDF is empty. Choose another file.',
    'El archivo no contiene una cabecera PDF válida. Elige otro PDF.': 'The file has no valid PDF header. Choose another PDF.',
    'No se ha podido leer el archivo. Vuelve a elegirlo.': 'The file could not be read. Choose it again.',
    'No se ha recibido el identificador del documento.': 'No document identifier was received.',
    'La revisión ha cambiado. No se ha descartado el nuevo documento. Vuelve a abrir Nuevo archivo.': 'The review has changed. The new document was not discarded. Open New file again.',
    'Elige un solo PDF cada vez.': 'Choose one PDF at a time.',
    'No se ha podido cargar la configuración local.': 'Could not load the local configuration.',
    'No disponible en este equipo': 'Unavailable on this computer',
    'OCR no disponible. Falta un recurso local; el proceso no puede completar la verificación.': 'OCR is unavailable. A local resource is missing; the process cannot complete verification.',
    'El documento ha cambiado. No se ha eliminado el nuevo caso. Compruébalo antes de usar Nuevo archivo otra vez.': 'The document has changed. The new case was not removed. Check it before using New file again.',
    'No se ha recibido una revisión válida para eliminar el caso.': 'No valid revision was received for removing the case.',
    'No se ha podido eliminar el caso: el conflicto no corresponde a una revisión más reciente. Vuelve a intentarlo.': 'Could not remove the case: the conflict does not correspond to a newer revision. Try again.',
    'El documento sigue cambiando. No se ha eliminado el caso. Vuelve a usar Nuevo archivo cuando termine el cambio.': 'The document is still changing. The case was not removed. Use New file again once the change is complete.',
    'El documento ha cambiado durante la limpieza. No se ha eliminado el nuevo caso.': 'The document changed during cleanup. The new case was not removed.',
    'No se ha recibido un estado válido de limpieza del caso.': 'No valid case cleanup status was received.',
    'La limpieza del proceso anterior está tardando más de lo previsto. Espera a que termine antes de cargar otro archivo.': 'Cleanup of the previous process is taking longer than expected. Wait for it to finish before uploading another file.',
    'El piloto solo admite acceso local.': 'The pilot only allows local access.',
    'Origen de solicitud no permitido.': 'Request origin not allowed.',
    'Abra el piloto para iniciar una sesión local.': 'Open the pilot to start a local session.',
    'Solicitud de revisión no autorizada.': 'Unauthorised review request.',
    'La solicitud supera el tamaño permitido (PDF hasta 15 MiB; Word hasta 10 MiB).': 'The request exceeds the size limit (PDF up to 15 MiB; Word up to 10 MiB).',
    'Datos de revisión inválidos.': 'Invalid review data.',
    'Seleccione un PDF.': 'Select a PDF.',
    'Seleccione un PDF de hasta 15 MiB.': 'Select a PDF up to 15 MiB.',
    'Uso de CPU o revisión inválidos.': 'Invalid CPU usage or revision.',
    'La página ya no está disponible.': 'The page is no longer available.',
    'Copia no vigente.': 'The copy is no longer current.',
    'La imagen ya no está disponible.': 'The image is no longer available.',
    'Revise y confirme los cambios antes de descargar.': 'Review and confirm the changes before downloading.',
    'El PDF no se puede abrir o necesita contraseña.': 'The PDF cannot be opened or requires a password.',
    'El documento supera el espacio temporal del piloto.': 'The document exceeds the pilot’s temporary storage limit.',
    'La página contiene demasiado texto para este piloto.': 'The page contains too much text for this pilot.',
    'Falta el detector local de códigos. Ejecute PREPARAR o reinstale la aplicación.': 'The local code detector is missing. Run PREPARAR or reinstall the application.',
    'Hay otro proceso local en curso.': 'Another local process is running.',
    'La vista previa ya no está vigente.': 'The preview is no longer current.',
    'La vista previa ha cambiado. Vuelva a prepararla.': 'The preview has changed. Prepare it again.',
    'Límite de historial inválido.': 'Invalid history limit.',
    'Entrada de historial inválida.': 'Invalid history entry.',
    'El cambio supera el límite del historial; no se ha aplicado.': 'The change exceeds the history limit and was not applied.',
    'Hay demasiadas sesiones locales abiertas. Vacíe una para continuar.': 'Too many local sessions are open. Clear one to continue.',
    'La sesión ha caducado. Vuelva a abrir el piloto.': 'The session has expired. Open the pilot again.',
    'La sesión ha caducado.': 'The session has expired.',
    'Iniciar nueva sesión': 'Start a new session',
    'El documento ha cambiado. Actualice la revisión.': 'The document has changed. Refresh the review.',
    'Espere a que termine el proceso local.': 'Wait for the local process to finish.',
    'Motor o uso de CPU inválido.': 'Invalid engine or CPU usage.',
    'Faltan recursos locales del motor elegido o del OCR.': 'Local resources for the selected engine or OCR are missing.',
    'El caso anterior ya no está disponible.': 'The previous case is no longer available.',
    'Hay otro proceso local en curso. Espere o cancélelo.': 'Another local process is running. Wait or cancel it.',
    'Abra la página y confirme la comprobación visual del OCR.': 'Open the page and confirm the visual OCR check.',
    'Elija una cobertura negra o blanca.': 'Choose a black or white cover.',
    'Seleccione al menos un área para anonimizar.': 'Select at least one area to anonymize.',
    'No hay cambios para deshacer.': 'There are no changes to undo.',
    'La copia verificada ya no está vigente.': 'The verified copy is no longer current.',
    'No se ha reconocido texto para descargar.': 'No text was recognised for download.',
    'Prepare primero el mapa protegido y las instrucciones.': 'Prepare the protected mapping and instructions first.',
    'La copia ha cambiado; vuelva a verificarla.': 'The copy has changed; verify it again.',
    'Falta el reconocimiento local de texto en español.': 'Local Spanish text recognition is missing.',
    'Hay demasiadas sugerencias. Divida el documento para revisarlo.': 'There are too many suggestions. Split the document for review.',
    'La zona debe tener cuatro coordenadas válidas.': 'The area must have four valid coordinates.',
    'La zona debe quedar dentro de la página.': 'The area must remain within the page.',
    'Página inválida.': 'Invalid page.',
    'Categoría inválida.': 'Invalid category.',
    'La página tiene demasiadas zonas.': 'The page has too many areas.',
    'Seleccione las marcas que desea borrar.': 'Select the marks to erase.',
    'Alguna marca ya no está disponible en esta página.': 'A mark is no longer available on this page.',
    'La zona ya no está disponible.': 'The area is no longer available.',
    'No se ha indicado ningún cambio.': 'No change was specified.',
    'Selección inválida.': 'Invalid selection.',
    'Elija una etiqueta existente de la misma categoría.': 'Choose an existing label in the same category.',
    'Operación de revisión inválida.': 'Invalid review operation.',
    'Faltan los reconocedores locales de Presidio. Ejecute la preparación del piloto.': 'Local Presidio recognisers are missing. Run the pilot setup.',
    'No se ha podido verificar la exportación. Revise las regiones seleccionadas.': 'The export could not be verified. Review the selected areas.',
    'Confirme la revisión de todos los valores del mapa.': 'Confirm that you reviewed all mapping values.',
    'No se pudo preparar el mapa. Revise los valores y use una contraseña de 12 a 1024 caracteres.': 'Could not prepare the mapping. Check the values and use a password of 12 to 1024 characters.',
    'El documento ha cambiado. Vuelva a preparar el mapa.': 'The document has changed. Prepare the mapping again.',
    'La copia verificada ha cambiado.': 'The verified copy has changed.',
    'Motor o número de hilos inválido.': 'Invalid engine or thread count.',
    'El detector no ha cargado los reconocedores locales de Presidio.': 'The detector has not loaded local Presidio recognisers.',
    'La instalación Ligero está cargando recursos de Especialista.': 'The Lightweight installation is loading Specialist resources.',
    'Escriba un término literal de hasta 200 caracteres.': 'Enter an exact term of up to 200 characters.',
    'Operación de término inválida.': 'Invalid term operation.',
    'Una exclusión no necesita categoría.': 'An exclusion does not need a category.',
    'No se puede ajustar el término a palabras completas.': 'The term cannot be aligned to whole words.',
    'Se admiten como máximo 50 términos.': 'A maximum of 50 terms is allowed.',
    'Lista de términos inválida.': 'Invalid term list.',
    'El término aparece demasiadas veces; use uno más específico.': 'The term occurs too often; use a more specific one.',
    'El término crearía demasiadas zonas; use uno más específico.': 'The term would create too many areas; use a more specific one.',
    'El mapa protegido no es válido o la contraseña no coincide.': 'The protected mapping is invalid or the password does not match.',
    'El Word no es compatible o no corresponde a este mapa protegido.': 'The Word document is incompatible or does not belong to this protected mapping.',
    'No se pudo restaurar el Word. Compruebe el mapa, la contraseña y el documento (.docx hasta 10 MiB).': 'Could not restore the Word document. Check the mapping, password and document (.docx up to 10 MiB).',
    'El proceso local ha superado el tiempo permitido.': 'The local process exceeded the time limit.',
    'El proceso ha superado el límite de memoria. Pruebe Ligero o menos páginas.': 'The process exceeded the memory limit. Try Lightweight or fewer pages.',
    'Proceso cancelado.': 'Process cancelled.',
    'El proceso local devolvió una respuesta incompleta.': 'The local process returned an incomplete response.',
    'El proceso local no pudo completar el documento.': 'The local process could not complete the document.',
    'Faltan recursos del motor elegido. Seleccione un motor instalado.': 'Resources for the selected engine are missing. Select an installed engine.',
    'No se pudo completar la operación local.': 'Could not complete the local operation.',
    'Requiere una instalación adicional.': 'Requires an additional installation.',
    'Especialista necesita una instalación local adicional. Configura su perfil y vuelve a abrir Anonim.': 'Specialist needs an additional local installation. Configure its profile and reopen Anonim.',
    'El perfil local de Especialista está incompleto. Vuelve a configurarlo y abre Anonim de nuevo.': 'The local Specialist profile is incomplete. Configure it again and reopen Anonim.',
    'Falló el proceso local.': 'The local process failed.',
    'Zona añadida y ajustada a palabras completas': 'Area added and aligned to whole words',
    'Zona ajustada manualmente; valor candidato del texto nativo/OCR: compruebe el dato y los límites con la imagen.': 'Manually adjusted area; candidate value from native/OCR text: check the detail and boundaries against the image.',
    'Término incluido; valor candidato: revise texto e imagen.': 'Included term; candidate value: review the text and image.',
    'Campo etiquetado completo; revisar limites': 'Complete labelled field; review boundaries',
    'Sugerencia del modelo ampliada al campo plausible': 'Model suggestion expanded to the plausible field',
    'Via y continuaciones de domicilio': 'Street and address continuations',
    'Patron de identificador': 'Identifier pattern',
    'Formato administrativo con contexto; comprobar OCR': 'Administrative format with context; check OCR',
    'Valor bajo cabecera de columna; revisar limites': 'Value below a column heading; review boundaries',
    'Denominación con forma societaria; revisar': 'Name with a legal company form; review',
    'Código postal y localidad; revisar domicilio': 'Postcode and town; review address',
    'Localización catastral con número y localidad; revisar': 'Cadastral location with number and town; review',
    'Nombre en bloque de destinatario o firma; revisar': 'Name in a recipient or signature block; review',
    'Destinatario de notificación; revisar': 'Notification recipient; review',
    'Código de barras o QR localizado en la imagen; revise el símbolo completo y ajuste o elimine la zona. Puede haber códigos dañados o no detectados.': 'Barcode or QR code found in the image; review the full symbol and adjust or remove the area. Damaged or undetected codes may remain.',
    'Presidio: el control no coincide; revise el OCR y el original.': 'Presidio: the check does not match; review the OCR and original.',
    'Presidio: control no verificable; comprobación visual obligatoria.': 'Presidio: the check cannot be verified; visual review is required.',
    'Presidio: el control formal coincide; confirme el dato con la imagen.': 'Presidio: the format check matches; confirm the detail against the image.',
    'Repetición exacta; revisar el contexto. ': 'Exact repetition; review the context. '
  };

  const templates = [
    [/^(\d+) de (\d+) páginas revisadas$/, '$1 of $2 pages reviewed'],
    [/^PDF · hasta (\d+) MiB y (\d+) páginas$/, 'PDF · up to $1 MiB and $2 pages'],
    [/^El PDF supera el límite de (\d+) MiB\.$/, 'The PDF exceeds the $1 MiB limit.'],
    [/^Página (\d+) de (\d+)$/, 'Page $1 of $2'],
    [/^Página (\d+), revisada$/, 'Page $1, reviewed'],
    [/^Página (\d+), pendiente de revisión$/, 'Page $1, awaiting review'],
    [/^Página (\d+)$/, 'Page $1'],
    [/^(\d+) áreas seleccionadas$/, '$1 selected areas'],
    [/^(\d+) seleccionadas$/, '$1 selected'],
    [/^(\d+) avisos? de lectura OCR\. Comprueba el texto y los límites de las áreas con especial atención\.$/, (_, count) => `${count} OCR reading warning${count === '1' ? '' : 's'}. Check the text and area boundaries especially carefully.`],
    [/^(Copia verificada|Documento original), página (\d+)$/, (_, kind, count) => `${kind === 'Copia verificada' ? 'Verified copy' : 'Original document'}, page ${count}`],
    [/^(Especialista|Ligero \(Lite\)|Lite) · (\d+) páginas? · Revisa también lo que no está marcado\.$/, (_, model, count) => `${english[model] || model} · ${count} page${count === '1' ? '' : 's'} · Also review unmarked content.`],
    [/^(\d+) páginas · (\d+) áreas cubiertas\.(?: (\d+) etiquetas no caben completas; revisa la copia\.)?$/, (_, pages, areas, labels) => `${pages} pages · ${areas} areas covered.${labels ? ` ${labels} labels do not fit in full; review the copy.` : ''}`],
    [/^(\d+) sustituciones para revisar$/, '$1 replacements to review'],
    [/^(\d+) marcas dentro del área\. Suelta para borrarlas\.$/, '$1 marks inside the area. Release to erase them.'],
    [/^(\d+) etiquetas del mapa no aparecen en este borrador\.$/, '$1 mapping labels do not appear in this draft.']
  ];
  let locale = 'es';
  try { const saved = localStorage.getItem('anonim.locale'); if (saved === 'es' || saved === 'en') locale = saved; } catch { /* Locale remains usable without storage. */ }
  const sources = new WeakMap();
  const bindings = new Set();
  const collectedBindings = new FinalizationRegistry(ref => bindings.delete(ref));
  const listeners = new Set();

  function t(value, params) {
    const source = String(value ?? '');
    let result = source;
    if (locale === 'en') {
      if (Object.hasOwn(english, source)) result = english[source];
      else for (const [pattern, replacement] of templates) {
        if (pattern.test(source)) { result = source.replace(pattern, replacement); break; }
      }
      // Detector explanations contain only these known UI fragments. Do not
      // replace fragments inside arbitrary strings such as case values.
      if (result === source) {
        const separator = '. Presidio: ';
        const index = source.indexOf(separator);
        if (index !== -1) {
          const reason = source.slice(0, index);
          const check = source.slice(index + 2);
          if (Object.hasOwn(english, reason) && Object.hasOwn(english, check)) result = `${english[reason]}. ${english[check]}`;
        } else if (source.startsWith('Repetición exacta; revisar el contexto. ')) {
          const check = source.slice('Repetición exacta; revisar el contexto. '.length);
          if (!check || Object.hasOwn(english, check)) result = english['Repetición exacta; revisar el contexto. '] + (english[check] || '');
        }
      }
    }
    if (params) result = result.replace(/\{([a-zA-Z0-9_]+)\}/g, (match, key) => Object.hasOwn(params, key) ? String(params[key]) : match);
    return result;
  }

  function sourceFor(node) {
    let binding = sources.get(node);
    if (!binding) {
      binding = {attributes: new Map()};
      sources.set(node, binding);
      const ref = new WeakRef(node);
      bindings.add(ref);
      collectedBindings.register(node, ref);
    }
    return binding;
  }

  function bindText(node, source) {
    if (!node) return;
    sourceFor(node).text = String(source ?? '');
    node.textContent = t(source);
  }

  function unbindText(node) {
    const binding = sources.get(node);
    if (binding) delete binding.text;
  }

  function bindAttribute(node, attribute, source) {
    if (!node) return;
    sourceFor(node).attributes.set(attribute, String(source ?? ''));
    node.setAttribute(attribute, t(source));
  }

  function translateStatic(root = document) {
    const selector = '[data-i18n], [data-i18n-title], [data-i18n-aria-label], [data-i18n-placeholder]';
    const nodes = [...root.querySelectorAll(selector)];
    if (root.matches?.(selector)) nodes.unshift(root);
    for (const node of nodes) {
      if (node.hasAttribute('data-i18n') && sources.get(node)?.text === undefined) bindText(node, node.getAttribute('data-i18n') || node.textContent);
      for (const attribute of ['title', 'aria-label', 'placeholder']) {
        const source = node.getAttribute(`data-i18n-${attribute}`);
        if (source !== null && !sources.get(node)?.attributes.has(attribute)) bindAttribute(node, attribute, source);
      }
    }
  }

  function setLocale(next) {
    if (next !== 'es' && next !== 'en') return false;
    locale = next;
    document.documentElement.lang = locale;
    try { localStorage.setItem('anonim.locale', locale); } catch { /* Do not block the UI on storage failure. */ }
    translateStatic();
    for (const ref of bindings) {
      const node = ref.deref();
      if (!node) { bindings.delete(ref); continue; }
      if (!node.isConnected) continue;
      const binding = sources.get(node);
      if (binding.text !== undefined) node.textContent = t(binding.text);
      for (const [attribute, source] of binding.attributes) node.setAttribute(attribute, t(source));
    }
    for (const listener of listeners) listener(locale);
    return true;
  }

  window.AnonimI18n = {t, bindText, unbindText, bindAttribute, translateStatic, setLocale,
    get locale() { return locale; },
    onChange(listener) { listeners.add(listener); return () => listeners.delete(listener); }
  };
  document.documentElement.lang = locale;
  translateStatic();
})();
