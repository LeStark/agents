# Third-party notices

The root MIT license applies to original LeStark code. The following sources retain their own notices and terms.

## K-Dense scientific agent skills

Source: [K-Dense-AI/scientific-agent-skills at 157fc7b](https://github.com/K-Dense-AI/scientific-agent-skills/tree/157fc7be3a4b6784821be0b58fa19d69b26990e0/skills). Copyright 2025 K-Dense Inc. Each of the 12 [vendored skills](vendor/) includes its LICENSE-K-Dense.md file. The portable Codex version moved the compatibility field into metadata where present. Paths and SHA-256 values for released files are in the [Einstein inventory](agents/einstein/sources.lock.json).

- literature-review, citation-management, scientific-critical-thinking
- database-lookup, networkx, statistical-analysis
- hypothesis-generation, peer-review, scientific-writing
- scientific-visualization, scientific-slides, venue-templates

NetworkX materials also carry a [BSD 3-Clause notice](vendor/networkx/LICENSE-NetworkX.txt). Other Python libraries install separately through pip.

## Nature Skills · editorial integration

Source: [Yuan1z0825/nature-skills at 53cecc0](https://github.com/Yuan1z0825/nature-skills/tree/53cecc0d65c9a0113bd34e00e1e0567c8c38f60e), under the [Apache License 2.0](vendor/nature-writing/LICENSE-Apache-2.0.txt). This independent project supplies writing guidance. It does not set journal policy or provide human peer review.

LeStark adapted three entry points in Spanish. Each folder contains its own full license, change notice, upstream commit, Git object IDs and only the local references it uses. The Einstein source inventory separately pins the SHA-256 of all distributed files.

| Local module | Scope | Provenance |
| --- | --- | --- |
| nature-writing | Manuscript structure, comparative synthesis and drafting the abstract last | [Files and adaptations](vendor/nature-writing/NOTICE.md) |
| nature-polishing | Language, terminology, numerical and bilingual consistency | [Files and adaptations](vendor/nature-polishing/NOTICE.md) |
| nature-reviewer | Two internal readings and a separate editorial consistency check | [Files and adaptations](vendor/nature-reviewer/NOTICE.md) |

### Integration decision · LEIN-R1-S1-SPK01

The upstream routers depend on additional manifests, fragments, shared directories and workflows outside the manuscript brief. Installing entire upstream packages at runtime would introduce version drift and a network dependency. The selected distribution includes 13 distinct reference documents, 16 copies including repeated shared guides. Each module carries its own subset of `nature-shared/core`. These folders are passive resources without an independent entry point. No upstream executable, third-party article collection, download facility, dependency installer, API key or network request is required for the three modules.

Use the existing scientific writing or peer review workflow when an extension is unavailable and report the limitation explicitly. An incomplete package must fail integrity verification. A working installation is not evidence of manuscript quality.

For updates, inspect upstream terms, relevant files, attribution and resource paths again. Keep the upstream files byte-identical or add a prominent modification notice. Update the per-module notices and source inventory together. Run `python -m unittest discover -s tests -p test_nature.py -v` for Git object IDs, duplicate consistency and local dependency coverage. This check verifies file provenance and navigation. The editorial comparison requires separate evidence.

## Elsevier Elsarticle

Copyright Elsevier Ltd. The three elsarticle templates and three bibliography styles under venue-templates/assets/journals retain their original notices. This distribution also includes the [complete, unmodified CTAN package](vendor/venue-templates/assets/elsarticle.zip) with its manifest and documentation. The six files match the corresponding archive members byte for byte. [CTAN source](https://ctan.org/pkg/elsarticle) · [LaTeX Project Public License 1.3 or later](https://www.latex-project.org/lppl/).

Archive SHA-256: `f25a3e1b006e0f86abb091a02f3afa7c6d60491665c7aa89f70cc5609e14d9dc`.

Instructions and examples referencing third-party services do not supply credentials, data rights or subscriptions.

## Paper Orchestra · architectural reference

Source: [google-research/paper-orchestra](https://github.com/google-research/paper-orchestra), source tree `4e3c0c0a9a8407653d751ca9f44e77dd7498e01b`, Apache-2.0. The V5 design draws on its staged manuscript production, iterative draft evaluation and reference-set metrics. The new Einstein implementation is original LeStark code; no upstream executable, prompt, template, dataset, generated-code execution, API client or file is redistributed. The upstream license applies to upstream code, not to independently implemented functionality. See [integration decisions](agents/einstein/docs/v5-project.md).
