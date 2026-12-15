# Contributing an agent

1. Create a branch. Copy [the manifest template](templates/agent.example.json) to `agents/<id>/agent.json`. Use a stable lowercase slug and a semantic version.
2. Add the coordinator and specialist TOMLs under `agents/<id>/codex/`. Each name must be unique across the catalog. Describe delegation limits, permitted tools, estimated cost drivers and the single-agent fallback.
3. Add reusable first-party skills under `skills/<name>/` and declare any upstream copies under `vendor/` with their license, source revision and modifications. Do not commit a home directory or live credentials.
4. Add English and Spanish usage notes, an offline example with fictional data, a smoke test and migration instructions. Explain what gets sent to any external service.
5. From the repository root, run:

```sh
python tools/catalog.py --write
python tools/catalog.py
python -m unittest discover -s tests -v
```

Open a PR describing what changed, how to reproduce it, and any compatibility impact. A release tag uses `<id>-v<version>`. Version each agent independently. Never replace a published asset silently.
