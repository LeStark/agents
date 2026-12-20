---
name: lestark-manuscript-engine
description: Gestiona proyectos de manuscritos científicos retomables, con evidencia congelada, planificación, redacción, revisión, refinamiento, validación y exportación local.
---

# Motor de manuscritos V5

Úsalo para producir o revisar un manuscrito completo con Lestark Einstein. No sustituye la investigación, el cribado, la extracción, la crítica ni la verificación de fuentes. No realiza llamadas a modelos o motores externos: el coordinador debe ejecutar los pasos de IA con sus herramientas nativas e introducir sus entregas reales en los contratos locales.

1. Lee el flujo de Einstein y las skills de evidencia, storytelling, revisión de artículo y editor. Congela la matriz `revision.json` después de verificar los resultados. Un cribado abierto impide declarar exhaustividad o una revisión sistemática terminada.
2. Abre un proyecto local nuevo, o recupera el existente. Verifica las huellas de los artefactos antes de continuar. Evita almacenar el proyecto en repositorios públicos.
3. Sigue las transiciones plan → draft → review → refine → validate → export. El contrato de cada fase es verificable. Si una fase falla, registra el fallo y recupera el último checkpoint; no repitas automáticamente las fases concluidas.
4. Solicita redacción al especialista nativo con objetivos y evidencia autorizada. No inventes texto de resultados, evaluadores, puntuaciones, autorizaciones ni dictámenes. Si falta una lectura independiente, conserva el manuscrito como borrador y explícita la limitación.
5. Aplica los controles de integridad, alcance y consistencia V4 a cada versión, incluso las mejoradas editorialmente. Requiere decisiones documentadas para objeciones materiales. El estado de software favorable nunca acredita aceptación de revista ni sustituye revisión humana.
6. Exporta a un destino nuevo. Conserva la salida Word/PDF y admite fuente LaTeX opcional; no ejecutes código generado por modelos ni TeX sin autorización y aislamiento. Comprueba visualmente los documentos antes de entregarlos.

Los cinco scripts bajo `scripts/` admiten `--help`; consulta sus opciones exactas. La guía de comandos y contratos debe mantenerse sincronizada con sus pruebas.

Lee [references/workflow.md](references/workflow.md) antes de crear un proyecto: incluye comandos, esquema de entregas, reintentos, dictámenes, comparación ciega y formatos.

Incluye tablas y diagramas dentro del manuscrito cuando aporten a la síntesis. Cada elemento requiere título, fuente, IDs de resultados y una referencia en el párrafo correspondiente. Genera diagramas de cobertura con scripts/diagram.py; revisa cifras y legibilidad en Word y PDF. Lee references/workflow.md para el contrato.

## V5.1 · Plan y visualización reproducible

Para un artículo completo crea un plan visual con `scripts/visual_plan.py propose`; revisa y marca como `aprobada` cada propuesta que responda una pregunta del artículo. Usa `scripts/visual_workflow.py` para generar tablas editables desde la matriz y figuras con sus datos, código y huellas. Pasa los bloques y referencias al redactor, conserva las carpetas de assets y después ejecuta las validaciones editoriales normales. No simules aprobación humana ni certificados de exactitud: el coordinador puede seleccionar y justificar autónomamente las propuestas coherentes con el encargo. Revisa valores y fuente original. Para LaTeX usa `scripts/latex_pipeline.py` solo tras el checkpoint validado; compila solo con el sandbox soportado, deja archivos fuente y limitación si no está disponible. Conserva PNG validado al no poder demostrar equivalencia del PDF vectorial. Consulta el contrato detallado en references/workflow.md.
