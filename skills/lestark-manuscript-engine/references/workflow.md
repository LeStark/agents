# Contratos de ejecución y recuperación

Usa Python local de Einstein. Los ejemplos muestran comandos relativos a la carpeta `scripts` de esta skill. En una instalación real, resuelve las rutas absolutas y usa el intérprete aislado de Einstein. Conserva las salidas intermedias en una carpeta de trabajo privada distinta de `proyecto/checkpoints`. No edites un checkpoint.

## Inicio y estados

```sh
python engine.py init proyecto revision.json --max-attempts 3
python engine.py status proyecto
python engine.py begin proyecto plan
python planning.py plan proyecto/revision.json plan.json
python engine.py complete proyecto plan plan.json
```

La inicialización congela tanto la matriz como el conjunto bibliográfico. Si ya se acordó un conjunto de referencias, usa `--approved-references referencias.json` al iniciar, con `revision_sha256`, `ids` (publicaciones aprobadas) y `required_ids` (subconjunto obligatorio). Si no se suministra, se deriva de los resultados planificados y no hay IDs obligatorios adicionales. El archivo `proyecto/approved_references.json` es el único autorizado para la validación posterior.

Cada fase se inicia con `engine.py begin proyecto FASE` y se concluye con `engine.py complete proyecto FASE ARTEFACTO.json`. Usa exactamente las rutas que el manifiesto registra. Si una llamada a modelo o una operación falla, registra un motivo breve sin información confidencial y retoma:

```sh
python engine.py fail proyecto draft "Respuesta incompleta"
python engine.py retry proyecto draft
python engine.py verify proyecto
```

Si una sesión se interrumpió con fase running, usa retry solo después de comprobar que no hay otro ejecutor trabajando. El límite de intentos no se reinicia. Los archivos rechazados se conservan en la carpeta privada de trabajo, y los checkpoints terminados son verificados en cada transición. Una modificación de matriz, plan o de una etapa ya cerrada exige un nuevo proyecto, con referencia al anterior; nunca edites huellas o el manifiesto manualmente. Las huellas detectan corrupción accidental, no un atacante capaz de reescribir todo el directorio.

## Escritura y dictámenes

```sh
python engine.py begin proyecto draft
# El redactor nativo entrega redaccion.json (no usar ejemplos como evidencia).
python planning.py draft proyecto/revision.json plan.json redaccion.json draft.json
python engine.py complete proyecto draft draft.json
python engine.py begin proyecto review
# Los revisores nativos entregan review.json sobre la huella exacta de draft.json.
python engine.py complete proyecto review review.json
```

El redactor recibe plan.json y fuentes autorizadas. El JSON de redacción incluye revision_sha256, plan_sha256 (SHA-256 del JSON canónico ordenado, sin sangría y con Unicode sin ASCII escaping, según la función digest), resumen, abstract y apartados. Cada apartado tiene section_id, texto, ids de resultados asignados y tipo (contexto si no hay evidencia). Las omisiones requieren exclusiones_plan con section_id, id y motivo. Cada párrafo puede incluir elementos de tipo tabla o figura con IDs de resultados de ese párrafo, referencia textual y fuente con IDs de publicación; el título o leyenda debe incluir la fuente. Las tablas aceptan filas rectangulares editables. Las figuras PNG/JPEG requieren archivo local y SHA-256; proporciónalas mediante --assets-root en exportación.

El expediente review.json contiene metodo y estilo, y opcionalmente decisiones. Cada dictamen tiene rol (metodo o estilo), evaluador (identidad real o identificador operativo), modo (subagente, secuencial o humano según lo que ocurrió), manuscrito_sha256, conclusion, objeciones y dos mapas de seis entradas:
- puntuaciones: problema, metodo, resumen, sintesis, evidencia, consecuencia (0 = ausente/erróneo, 1 = requiere reconstrucción, 2 = explícito/verificable).
- ubicaciones: localizador verificable para cada dominio.

Una objeción incluye id único, ubicacion, evidencia, correccion, gravedad (mayor o menor). Una decisión incluye id, accion (corregida o desestimada), justificacion, prueba y manuscrito_sha256 actual. V5 no acepta revisiones secuenciales para acreditar dos lecturas distintas, puntuaciones cero o objeciones sin resolver en la validación final. No fabriques registros para cerrar fases.

## Refinamiento y validación

```sh
python engine.py begin proyecto refine
python refinement.py init iteraciones proyecto/revision.json draft.json review.json
# Si hay ajustes: preparar y revisar candidate.json y candidate-review.json.
python refinement.py propose iteraciones candidate.json candidate-review.json
python refinement.py bundle iteraciones > refine.json
python engine.py complete proyecto refine refine.json
```

El motor conserva el borrador original y las candidatas aceptadas/rechazadas. Si devuelve rechazo, consulta status para obtener la última aceptada y trabaja con un archivo nuevo. Si no se necesita modificación, el bundle de la iteración inicial puede pasar si el borrador y sus dictámenes superan las reglas. Al modificar un manuscrito, recoge decisiones de objeciones previas en decisiones_anteriores vinculadas a la nueva huella; no cambies resultados, citas, comparadores ni evidencia congelada. Un defecto científico que exige variar datos o tesis debe resolverse en un nuevo proyecto, no mediante refinamiento de estilo.

Extrae manuscript y review_bundle de refine.json a final.json y final-review.json sin cambiar su contenido. Para un candidato modificado prepara dos pares ciegos en archivos separados:

```sh
python evaluation.py blind proyecto/revision.json draft.json final.json revisor-A packet-A.json key-A.json
python evaluation.py blind proyecto/revision.json draft.json final.json revisor-B packet-B.json key-B.json
```

Solo entrega packet a cada revisor real; guarda key en privado. Las valoraciones tienen evaluador, modo, packet_sha256, reconocida (booleano), ratings con A y B; para cada versión incluye puntuaciones, ubicaciones y defectos_criticos (lista). Consolida comparison.json como pairs: lista de objetos key y ratings, ambos completos. Un empate o una regresión no acredita mejora. El programa no certifica que un evaluador sea humano, independiente ni ciego.

```sh
python engine.py begin proyecto validate
python evaluation.py validate proyecto/revision.json final.json final-review.json proyecto/approved_references.json validation.json --baseline draft.json --comparison comparison.json
python engine.py complete proyecto validate validation.json
```

Para el borrador sin cambios omite --comparison. Si validation.json indica blocked, no lo uses para exportar. Conserva el borrador etiquetado y explica los pendientes. Las métricas bibliográficas son solapamiento con el conjunto declarado (no exhaustividad, relevancia semántica o veracidad). Un resultado pass se limita a las comprobaciones locales.

## Exportación

```sh
python engine.py begin proyecto export
python export.py proyecto/revision.json final.json validation.json salida --format docx --format latex
python engine.py complete proyecto export salida/export.json
python engine.py verify proyecto
```

Para PDF, añade --format pdf (requiere LibreOffice y el entorno científico). LaTeX es código fuente escapado, no PDF compilado. Usa --template para una plantilla DOCX autorizada por encargo; no ejecuta TeX ni código de gráficos generado. Las figuras opcionales son SVG de cobertura de estudios derivados de la matriz (no estimaciones de efecto); usa --figures specs.json con una lista de objetos id, title, ids (resultados congelados), group_by (tema, desenlace, calidad o contexto). Se cuentan estudios únicos por categoría, que pueden solaparse; cada SVG tiene su JSON de datos y localizadores. El resultado se registra con inventario y huellas y se copia al checkpoint definitivo. Inspecciona los archivos visualmente antes de entregarlos y no publiques datos privados.

## Límites

Este flujo es una máquina de estados local coordinada por Codex, no un daemon ni una cola de tareas de IA que funcione sin sesión. No es una revisión sistemática automática ni sustituye los especialistas y herramientas de búsqueda de V4. Una evaluación exitosa requiere decisión humana antes de una publicación. No se llama a Gemini/OpenAI directamente ni se ejecutan scripts de terceros.

## Diagramas integrados

Genera una figura de cobertura desde resultados congelados con `python diagram.py proyecto/revision.json grafico.png --ids R1 R2 --titulo "Cobertura de estudios"`. El programa devuelve archivo, sha256, IDs y publicaciones; registra estos valores en el elemento figura del párrafo y usa la carpeta de la imagen con `export.py --assets-root`. El diagrama cuenta estudios únicos por tema y no representa efectos. Otros diagramas deben aportarse como PNG/JPEG con su huella y fuentes verificables.

Ejemplo de `elementos` dentro de un párrafo de `apartados` (IDs de demostración; reemplazar con evidencia real). El párrafo debe mencionar «Tabla 1» y «Figura 1» y tener los IDs R1 y R2:

```json
[
  {"tipo":"tabla", "ids":["R1","R2"], "referencia":"Tabla 1", "fuente":"P1; P2", "titulo":"Tabla 1. Estudios. Fuente: P1; P2", "filas":[["Estudio","Resultado"],["P1","Dato verificado"],["P2","Dato verificado"]]},
  {"tipo":"figura", "ids":["R1","R2"], "referencia":"Figura 1", "fuente":"P1; P2", "leyenda":"Figura 1. Cobertura. Fuente: P1; P2", "archivo":"grafico.png", "sha256":"HUELLA_PNG_GENERADA_POR_DIAGRAM_PY"}
]
```

Los controles comprueban la relación estructural, no que la interpretación de cada celda sea científicamente correcta. El especialista debe contrastar valores, unidades y descripciones con las fuentes y revisar visualmente todos los documentos.

## V5.1 · Plan y ejecución visual

1. `python visual_plan.py propose proyecto/revision.json plan-visual.json` propone tablas y cobertura por sección, y PRISMA solo con registros individuales conciliados. La propuesta se puede editar y verificar con `visual_plan.py verify`. Cambia a `aprobada` las entradas seleccionadas; conserva el plan y motivo de selección.
2. `python visual_workflow.py proyecto/revision.json plan-visual.json visuales` genera tablas editables con procedencia por celda y figuras PNG/PDF más datos CSV/JSON, especificación y manifiesto. El proceso no genera ni inventa párrafos. `visuales/handoff.json` contiene cada bloque `elemento` y la sección correspondiente. Inserta cada bloque en `apartados[].elementos`, incluye su referencia en el texto y los IDs en el párrafo. Usa `visuales/assets` como `--assets-root` al exportar. Registra y conserva el plan y la carpeta completa para reproducibilidad.
3. Las tablas con `scientific` se reconstruyen desde la matriz al validar; las figuras tienen huellas y datos asociados. Los controles no certifican científicamente las fuentes ni sustituyen una inspección visual. Ninguna conversión de unidades o metaanálisis se ejecuta automáticamente.
4. `python latex_pipeline.py prepare proyecto paquete-latex --assets-root visuales/assets` lee el checkpoint de validación y guarda fuentes LaTeX escapadas y recursos. `python latex_pipeline.py compile paquete-latex articulo.pdf` requiere Linux con bubblewrap, compilador y distribución TeX funcionales. Sin aislamiento o dependencias, conserva el paquete y reporta el PDF como pendiente. El PDF vectorial de cada gráfico se conserva por separado; el manuscrito usa el PNG aprobado hasta que pueda verificarse la equivalencia y la compatibilidad del compilador.

   En Ubuntu 22.04, las dependencias de compilación incluyen `bubblewrap texlive-latex-base texlive-latex-recommended texlive-fonts-recommended cm-super` y la biblioteca Python `pypdf`. El sistema debe permitir los espacios de nombres que utiliza Bubblewrap; instalar los paquetes no garantiza que el aislamiento esté habilitado.
