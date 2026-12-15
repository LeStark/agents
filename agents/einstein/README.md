# Lestark Einstein · 3.0.0

[Guía en español](docs/guia.md) · [Manifest](agent.json) · [Source inventory](sources.lock.json)

Einstein coordinates a review from scope to evidence extraction, critical appraisal and publication. It uses the user's language, defaulting to Spanish. Files under `codex/` are source profiles. Use the generated installer to materialize the complete skills and scripts.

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

The coordinator requests up to four concurrent specialists, subject to client limits and user authorization. Each additional thread consumes model resources. If delegation is unavailable the coordinator works in stages and should disclose that limitation. Parallel AI checks do not constitute independent human review.

## Evidence workflow

Use [the synthetic example](../../src/evidence/example.json) as a structural reference. Assign separate study, publication and result IDs. Map each result to its locator, limitations and source. A heatmap cell counts unique studies within that cell. Counts are coverage, not treatment effects. Studies may appear in multiple cells.

The local generator produces a Word document, PDF, Excel workbook, BibTeX, PNG and SVG maps, standalone HTML explorer and a ZIP containing inputs and reproduction code. PowerPoint is optional. Review the generated files before use. The renderer checks structure and links between IDs. It cannot verify the scientific truth of the input.

## Data boundaries

Model interactions follow the client configuration. Public database searches require network access and sometimes credentials. Use de-identified queries. External illustration services remain optional and require separate approval. HTML and reproduction packages embed source data. Inspect before sharing.
