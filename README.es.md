# LeStark Agents

Agentes especializados para Codex. Cada agente tiene su propia versión, documentación y herramientas. Puedes instalar uno sin instalar los demás.

[English](README.md) · [Catálogo JSON](catalog.json) · [Arquitectura](docs/architecture.md) · [Cómo contribuir](CONTRIBUTING.md)

## Catálogo

| Agente | Entorno | Especialidad | Versión |
| --- | --- | --- | --- |
| [Lestark Einstein](agents/einstein/docs/guia.md) | Codex | Revisión bibliográfica, mapas de evidencia e informes científicos | 3.0.0 |

### Lestark Einstein

**[Descargar instalador para Codex](https://github.com/LeStark/agents/releases/download/einstein-v3.0.0/Instalar-Lestark-Einstein-V3.py)** · [SHA-256](https://github.com/LeStark/agents/releases/download/einstein-v3.0.0/SHA256SUMS) · [Guía de inicio](agents/einstein/docs/guia.md)

```sh
python Instalar-Lestark-Einstein-V3.py
python Instalar-Lestark-Einstein-V3.py --comprobar
```

Recomendado: Python 3.12 de 64 bits. La primera instalación completa descarga las bibliotecas científicas.

**1 coordinador · 8 perfiles de especialistas · 15 skills.** Einstein vincula las publicaciones de un mismo estudio, identifica discrepancias y permite rastrear los resultados hasta su fuente. El ejemplo incluido utiliza datos ficticios.

> Usa Lestark Einstein para revisar la evidencia sobre comprensión lectora en papel y pantalla. Delega verificaciones independientes cuando sea útil. Distingue estudios de publicaciones y señala lo que no se pudo verificar.

[Perfiles](agents/einstein/codex/) · [Skills propias](skills/) · [Historial](agents/einstein/docs/CHANGELOG.md)

## Privacidad y licencias

Consulta las [recomendaciones de seguridad](SECURITY.md). El código de LeStark se distribuye bajo [MIT](LICENSE). Los componentes externos conservan sus [licencias y avisos](THIRD_PARTY.md).
