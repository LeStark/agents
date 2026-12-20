# Lestark Einstein 5.1.0 para Codex (candidato)

[Catálogo](../../../README.es.md) · [Cambios](CHANGELOG.md) · [Evaluación](evaluation.md) · [Revistas](venue-study.md)

## Instalar o pasar desde las series 3 y 4

Usa Python 3.12 de 64 bits, venv y Codex. Conserva el instalador para revertir. El PDF de artículos requiere LibreOffice. Para descargar las bibliotecas científicas necesitas internet la primera vez. Trabaja sin privilegios de administrador.

1. Obtén el instalador V5 y SHA256SUMS del mismo paquete. Si todavía no aparece en [publicaciones](https://github.com/LeStark/agents/releases), usa la entrega privada verificada o compila esta versión según la [guía de construcción](../../../docs/releasing.md).
2. Abre PowerShell en la carpeta del paquete y comprueba la huella de la misma revisión.

~~~powershell
$archivo = ".\Instalar-Lestark-Einstein-V5.1.0.py"
$esperada = ((Get-Content .\SHA256SUMS -Raw) -split '\s+')[0]
if ((Get-FileHash $archivo -Algorithm SHA256).Hash -ne $esperada) { throw "Huella diferente" }
python $archivo --version
python $archivo
if ($LASTEXITCODE -eq 0) { python $archivo --comprobar }
~~~

3. Si tienes el entorno científico compatible, puedes ejecutar `python $archivo --sin-internet` en lugar de la instalación completa y después `python $archivo --comprobar`. Esta opción omite pip. Cuando falte el entorno, ejecuta el instalador sin opciones. En macOS o Linux verifica mediante `shasum -a 256` o `sha256sum` y usa `python3`.
4. Abre una conversación nueva de Codex. La comprobación debe mostrar el coordinador 5.1.0, 22 skills, 11 perfiles y el entorno verificado. La CLI solo se necesita para la opción `--iniciar`.
5. Para probar sin un modelo ni datos privados usa `python $archivo --demo-articulo DemoArticulo`. Genera una matriz ficticia, un mapa de argumentos, un manuscrito, un dictamen con pendientes intencionales y Word. La opción `--demo DemoInforme` conserva el informe con anexos. Usa carpetas nuevas.

## Usar el agente

> Usa Lestark Einstein para preparar una revisión crítica con la matriz adjunta. Distingue el efecto frente a cada control, verifica el resumen español y el abstract en inglés y entrega Word y PDF. Delega dos lecturas separadas e informa de cualquier límite.

Si adjuntas una plantilla Word, prevalece en ese encargo. Si falta, Einstein usa el formato integrado. Una plantilla ilegible requiere corrección o elección expresa. La [guía de artículos](../../../skills/lestark-scientific-report/references/articulo.md) detalla la estructura aceptada. Si la revista no está definida, el manuscrito queda sujeto a verificación editorial.

En artículos, el coordinador parte de los resultados verificados y usa el [mapa de argumentos](../../../skills/lestark-scientific-storytelling/SKILL.md), la [síntesis](../../../skills/lestark-review-article/SKILL.md) y el [dictamen](../../../skills/lestark-journal-editor/SKILL.md). Los módulos de estilo se incluyen localmente. La ruta de informe mantiene los anexos, figuras y el explorador. Los registros y anexos pueden contener material privado. Consérvalos fuera de repositorios públicos.

## Recuperación y actualizaciones

La instalación utiliza las carpetas de agentes bajo CODEX_HOME, normalmente ~/.codex, y las skills de usuario bajo ~/.agents/skills o su ubicación compatible anterior. Detecta las versiones conocidas 3.0.1, 3.0.1 con plantillas y 4.0.0. Antes de sustituirlas guarda el coordinador previo y un registro de reversión en el perfil de Einstein. Conserva esos respaldos. Un archivo modificado detiene la operación y se identifica para revisión.

- `python $archivo --buscar-actualizaciones` consulta versiones estables mediante la API pública de GitHub. No instala nada.
- `python $archivo --revertir` restaura los archivos gestionados desde el registro de este instalador. Conserva el entorno de Python. Ante discrepancias revisa los archivos indicados antes de volver a intentar.
- Después de instalar o revertir, vuelve a abrir Codex. Verifica la versión restaurada con su instalador correspondiente.

La automatización encuentra inconsistencias y solicita revisión cuando faltan datos. Un resultado favorable no certifica la veracidad de una publicación, la aceptación de una revista ni la autoría humana.

## Motor de manuscritos V5

Para una revisión completa, pide a Einstein que utilice el [motor retomable](../../../skills/lestark-manuscript-engine/SKILL.md). Conserva la ruta del proyecto local para reanudar desde el último checkpoint en otra sesión de Codex. El motor no llama modelos por sí mismo: el coordinador usa sus perfiles nativos y registra los productos entregados. Los nuevos controles no equivalen a revisión por pares ni prometen ejecución en segundo plano.
