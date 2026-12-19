---
name: lestark-journal-editor
description: Concilia dos dictámenes de una revisión científica, verifica cifras bilingües y citas contra la matriz y registra objeciones y cambios antes de la lectura humana.
---

# Edición de revista

Conserva el manuscrito y los dictámenes en privado. Ejecuta desde esta carpeta `python scripts/dictamen.py revision.json manuscrito.json inicial.json` con el JSON producido por lestark-review-article. Comunica la huella manuscrito_sha256 que imprime el programa a ambos lectores. Se calcula sobre el JSON canónico ordenando las claves y conservando Unicode. El script solo compara contenidos e identificadores. No delega ni autentica a nadie.

## Lecturas separadas

Entrega a cada lector la misma versión y la evidencia que necesita, sin el dictamen del otro. Usa los perfiles disponibles y peer-review. Si no hay delegación efectiva, realiza dos pasadas secuenciales, indica la limitación y evita atribuir independencia o arbitraje humano.

- **metodo**. Contrasta las fuentes y sus localizadores con los resultados principales. Comprueba selección, unidades de análisis, solapes, asignación de controles y denominadores, uso de modelos, intervalos, heterogeneidad y razonamiento causal. Examina por separado las inferencias de los autores y los cálculos de la revisión.
- **estilo**. Explica tras leer solo el resumen qué se encontró, respecto de qué y con qué límite. Compara la interpretación con el cuerpo y la traducción. Valora relevancia, síntesis, estructura, objeciones alternativas y requisitos de la revista. Señala fórmulas retóricas sin evidencia y recuentos que desplazan los resultados.

Cada lectura produce un JSON. Cambia rol e identificador según la lectura, declara el modo real entre subagente, humano y secuencial. Objeciones es una lista que puede estar vacía. Ejemplo ficticio:

```json
{"rol":"metodo","evaluador":"lector-1","modo":"secuencial","manuscrito_sha256":"HUELLA","conclusion":"Se requiere revisar el contraste.","objeciones":[{"id":"M1","gravedad":"mayor","ubicacion":"Resultados, párrafo 2","evidencia":"La fuente mide otro desenlace.","correccion":"Separar los desenlaces."}]}
```

## Decidir y volver a comprobar

Ejecuta con rutas de salida nuevas:

```sh
python scripts/dictamen.py revision.json manuscrito.json auditoria.json --metodo metodo.json --estilo estilo.json
python scripts/dictamen.py revision.json corregido.json cierre.json --metodo metodo_nuevo.json --estilo estilo_nuevo.json --antes manuscrito.json --decisiones decisiones.json --estricto
```

Clasifica cada objeción como mayor si afecta a la validez, el comparador, la dirección, el denominador, la procedencia de una cifra o la fidelidad de la traducción. Usa menor si afecta a la claridad sin modificar el resultado. Ante discrepancias, mantén ambas posiciones y decide mediante la fuente, sin votar. Conserva el registro original. Para confirmar la resolución en una versión nueva, ambos revisores vuelven a evaluar la versión actual y conservan los IDs de los puntos tratados.

El archivo decisiones.json contiene una lista de respuestas. Ejemplo ficticio:

```json
[{"id":"M1","accion":"corregida","justificacion":"Se separaron los grupos.","prueba":"Tabla 2 revisada, fila 1.","manuscrito_sha256":"HUELLA_ACTUAL"}]
```

Las acciones admitidas son corregida o desestimada con justificación y prueba. No cierres objeciones por silencio. No alteres el registro de trazabilidad para eludir los controles. Cambios cuantitativos, de autoría o de bibliografía precisan nueva validación de la matriz y de las fuentes. Revisa manualmente las variaciones léxicas de causalidad, negación, signos, definiciones y citas narrativas. Los patrones automáticos no cubren todas las unidades ni equivalencias lingüísticas y pueden emitir falsos positivos.

La decisión revision_mayor bloquea resultados con incoherencias u objeciones mayores abiertas. revision_menor identifica ediciones o comprobaciones pendientes, incluidas lecturas ausentes. lectura_humana solo indica que los controles declarados permiten pasar a lectura humana. En modo estricto las dos primeras salidas devuelven código 1 tras guardar el informe. Una entrada inválida impide la evaluación. No equipares esta comprobación con publicación ni aprobación editorial.
