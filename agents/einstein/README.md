# Lestark Einstein · 3.0.1

Development preview: the [article renderer](../../skills/lestark-scientific-report/references/articulo.md) uses a per-request DOCX or the bundled manuscript style. Build from this branch to test it. The published 3.0.1 download predates this feature.

[Guía en español](docs/guia.md) · [Manifest](agent.json) · [Source inventory](sources.lock.json)

Einstein coordinates a review from scope to evidence extraction, critical appraisal and publication. It uses the user's language, defaulting to Spanish. Files under `codex/` are source profiles. Use the generated installer to materialize the complete skills and scripts.

## Install

Download [Instalar-Lestark-Einstein-V3.py](https://github.com/LeStark/agents/releases/download/einstein-v3.0.1/Instalar-Lestark-Einstein-V3.py) and [SHA256SUMS](https://github.com/LeStark/agents/releases/download/einstein-v3.0.1/SHA256SUMS). Use a normal user account, [Codex](https://developers.openai.com/codex/cli/) and 64-bit Python 3.12 with venv. Run from the download directory. Use `python3` if required on your system.

```sh
python Instalar-Lestark-Einstein-V3.py
python Instalar-Lestark-Einstein-V3.py --comprobar
python Instalar-Lestark-Einstein-V3.py --demo EinsteinDemo
```

The first command installs profiles and downloads packages into a dedicated Python environment. The demo needs a new or empty directory and no API keys. Open `EinsteinDemo/explorador.html` in a browser. Use `--sin-internet` to install files only, then run the normal command when online. Use `--iniciar` for interactive Codex CLI or ask for Lestark Einstein in a new Codex conversation. CLI prompts are passed as process arguments. Avoid confidential details there.

Profiles go under `$CODEX_HOME/agents` (default `~/.codex/agents`). New skills go under `~/.agents/skills`. Identical legacy skills are reused. Recognized older coordinators are backed up before replacement. For a local conflict, keep your copy and compare it with source before trying again. An interrupted package download leaves the files in place. Re-run to finish installation.

[Build and verification](../../docs/releasing.md) · [Expected digest](SHA256SUMS)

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
