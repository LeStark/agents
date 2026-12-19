---
name: lestark-scientific-storytelling
description: Transforma una matriz revision.json en un mapa de evidencia por pregunta, desenlace y estudio. Construye y somete a objeciones la tesis de un artículo antes de redactarlo.
---

# Construir el argumento

Usa esta etapa antes de redactar una revisión o de cambiar el enfoque de un manuscrito. Conserva los materiales en el equipo. Revisa la guía de la revista y el tipo de artículo. Trabaja con la misma matriz congelada que alimenta el informe.

## Preparar el mapa

Desde esta carpeta ejecuta `python scripts/mapa.py revision.json mapa.json`. Usa una ruta de salida nueva. El formato de entrada es el de lestark-scientific-report. Acepta además estos campos opcionales.

- `pendientes` indica el total de registros sin decisión, como entero. Solo declarar 0 si el cierre se verificó. Sin dato, la cobertura permanece desconocida. El script detecta decisiones pendientes en `cribado[].estado`, no reconstruye un flujo de selección.
- `tesis` expresa un resultado y sus límites. Cada sección puede indicar `comparador` y `objecion`. Cada resultado puede añadir `unidad` y cada publicación su `cita` en formato autor y año sin paréntesis.
- Distingue la unidad experimental de los tratamientos y de las publicaciones. Antes de agregar, verifica las relaciones declaradas, los identificadores de estudios compartidos, DOI repetidos y las coincidencias de muestras. Un control publicado dos veces no añade una réplica. El agrupamiento temático no demuestra comparabilidad.

## Decidir qué sostiene la evidencia

1. Describe en una frase la decisión que interesa al lector. Identifica el comparador que la resuelve y el supuesto que podría invalidarla.
2. Examina cada grupo de `temas`. Contrasta diseño, tiempo de lectura, unidades, denominadores, calibración, controles y variabilidad. Separa resultados observados, estimaciones de modelos y cálculos derivados. No atribuyas los últimos al artículo fuente.
3. Traza la secuencia problema, explicación existente, incertidumbre, nuevo contraste y contribución. Formula una pregunta distinta por apartado. Abre cada párrafo de síntesis con la respuesta, susténtala con resultados identificables y cierra explicando su implicación.
4. Busca un hallazgo discordante y una explicación alternativa. Vincula cada afirmación a IDs de resultado con ubicación en el original. Si no existe contraste directo, reduce la fuerza de la afirmación. Describe vacíos relativos al conjunto examinado.
5. Entrega al redactor una tesis con límite, el mapa sin alterar y los argumentos con comparadores, objeciones y límites. Si la fuente cambia, vuelve a generar el mapa y los controles posteriores. No conviertas una búsqueda incompleta en una revisión exhaustiva.
