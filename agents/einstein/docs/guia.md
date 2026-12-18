# Einstein 3.0.1 para Codex

[Catálogo](../../../README.es.md) · [Perfiles](../codex/) · [Ejemplo ficticio](../../../src/evidence/example.json)

## Instalación en Windows

Descarga [el instalador](https://github.com/LeStark/agents/releases/download/einstein-v3.0.1/Instalar-Lestark-Einstein-V3.py) y [su suma SHA-256](https://github.com/LeStark/agents/releases/download/einstein-v3.0.1/SHA256SUMS). Utiliza Python 3.12 de 64 bits con venv y una cuenta de usuario normal. Abre PowerShell en la carpeta donde guardaste ambos archivos.

```powershell
Get-FileHash .\Instalar-Lestark-Einstein-V3.py -Algorithm SHA256
Get-Content .\SHA256SUMS
```

Compara ambas huellas. Si coinciden, ejecuta lo siguiente.

```powershell
python .\Instalar-Lestark-Einstein-V3.py
python .\Instalar-Lestark-Einstein-V3.py --comprobar
python .\Instalar-Lestark-Einstein-V3.py --demo EinsteinDemo
```

En Mac Intel, el instalador selecciona PyMuPDF 1.28.2 para disponer de un paquete compatible. En macOS y Linux usa `shasum -a 256` o `sha256sum` y ejecuta `python3 Instalar-Lestark-Einstein-V3.py` con las mismas opciones. Abre el archivo explorador.html de la carpeta EinsteinDemo. Elige una carpeta nueva o vacía.

Los perfiles quedan en `~/.codex/agents` o en la ruta configurada mediante CODEX_HOME. Las skills nuevas van a `~/.agents/skills`. La actualización respeta los archivos personalizados y crea una copia del coordinador anterior cuando reconoce su versión. Si encuentra diferencias locales, revisa los archivos indicados antes de repetir el proceso.

La instalación completa descarga las bibliotecas científicas. Si falla la descarga, vuelve a ejecutar el instalador. Usa `--sin-internet` para instalar solo archivos. La demostración necesita el entorno completo. Codex se instala por separado. Para iniciar desde la terminal, usa `--iniciar` con Codex CLI. Evita incluir material confidencial en esa pregunta porque se pasa como argumento del proceso.

## Primera investigación

En esta rama de desarrollo, para preparar un artículo puedes adjuntar una plantilla DOCX al encargo. En su ausencia se usa el formato integrado. Consulta la [guía de artículos](../../../skills/lestark-scientific-report/references/articulo.md). Requiere el instalador compilado de esta rama. La distribución 3.0.1 publicada no contiene esta función.

Abre una conversación nueva en Codex. Indica el objetivo, periodo, criterios de inclusión y entregables.

> Usa Lestark Einstein para comparar la comprensión lectora en papel y pantalla. Busca también resultados negativos. Delega en subagentes si es útil. Entrega la matriz y explica qué estudios no se pueden comparar.

El coordinador decide cuándo convocar especialistas, con un máximo solicitado de cuatro simultáneos y sujeto a los límites del cliente. Cada hilo consume recursos. Si no hay delegación, trabaja por etapas y declara esa limitación.

## Cómo interpretar un informe

- Distingue estudios, publicaciones y resultados. Un mismo ensayo puede tener varios artículos.
- Cada celda del mapa representa estudios únicos por tema y desenlace. El color indica cobertura. Un cero indica que la selección no contiene estudios para esa combinación.
- Abre una ficha del tablero para consultar el contexto, las limitaciones y la ubicación de la evidencia.
- Revisa las afirmaciones en sus fuentes originales. Dos lecturas de IA no sustituyen la revisión humana.
- El tablero y el ZIP incorporan datos de la revisión. Verifica confidencialidad y permisos antes de compartirlos. No incluyas claves ni documentos restringidos.

## Alcance

La instalación está dirigida a Codex. Las consultas a índices bibliográficos pueden requerir red y credenciales. Las herramientas externas de imágenes requieren autorización separada. La generación local de informes parte de datos estructurados y no ejecuta una búsqueda por sí sola.

## Si ya tienes Einstein V3

Si el diagnóstico indica que solo faltan recursos complementarios, ejecuta una vez el instalador con la opción --sin-internet. Se añadirán los avisos y el paquete de plantillas que falten. Vuelve a ejecutar --comprobar para confirmar el resultado.
