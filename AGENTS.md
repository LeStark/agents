# Repository conventions

- Keep agents independently versioned. Use the manifest and regenerate catalog.json with python tools/catalog.py --write.
- Edit shared report code under src/evidence. Do not hand-edit generated installers.
- Review changes to source inventories and upstream notices. Keep private data, secrets and local profiles out of commits.
- Use isolated profiles and fictional inputs for tests. Avoid paid model calls and real institutional accounts.
- Run python tools/catalog.py and python -m unittest discover -s tests -v before proposing changes. See docs/releasing.md for release checks.
- Publishing requires a maintainer-approved version. Never silently replace an existing tag or distribution.
