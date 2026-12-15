---
name: lestark-research-dashboard
description: Crea exploradores HTML locales con filtros, fichas, fuentes y cobertura de literatura.
---

# Lestark Research Dashboard

Generar explorador.html autónomo con filtros de tema, contexto, desenlace, calidad, año y búsqueda libre por autor, estudio, resultado o limitación. Comprobar un filtro combinado, un resultado vacío, el restablecimiento de filtros y la navegación a fuentes. Verificar los recuentos contra la matriz y la versión de escritorio y móvil. El HTML incrusta los datos completos. Excluir material restringido y cualquier dato personal innecesario. No alojar ni publicar por defecto.

## Contrato y ejecución
Preparar un archivo revision.json UTF-8 a partir de fuentes verificadas. Consultar assets/ejemplo.json solo para estructura, jamás para completar evidencia real. Para trabajo real quitar el ejemplo y fijar simulado a false. Registrar lo no informado como NR y la falta de acceso como no verificable. Conservar originales y decisiones de inclusión por separado.
- titulo, pregunta y alcance son textos. fuentes es un objeto por ID de publicación con autores en sintaxis BibTeX, anio de cuatro dígitos o s. f., titulo, fuente, referencia formateada y url HTTP(S) o NR. DOI opcional en doi.
- resultados es una lista de objetos con id único por resultado, estudio estable, publicacion enlazada, tema, desenlace, contexto, resultado con unidades y denominadores si existen, limitacion, calidad justificada y localizador. Usar identificadores alfanuméricos breves. Una publicación puede aportar varios resultados. Mantener el ID de estudio entre publicaciones del mismo ensayo. Nunca inferir equivalencia solo por el título.
- secciones contiene objetos con titulo, texto y lista ids de resultados citados. Para los apartados metodológicos se admite una lista vacía. Adjuntar busqueda, cribado y relaciones como listas de filas de texto cuando proceda. Conservar fecha, cadena exacta, filtros, motivo y universo. El script no confirma la veracidad de las fuentes. Si no hay resultados elegibles redactar el resultado vacío y sus límites sin generar una matriz ficticia.
- Usar el Python del entorno de Einstein y ejecutar desde esta carpeta el comando python scripts/crear.py RUTA_REVISION_JSON CARPETA_NUEVA. Para el paquete completo usar el modo de informe una sola vez. No ejecutar una copia encima de otra. Corregir cualquier error de IDs en los datos de origen. Si falta una dependencia, informar qué salida falta.
