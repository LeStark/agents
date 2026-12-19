---
name: lestark-review-article
description: Redacta revisiones críticas a partir de un mapa de evidencia, ensambla citas trazables y genera el JSON de entrada para el maquetador de artículos.
---

# Revisión crítica de literatura

Selecciona esta ruta para un manuscrito de revisión. Antes de redactar confirma con venue-templates la revista, el tipo de revisión y las instrucciones vigentes. Si todavía no hay destino, conserva el formato que el autor haya indicado o el perfil predeterminado. Usa scientific-writing con el mapa de lestark-scientific-storytelling.

## Redactar

- Distingue en la introducción la motivación, lo establecido, el problema metodológico y la contribución. En métodos documenta fuentes, consultas, periodo, criterios, sesgos, grado de acceso, exclusiones y decisiones pendientes. Aplica al tipo de revisión la guía que corresponda. Para revisiones narrativas, considera las dimensiones de [SANRA](https://doi.org/10.1186/s41073-019-0064-8) sin convertirlas en una certificación.
- Organiza los resultados por pregunta y diseño. Explica qué cambia al elegir otro comparador y qué mecanismo, sesgo o confusión podría reconciliar hallazgos opuestos. Identifica qué queda sin medir. No atribuyas certeza estadística a diferencias descriptivas. Conserva la heterogeneidad cuando la combinación cuantitativa sea injustificada.
- Cierra la discusión con una consecuencia verificable y una hipótesis falsable. Evita listas de autores, recuentos repetidos y declaraciones universales. Distingue las limitaciones de los estudios de las de la propia revisión.
- Redacta al final el resumen y el abstract. Abre con el problema y el aporte. Formula el alcance y el método en pocas palabras. Prioriza una magnitud con su comparador, su incertidumbre y el límite que cambia la interpretación. Mantén los recuentos imprescindibles y los exigidos por la revista. Compara ambos idiomas frase por frase, incluyendo signos, bases y grado de certeza.

## Compilar

Desde esta carpeta usa `python scripts/manuscrito.py mapa.json manuscrito.json --redaccion redaccion.json`. El compilador aplica citas, no genera hallazgos. Solo admite omitir la redacción para el ejemplo simulado. No reutilices ejemplos en artículos reales.

Ejemplo ficticio mínimo para la matriz de demostración.

```json
{
  "titulo": "Qué permite inferir la medición del tiempo de lectura",
  "tesis": "La comparación directa requiere una medida de tiempo en ambos formatos.",
  "tipo_revision": "crítica",
  "resumen": "El ejemplo simulado compara la cobertura de dos diseños. La ausencia de tiempo en el grupo de papel impide atribuir una ventaja de velocidad a la pantalla.",
  "abstract": "The simulated example compares the coverage of two designs. Missing timing data for paper prevent attributing a speed advantage to screen reading.",
  "claves": ["lectura", "diseño"],
  "keywords": ["reading", "design"],
  "apartados": [
    {"titulo":"Alcance", "texto":"Se examinan registros de demostración.", "ids":[]},
    {"titulo":"Comparabilidad", "texto":"Solo se registró el tiempo en pantalla. La comprensión se midió con instrumentos distintos.", "ids":["R1","R3","R4"], "tipo":"contraste", "comparador":"Pantalla frente a papel", "objecion":"Falta una medición equivalente."}
  ]
}
```

En apartados usa una entrada por párrafo con `texto` e `ids`. Omitir titulo continúa la sección y nivel permite encabezados de 1 a 3. El tipo contexto admite ids vacíos para contenido sin afirmaciones empíricas. Para un contraste usa tipo contraste y explicita el comparador. Los elementos opcionales de cada apartado son tablas y figuras con el contrato de articulo.py. Si ya insertaste manualmente las citas, señala `citas_integradas: true` y usa las cadenas de cita de cada fuente. Para bibliografías complejas añade la forma desambiguada en `fuentes[id].cita` antes de congelar la matriz.

Otros campos opcionales son titulo_en, autores, afiliaciones, contribuciones, highlights, revista, limites_revista, conflictos_revista, estilos, etiquetas, orden y muestras. El registro interno editorial acompaña el JSON sin incluirse en el manuscrito visible. Pasa la versión estable a lestark-journal-editor. Maqueta con lestark-scientific-report/scripts/articulo.py y vuelve a verificar figuras, citas y desbordamientos.
