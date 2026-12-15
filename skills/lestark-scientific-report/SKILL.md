---
name: lestark-scientific-report
description: Redacta y exporta revisiones, artículos científicos e informes con anexos reproducibles.
---

# Lestark Scientific Report

Redactar primero con scientific-writing. Para una revisión completa incluir síntesis ejecutiva, pregunta, método y límites de búsqueda, caracterización, estado del arte, comparaciones, calidad, discrepancias, brechas, hipótesis y recomendaciones. Para artículos seguir el diseño del estudio y las normas de la revista con venue-templates. Distinguir cifras observadas de cálculos e inferencias y referenciar cada afirmación en el texto. Completar referencia en APA 7 o formato pedido. No presentar una revisión exploratoria como sistemática.
Generar Word, PDF, Excel, BibTeX, SVG, PNG, HTML y ZIP desde la misma versión. Añadir --pptx solo si se solicita y adaptar con scientific-slides. Usar una carpeta de salida limpia. Si se solicita un diseño de marca, adaptar el código local antes de regenerar. Revisar visualmente páginas, figuras y hojas. Comprobar citas en ambos sentidos, abrir el ZIP y comprobar hashes. No confundir las pruebas de formato con validación del contenido. El ZIP incluye la matriz y el código de reproducción. No incluir claves ni material que no deba compartirse.

## Contrato y ejecución
Preparar un archivo revision.json UTF-8 a partir de fuentes verificadas. Consultar assets/ejemplo.json solo para estructura, jamás para completar evidencia real. Para trabajo real quitar el ejemplo y fijar simulado a false. Registrar lo no informado como NR y la falta de acceso como no verificable. Conservar originales y decisiones de inclusión por separado.
- titulo, pregunta y alcance son textos. fuentes es un objeto por ID de publicación con autores en sintaxis BibTeX, anio de cuatro dígitos o s. f., titulo, fuente, referencia formateada y url HTTP(S) o NR. DOI opcional en doi.
- resultados es una lista de objetos con id único por resultado, estudio estable, publicacion enlazada, tema, desenlace, contexto, resultado con unidades y denominadores si existen, limitacion, calidad justificada y localizador. Usar identificadores alfanuméricos breves. Una publicación puede aportar varios resultados. Mantener el ID de estudio entre publicaciones del mismo ensayo. Nunca inferir equivalencia solo por el título.
- secciones contiene objetos con titulo, texto y lista ids de resultados citados. Para los apartados metodológicos se admite una lista vacía. Adjuntar busqueda, cribado y relaciones como listas de filas de texto cuando proceda. Conservar fecha, cadena exacta, filtros, motivo y universo. El script no confirma la veracidad de las fuentes. Si no hay resultados elegibles redactar el resultado vacío y sus límites sin generar una matriz ficticia.
- Usar el Python del entorno de Einstein y ejecutar desde esta carpeta el comando python scripts/crear.py RUTA_REVISION_JSON CARPETA_NUEVA. Para el paquete completo usar el modo de informe una sola vez. No ejecutar una copia encima de otra. Corregir cualquier error de IDs en los datos de origen. Si falta una dependencia, informar qué salida falta.
