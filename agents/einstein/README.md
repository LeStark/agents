# Lestark Einstein 5.1.0 (candidate)

[Guía en español](docs/guia.md) · [Manifest](agent.json) · [Source inventory](sources.lock.json) · [Evaluation](docs/evaluation.md)

## Install

Get Instalar-Lestark-Einstein-V5.1.0.py and SHA256SUMS from the same verified delivery. See [releases](https://github.com/LeStark/agents/releases) or [build this revision](../../docs/releasing.md) if the new tag has not been published. Compare the file hash with the expected checksum before executing it. Use 64-bit Python 3.12 and a regular user account. Install LibreOffice separately for article PDF conversion.

~~~sh
python Instalar-Lestark-Einstein-V5.1.0.py --version
python Instalar-Lestark-Einstein-V5.1.0.py
python Instalar-Lestark-Einstein-V5.1.0.py --comprobar
python Instalar-Lestark-Einstein-V5.1.0.py --demo-articulo ArticleDemo
~~~

The first full install downloads dependencies. Use --sin-internet to skip package installation when the scientific environment is already available. --demo runs the original sample report. --demo-articulo demonstrates the local editorial path with fictional data, a deliberately incomplete review and a Word file. Start a new Codex conversation after installing.

Keep the installer, automatic backup and rollback receipt. Recognized V3 and V4 files can be upgraded. Personal edits stop the operation. --revertir restores managed files from this installation and keeps the Python environment. --buscar-actualizaciones queries stable GitHub releases without installing them.

## Research team

| Role | Assignment |
| --- | --- |
| [Coordinator](codex/lestark-einstein.toml) | Define scope, reconcile results, approve the synthesis |
| [Search](codex/einstein-busqueda.toml) | Document queries and sources, including contrary results |
| [Verification](codex/einstein-verificacion.toml) | Re-extract claims from original documents |
| [Relationships](codex/einstein-relaciones.toml) | Link reports, replications and shared data |
| [Methods](codex/einstein-metodologia.toml) | Evaluate bias, comparability and uncertainty |
| [Critical review](codex/einstein-critica.toml) | Challenge conclusions and identify missing evidence |
| [Writing](codex/einstein-redaccion.toml) | Draft a manuscript from traceable results |
| [Visualization](codex/einstein-visualizacion.toml) | Map coverage and design figures |
| [Editing](codex/einstein-edicion.toml) | Check numbers, citations and consistency across outputs |
| [Methods referee](codex/einstein-revisor-metodos.toml) | Examine designs, overlap, calculations and uncertainty |
| [Editorial referee](codex/einstein-revisor-editorial.toml) | Read the abstract first and evaluate coherence and journal fit |
| [Journal editor](codex/einstein-editor-revista.toml) | Resolve objections and record what still needs human review |

The coordinator requests up to four concurrent specialists, subject to client limits and user authorization. Each additional thread consumes model resources. If delegation is unavailable the coordinator works in stages and should disclose that limitation. Parallel AI checks do not constitute independent human review.

## Evidence workflow

Use [the synthetic example](../../src/evidence/example.json) as a structural reference. Assign separate study, publication and result IDs. Map each result to its locator, limitations and source. A heatmap cell counts unique studies within that cell. Counts are coverage, not treatment effects. Studies may appear in multiple cells.

The local generator produces a Word document, PDF, Excel workbook, BibTeX, PNG and SVG maps, standalone HTML explorer and a ZIP containing inputs and reproduction code. PowerPoint is optional. Review the generated files before use. The renderer checks structure and links between IDs. It cannot verify the scientific truth of the input.

## Data boundaries

Model interactions follow the client configuration. Public database searches require network access and sometimes credentials. Use de-identified queries. External illustration services remain optional and require separate approval. HTML and reproduction packages embed source data. Inspect before sharing.


## Manuscripts

Keep review records separate from the formatted manuscript. The coordinator maps evidence, builds a critical synthesis, requests independent readings where authorized and checks responses against the current draft. Supply a per-request DOCX or use the [built-in layout](../../skills/lestark-scientific-report/references/articulo.md). Any unresolved journal requirements remain explicit. No workflow submits an article to a journal.

## V5 manuscript engine

Use the [local engine skill](../../skills/lestark-manuscript-engine/SKILL.md) and its command guide to checkpoint manuscript work. The engine only consumes real, supplied evidence, drafts and reviews. The native coordinator performs model steps; no background model service is implied. See the [project and acceptance criteria](docs/v5-project.md).
