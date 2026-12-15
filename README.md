# LeStark Agents

Specialized agents for repeatable work in Codex. Install an agent independently and inspect its coordinator, skills and examples before running it.

[Español](README.es.md) · [Machine-readable catalog](catalog.json) · [Architecture](docs/architecture.md) · [Contribute](CONTRIBUTING.md)

## Agent catalog

| Agent | Runtime | Expertise | Version |
| --- | --- | --- | --- |
| [Lestark Einstein](agents/einstein/) | Codex | Literature reviews, evidence mapping, scientific reports | 3.0.0 |

### Lestark Einstein

**[Download the Codex installer](https://github.com/LeStark/agents/releases/download/einstein-v3.0.0/Instalar-Lestark-Einstein-V3.py)** · [SHA-256](https://github.com/LeStark/agents/releases/download/einstein-v3.0.0/SHA256SUMS) · [Setup](agents/einstein/README.md)

```sh
python Instalar-Lestark-Einstein-V3.py
python Instalar-Lestark-Einstein-V3.py --comprobar
```

Use 64-bit Python 3.12. The first full install downloads scientific libraries.

**1 coordinator · 8 specialist profiles · 15 skills.** Start from a research question, keep different reports of the same study linked, and follow a finding back to its source. The local reporting tools produce editable documents and an interactive evidence explorer. All demonstration records are fictional.

> Use Lestark Einstein to review evidence on reading comprehension in print and on screen. Delegate independent checks where helpful. Separate studies from publications and mark claims that could not be verified.

[Profiles](agents/einstein/codex/) · [Original skills](skills/) · [Version history](agents/einstein/docs/CHANGELOG.md)

## Trust and reuse

Review the [security guidance](SECURITY.md). The [MIT license](LICENSE) covers LeStark code. Third-party material retains its [own terms and notices](THIRD_PARTY.md).
