# LeStark Agents

Specialized agents for repeatable work in Codex. Install an agent independently and inspect its coordinator, skills and examples before running it.

[Español](README.es.md) · [Machine-readable catalog](catalog.json) · [Architecture](docs/architecture.md) · [Contribute](CONTRIBUTING.md)

## Agent catalog

| Agent | Runtime | Expertise | Version |
| --- | --- | --- | --- |
| [Lestark Einstein](agents/einstein/) | Codex | Literature reviews, evidence mapping, scientific reports | 5.1.1 |

### Lestark Einstein 5.1.1 (candidate)

[Setup and rollback](agents/einstein/README.md) · [Published versions](https://github.com/LeStark/agents/releases) · [Expected installer SHA-256](agents/einstein/SHA256SUMS)

**One coordinator, 11 specialist profiles and 22 skills.** Einstein separates reports from journal articles, groups findings by question, compares bilingual abstracts, records objections and renders Word and PDF using a supplied DOCX or built-in styles. AI readings require human review. V5 adds a resumable local manuscript engine; see the [five-sprint project](agents/einstein/docs/v5-project.md) and [engine skill](skills/lestark-manuscript-engine/SKILL.md). A stable V5 release requires separate approval.

~~~sh
python Instalar-Lestark-Einstein-V5.1.1.py --version
python Instalar-Lestark-Einstein-V5.1.1.py
python Instalar-Lestark-Einstein-V5.1.1.py --comprobar
python Instalar-Lestark-Einstein-V5.1.1.py --demo-articulo EinsteinDemo
~~~

> Use Lestark Einstein to review evidence on reading comprehension in print and on screen. Delegate independent checks where helpful. Separate studies from publications and mark claims that could not be verified.

[Profiles](agents/einstein/codex/) · [Original skills](skills/) · [Version history](agents/einstein/docs/CHANGELOG.md)

## Trust and reuse

Review the [security guidance](SECURITY.md). The [MIT license](LICENSE) covers LeStark code. Third-party material retains its [own terms and notices](THIRD_PARTY.md).
