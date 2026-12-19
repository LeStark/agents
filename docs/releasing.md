# Building Einstein

Run with CPython 3.12 at the root of a clean checkout.

```sh
python tools/catalog.py
python tools/einstein.py
python -m unittest discover -s tests -v
python tools/build.py
python tools/smoke.py
```

The first four steps work offline using the standard library. The last step checks the expected installer digest, creates a disposable home, downloads scientific packages in a virtual environment and checks a simulated review. It needs no Codex login or model call. Allow for the cost of downloading the wheels.

## Reviewing changes

- Review the source diff and preserve the original upstream notices. For a changed resource, update only the corresponding hash in `agents/einstein/sources.lock.json` after reviewing the packaged bytes. Shared code affects three packaged files. Check installer compatibility with the previous coordinator, profiles and skill contents before introducing changes.
- The packaging allowlist is the inventory. BZIP2, fixed timestamps, sorted paths and LF line endings make the installer independent of checkout paths. The separate CTAN archive remains byte-identical. Output goes to `dist/`.
- Direct dependencies are pinned. The installer selects PyMuPDF 1.28.2 on Intel macOS because the 2.2 release has no matching wheel. CI runs the full installation on an Intel Mac, Windows and Linux. Transitive packages are resolved on installation and written to the virtual environment's `versiones.txt`. Installer reproducibility does not imply a network-independent Python environment.
- For a new version, revise the manifest, release name, installer compatibility, workflow gates and both guides in one reviewed change. Rebuild twice, review the installer diff, then update the expected checksum. Never move an existing release tag.
- Releases are manual. A merge does not publish artifacts. A maintainer may choose Agent checks → Run workflow on main with the publish input explicitly enabled after reviewing the version and all checks. The job verifies digests and refuses to overwrite existing tags. Do not publish a candidate on behalf of a user who only requested implementation.
- For 5.0.0, compare the generated installer and SHA256SUMS with the repository checksum. Run --demo-articulo and --revertir in an isolated profile. Verify previous V3 and V4 distributions and the template preview separately. The example is fictional. Keep all real assessments private.

## Scope of the checks

CI verifies the catalog, resource inventory, reviewer controls, package build, installation and local demonstration on three platforms. The article smoke test produces Word without LibreOffice. PDF rendering and visual inspection need a local office installation. Neither CI nor a simulated decision establishes scientific validity or journal acceptance.
