# LeStark skills

| Skill | Output |
| --- | --- |
| [Evidence mapping](lestark-evidence-mapping/SKILL.md) | Study-level coverage CSV, SVG and PNG |
| [Scientific report](lestark-scientific-report/SKILL.md) | Editable report, references, figures, explorer and reproducibility package |
| [Research dashboard](lestark-research-dashboard/SKILL.md) | Local HTML with filters and study details |

These are source definitions. The packager takes the [shared renderer](../src/evidence/render.py) and [example](../src/evidence/example.json) and includes them in each installed skill. The [mode mapping](../agents/einstein/render-modes.json) chooses the output. Copying just one source folder omits its generated resources.
