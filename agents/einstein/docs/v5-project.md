# Lestark Einstein V5 — Autonomous Scientific Manuscript Engine

## Scope and decisions

Add a local, resumable manuscript workflow to the existing Codex coordinator, not a new model service. Einstein V4 remains the source of evidence, editorial controls and DOCX/PDF rendering. Paper Orchestra is an architectural reference, not a dependency. Do not silently replace a release or publish manuscripts. Keep evidence and reviewer records out of Git. Every model-generated artifact comes from actual authorized Codex work; local programs do not simulate reviewers.

## Sprint backlog and acceptance

| Sprint | Development | Evaluation / acceptance |
| --- | --- | --- |
| 1 — Durable engine | Persistent stage state, immutable revision, verified artifact hashes, bounded retries and resume. | Interrupted stage can resume; tampered inputs and out-of-order transitions rejected; prior artifacts retained. |
| 2 — Grounded outline and drafting | Map questions and sections to result IDs, localizers and limitations; produce native writer contract and compile supplied prose. | Missing evidence, unknown IDs, incomplete draft and changed revision fail closed. |
| 3 — Refinement | Versioned candidate history, current review records, explicit objection handling, rollback. | Reject regression in evidence, quantities or review domains; preserve last accepted candidate. |
| 4 — Quality evaluation | Citation-set metrics, blinded candidate comparison, independent reviews and editorial validation. | Explicit reference set and evaluator provenance; no claim of exhaustive search or human peer review. |
| 5 — Export | Reuse existing Word/PDF renderer; optional safe LaTeX source and evidence-based figures. | Local artifact verification; no execution of generated code, no silent overwrite, no external model API. |

## Delivery gates

- Code review by evaluator separate from the development of each module.
- Synthetic end-to-end project; injected failures and resume; adversarial evidence and review fixtures. No confidential or live research in tests.
- Full repository tests, packaging inventory and deterministic installer; clean offline install, V4 upgrade and rollback.
- Windows/macOS/Linux CI remains required. PDF conversion depends on local LibreOffice, and typesetting LaTeX is intentionally outside automatic execution.
- Real scientific evaluation: compare V4 against V5 with a frozen, authorized matrix (e.g. anaerobic digestion or strawberry literature); blind the manuscripts, assess evidence and six rubric domains; log review provenance. No real corpus is bundled, and synthetic tests cannot substantiate scientific quality.
- PR review and explicit approval precede merge or release.

## Candidate verification record

Implementation team: five scoped development workstreams (one per sprint), plus two independent evaluation workstreams (integration and distribution). The final candidate passes 99 local automated tests, including synthetic E2E, actual local DOCX/PDF and LaTeX source/SVG export, failed stage retry, rejected refinement, blind comparison, integrity checks, deterministic build, and an isolated installed mixed-layout E2E. The published V4 source rebuilt to its published checksum; an actual offline V4-to-V5 installation and V5-to-V4 rollback were also verified in a disposable user profile. No model API or real research data was used. Windows/macOS/Linux CI and comparative quality assessment on authorized real evidence remain separate gates.
