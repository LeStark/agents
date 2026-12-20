# LeStark Agents

Agentes especializados para Codex. Cada agente tiene su propia versión, documentación y herramientas. Puedes instalar uno sin instalar los demás.

[English](README.md) · [Catálogo JSON](catalog.json) · [Arquitectura](docs/architecture.md) · [Cómo contribuir](CONTRIBUTING.md)

## Catálogo

| Agente | Entorno | Especialidad | Versión |
| --- | --- | --- | --- |
| [Lestark Einstein](agents/einstein/docs/guia.md) | Codex | Revisión bibliográfica, mapas de evidencia e informes científicos | 5.1.1 |

### Lestark Einstein 5.1.1 (candidato)

[Instalación y reversión](agents/einstein/docs/guia.md) · [Versiones publicadas](https://github.com/LeStark/agents/releases) · [SHA-256 del instalador de este código](agents/einstein/SHA256SUMS)

**Un coordinador, 11 perfiles y 22 skills.** Einstein separa informes y artículos, compara estudios por preguntas, contrasta el resumen y el abstract y registra las objeciones antes de exportar Word y PDF. Usa una plantilla DOCX por encargo o el formato integrado. Los dictámenes de IA requieren revisión humana. V5 añade un motor local retomable de manuscritos; consulta el [proyecto de cinco sprints](agents/einstein/docs/v5-project.md) y la [guía del motor](skills/lestark-manuscript-engine/SKILL.md). La publicación estable V5 requiere aprobación posterior.

~~~sh
python Instalar-Lestark-Einstein-V5.1.1.py --version
python Instalar-Lestark-Einstein-V5.1.1.py
python Instalar-Lestark-Einstein-V5.1.1.py --comprobar
python Instalar-Lestark-Einstein-V5.1.1.py --demo-articulo EinsteinDemo
~~~

> Usa Lestark Einstein para revisar la evidencia sobre comprensión lectora en papel y pantalla. Delega verificaciones independientes cuando sea útil. Distingue estudios de publicaciones y señala lo que no se pudo verificar.

[Perfiles](agents/einstein/codex/) · [Skills propias](skills/) · [Historial](agents/einstein/docs/CHANGELOG.md)

## Privacidad y licencias

Consulta las [recomendaciones de seguridad](SECURITY.md). El código de LeStark se distribuye bajo [MIT](LICENSE). Los componentes externos conservan sus [licencias y avisos](THIRD_PARTY.md).
