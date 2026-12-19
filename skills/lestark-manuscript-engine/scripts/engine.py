"""Persistent local manuscript checkpoints. Codex supplies scientific artifacts.

No calls to models or external services, no execution of generated code.
Project data is local and content-addressed; hashes detect accidental change,
not deliberate forgery by a writer with access to the project.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sys
import tempfile

STAGES = ("plan", "draft", "review", "refine", "validate", "export")
VERSION = 1


class EngineError(ValueError):
    """A rejected state transition or integrity check."""


def require(condition, message):
    if not condition:
        raise EngineError(message)


def digest(value):
    """Same canonical JSON hash as the V4 evidence and editorial tools."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False).encode()).hexdigest()


def file_digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _json_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _bad_constant(value):
    raise EngineError(f"Non-finite JSON number: {value}")


def read_json(path):
    path = Path(path)
    require(path.is_file() and not path.is_symlink(),
            f"Expected an ordinary JSON file: {path}")
    result = json.loads(path.read_text("utf-8-sig"), object_pairs_hook=_json_object,
                        parse_constant=_bad_constant)
    require(isinstance(result, dict), f"Expected a JSON object: {path}")
    return result


def _timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")



def _runtime_paths():
    # Isolated Python (-I) omits the script directory from sys.path.
    target = Path(__file__).absolute().with_name("runtime_paths.py")
    if any(p.is_symlink() or getattr(p, "is_junction", lambda: False)()
           for p in (target, target.parent, target.parents[1], target.parents[2])):
        raise ValueError("Linked runtime helper is not trusted.")
    spec = importlib.util.spec_from_file_location("_einstein_runtime_paths", target)
    if spec is None or spec.loader is None:
        raise ValueError("Missing manuscript-engine runtime helper.")
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    return helper


def _module(skill, script, name):
    return _runtime_paths().load(__file__, skill, script, "_einstein_" + name)


def _mapa():
    return _module("lestark-scientific-storytelling", "mapa.py", "mapa")


def _planning():
    return _module("lestark-manuscript-engine", "planning.py", "planning")


def _dictamen():
    return _module("lestark-journal-editor", "dictamen.py", "dictamen")


def _refinement():
    return _module("lestark-manuscript-engine", "refinement.py", "refinement")


def _evaluation():
    return _module("lestark-manuscript-engine", "evaluation.py", "evaluation")


def _export():
    return _module("lestark-manuscript-engine", "export.py", "export")


def _root(project):
    root = Path(project).absolute()
    require(root.is_dir() and not root.is_symlink(), "Invalid project directory")
    return root


def _child(root, relative):
    rel = PurePosixPath(relative)
    require(isinstance(relative, str) and relative == rel.as_posix()
            and not rel.is_absolute() and rel.parts
            and all(part not in (".", "..") and ":" not in part and "\\" not in part
                    for part in rel.parts), "Unsafe checkpoint path")
    path = root
    for part in rel.parts:
        path /= part
        require(not path.is_symlink(), f"Symbolic link forbidden: {path}")
    return path


def _sync_dir(path):
    # Directory fsync is unavailable on Windows; os.replace remains atomic.
    if os.name != "nt":
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _atomic_json(path, data):
    path = Path(path)
    require(not path.is_symlink(), f"Symbolic link forbidden: {path}")
    raw = (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True,
                      allow_nan=False) + "\n").encode()
    fd, temp_path = tempfile.mkstemp(prefix=".pending-", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
        _sync_dir(path.parent)
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


@contextmanager
def _lock(root):
    """Cross-platform process lock; an abrupt process death releases the lock."""
    lock_path = _child(root, ".lock")
    if lock_path.exists():
        require(lock_path.is_file(), "Lock is not an ordinary file")
    with lock_path.open("a+b") as handle:
        if handle.seek(0, os.SEEK_END) == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise EngineError("Project is currently locked") from exc
        else:
            import fcntl
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise EngineError("Project is currently locked") from exc
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _approved(revision, supplied=None):
    mapping = _mapa().build(revision)
    if supplied is None:
        planned = {rid for section in mapping["apartados"] for rid in section["ids"]}
        ids = sorted({mapping["resultados"][rid]["publicacion"] for rid in planned})
        supplied = {"revision_sha256": digest(revision), "ids": ids, "required_ids": []}
    require(isinstance(supplied, dict)
            and supplied.get("revision_sha256") == digest(revision),
            "Approved references belong to a different evidence snapshot")
    ids = supplied.get("ids")
    mandatory = supplied.get("required_ids", [])
    for values in (ids, mandatory):
        require(isinstance(values, list)
                and all(isinstance(v, str) and v for v in values)
                and len(values) == len(set(values)), "Invalid approved bibliography IDs")
    require(bool(ids) and set(ids) <= set(revision["fuentes"])
            and set(mandatory) <= set(ids), "Invalid approved bibliography scope")
    return supplied


def initialize(project, revision_path, max_attempts=3, approved_reference_path=None):
    """Create a new project without overwriting an existing project or source."""
    require(type(max_attempts) is int and 1 <= max_attempts <= 10,
            "max_attempts must be an integer from 1 to 10")
    revision = read_json(revision_path)
    approved = _approved(revision, read_json(approved_reference_path)
                         if approved_reference_path is not None else None)
    path = Path(project).absolute()
    require(not path.exists() and not path.is_symlink(), "Project already exists")
    path.mkdir(mode=0o700)
    (path / "checkpoints").mkdir()
    _atomic_json(path / "revision.json", revision)
    _atomic_json(path / "approved_references.json", approved)
    manifest = {
        "version": VERSION,
        "revision_sha256": digest(revision),
        "revision_file_sha256": file_digest(path / "revision.json"),
        "approved_references_sha256": digest(approved),
        "approved_references_file_sha256": file_digest(path / "approved_references.json"),
        "simulado": bool(revision.get("simulado")),
        "max_attempts": max_attempts,
        "created_at": _timestamp(),
        "stages": {stage: {"status": "pending", "attempts": 0, "history": []}
                   for stage in STAGES},
    }
    _atomic_json(path / "manifest.json", manifest)
    return manifest


def _valid_manifest(manifest):
    require(manifest.get("version") == VERSION, "Unsupported project manifest")
    limit = manifest.get("max_attempts")
    require(type(limit) is int and 1 <= limit <= 10, "Invalid attempt limit")
    stages = manifest.get("stages")
    require(isinstance(stages, dict) and set(stages) == set(STAGES),
            "Missing or unknown stage")
    seen_unfinished = False
    for name in STAGES:
        stage = stages[name]
        require(isinstance(stage, dict), "Invalid stage status")
        state, attempts = stage.get("status"), stage.get("attempts")
        require(state in ("pending", "running", "failed", "complete")
                and type(attempts) is int and 0 <= attempts <= limit
                and isinstance(stage.get("history"), list)
                and ((attempts == 0) == (state == "pending")), "Invalid stage state or attempts")
        require((state == "complete") == ("artifact" in stage),
                "Invalid checkpoint record")
        if seen_unfinished:
            require(state == "pending" and attempts == 0,
                    "Stages have been completed out of order")
        if state != "complete":
            seen_unfinished = True


def _reviews(revision, article, bundle):
    """Check reviewer identity/role/content binding and run the V4 audit."""
    require(isinstance(bundle, dict), "Missing review bundle")
    reviewers = {}
    issue_ids = set()
    for role in ("metodo", "estilo"):
        record = bundle.get(role)
        require(isinstance(record, dict) and record.get("rol") == role
                and record.get("manuscrito_sha256") == digest(article)
                and isinstance(record.get("evaluador"), str) and record["evaluador"].strip()
                and isinstance(record.get("conclusion"), str) and record["conclusion"].strip()
                and record.get("modo") in ("subagente", "secuencial", "humano")
                and isinstance(record.get("objeciones"), list),
                f"Malformed or stale {role} review")
        for issue in record["objeciones"]:
            require(isinstance(issue, dict)
                    and all(isinstance(issue.get(key), str) and issue[key].strip()
                            for key in ("id", "ubicacion", "evidencia", "correccion"))
                    and issue.get("gravedad") in ("mayor", "menor")
                    and issue["id"] not in issue_ids, "Malformed or duplicate objection")
            issue_ids.add(issue["id"])
        _evaluation()._rubric(record)
        reviewers[role] = record
    responses = bundle.get("decisiones", [])
    require(isinstance(responses, list), "Expected a list of editorial decisions")
    for response in responses:
        require(isinstance(response, dict) and response.get("id") in issue_ids
                and response.get("manuscrito_sha256") == digest(article),
                "Malformed or stale editorial decision")
    return _dictamen().assess(revision, article, reviewers, responses=responses)


def _validate_stage(name, artifact, revision, earlier, path, approved):
    if name == "plan":
        _planning().validate_plan(revision, artifact)
    elif name == "draft":
        _planning().validate_article(revision, earlier["plan"], artifact)
    elif name == "review":
        # Review may discover scientific blockers; successful review != accepted article.
        _reviews(revision, earlier["draft"], artifact)
    elif name == "refine":
        manuscript, bundle = artifact.get("manuscript"), artifact.get("review_bundle")
        require(isinstance(manuscript, dict) and isinstance(bundle, dict),
                "Refinement requires a manuscript and review_bundle")
        _planning().validate_article(revision, earlier["plan"], manuscript)
        result = _reviews(revision, manuscript, bundle)
        require(not result["bloqueos"], "Refined manuscript contains editorial blockers")
        if "history" in artifact:
            accepted = _refinement().verify_history(
                artifact["history"], revision, earlier["draft"], earlier["review"])
            require(accepted["manuscript"] == manuscript and accepted["review_bundle"] == bundle,
                    "Refinement artifact is not the accepted history head")
        if digest(manuscript) == digest(earlier["draft"]):
            require(bundle == earlier["review"],
                    "Unchanged manuscript must preserve the original review bundle")
            require(not any(not issue["resuelta"] for issue in result["objeciones"])
                    and not (set(result["pendientes"]) -
                             ({"Simulación. No usar como evidencia real."}
                              if revision.get("simulado") else set()))
                    and all(all(score > 0 for score in bundle[role]["puntuaciones"].values())
                            for role in ("metodo", "estilo")),
                    "Unchanged manuscript still needs editorial or methodological correction")
        else:
            require("history" in artifact, "Changed manuscript requires verified refinement history")
        require(all(all(score > 0 for score in bundle[role]["puntuaciones"].values())
                    for role in ("metodo", "estilo")),
                "Refined manuscript has an unresolved zero rubric domain")
        citations = _evaluation().citation_metrics(revision, manuscript, approved)
        require(not citations["outside_approved"] and not citations["missing_required"],
                "Refined manuscript fails the frozen bibliography scope")
    elif name == "validate":
        final = earlier["refine"]
        inputs = artifact.get("inputs")
        require(isinstance(inputs, dict) and "approved_reference_set" in inputs,
                "Validation must preserve its recomputable inputs")
        require(inputs["approved_reference_set"] == approved,
                "Validation bibliography differs from the frozen approved reference set")
        bundle = final["review_bundle"]
        computed = _evaluation().validate(
            revision, final["manuscript"],
            {"metodo": bundle["metodo"], "estilo": bundle["estilo"]},
            inputs["approved_reference_set"], responses=bundle.get("decisiones", []),
            comparison=inputs.get("comparison"), baseline=earlier["draft"])
        require(computed == artifact and computed["status"] == "pass",
                "Validation is blocked or does not match the computed audit")
    elif name == "export":
        result = _export().verify_bundle(path.parent, earlier["refine"]["manuscript"],
                                         earlier["validate"], revision=revision)
        require(result == artifact, "Export manifest does not match verified files")
    else:
        raise EngineError("Unknown stage")


def _load(root):
    revision_path = _child(root, "revision.json")
    revision = read_json(revision_path)
    manifest = read_json(_child(root, "manifest.json"))
    _valid_manifest(manifest)
    require(digest(revision) == manifest.get("revision_sha256")
            and file_digest(revision_path) == manifest.get("revision_file_sha256")
            and bool(revision.get("simulado")) == manifest.get("simulado"),
            "Frozen evidence does not match the original snapshot")
    approved_path = _child(root, "approved_references.json")
    approved = _approved(revision, read_json(approved_path))
    require(digest(approved) == manifest.get("approved_references_sha256")
            and file_digest(approved_path) == manifest.get("approved_references_file_sha256"),
            "Frozen approved reference set does not match the original snapshot")
    require(_child(root, "checkpoints").is_dir(), "Missing checkpoint directory")
    earlier = {}
    for name in STAGES:
        stage = manifest["stages"][name]
        if stage["status"] != "complete":
            break
        record = stage["artifact"]
        expected = _checkpoint_name(name, stage["attempts"])
        require(record.get("path") == expected, "Unexpected checkpoint path")
        path = _child(root, record["path"])
        artifact = read_json(path)
        require(file_digest(path) == record.get("sha256")
                and digest(artifact) == record.get("content_sha256"),
                f"Modified stage artifact: {name}")
        _validate_stage(name, artifact, revision, earlier, path, approved)
        earlier[name] = artifact
    return manifest, revision, earlier, approved


def _checkpoint_name(stage, attempt):
    return f"checkpoints/{stage}-{attempt}/" + ("export.json" if stage == "export" else "artifact.json")


def _transition(manifest, name, expected, next_status):
    require(name in STAGES, f"Unknown stage: {name}")
    stages = manifest["stages"]
    require(all(stages[n]["status"] == "complete" for n in STAGES[:STAGES.index(name)]),
            "Previous stages must be completed first")
    stage = stages[name]
    require(stage["status"] in expected, f"Cannot transition {name} from {stage['status']} to {next_status}")
    return stage


def _event(stage, event, **data):
    stage["history"].append({"event": event, "at": _timestamp(), **data})


def _save(root, manifest):
    _atomic_json(_child(root, "manifest.json"), manifest)
    return manifest


def status(project):
    root = _root(project)
    with _lock(root):
        manifest, _, _, _ = _load(root)
        return manifest


def verify(project):
    return status(project)


def begin(project, name):
    root = _root(project)
    with _lock(root):
        manifest, _, _, _ = _load(root)
        stage = _transition(manifest, name, {"pending"}, "running")
        require(stage["attempts"] < manifest["max_attempts"], "Attempt limit reached")
        stage["attempts"] += 1
        stage["status"] = "running"
        _event(stage, "begin", attempt=stage["attempts"])
        return _save(root, manifest)


def fail(project, name, reason):
    root = _root(project)
    require(isinstance(reason, str) and reason.strip(), "Failure reason required")
    with _lock(root):
        manifest, _, _, _ = _load(root)
        stage = _transition(manifest, name, {"running"}, "failed")
        stage["status"] = "failed"
        _event(stage, "failed", attempt=stage["attempts"], reason=reason)
        return _save(root, manifest)


def retry(project, name):
    """Resume failed or interrupted work without discarding prior artifacts."""
    root = _root(project)
    with _lock(root):
        manifest, _, _, _ = _load(root)
        stage = _transition(manifest, name, {"failed", "running"}, "running")
        require(stage["attempts"] < manifest["max_attempts"], "Attempt limit reached")
        stage["attempts"] += 1
        stage["status"] = "running"
        _event(stage, "retry", attempt=stage["attempts"])
        return _save(root, manifest)


def complete(project, name, artifact_path):
    source = Path(artifact_path).absolute()
    root = _root(project)
    with _lock(root):
        manifest, revision, earlier, approved = _load(root)
        stage = _transition(manifest, name, {"running"}, "complete")
        artifact = read_json(source)
        _validate_stage(name, artifact, revision, earlier, source, approved)
        relative = _checkpoint_name(name, stage["attempts"])
        target = _child(root, relative)
        # If a process died after copying, retry uses a new directory. No overwrite.
        require(not target.parent.exists(), "Checkpoint already exists; retry to preserve it")
        scratch = Path(tempfile.mkdtemp(prefix=".pending-", dir=target.parent.parent))
        try:
            if name == "export":
                # verify_bundle checks every entry. Still disallow unsafe paths here.
                for entry in artifact["files"]:
                    rel = entry["path"]
                    original = _child(source.parent, rel)
                    copied = _child(scratch, rel)
                    require(original.is_file(), "Missing exported file")
                    copied.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(original, copied)
            staged_path = scratch / target.name
            _atomic_json(staged_path, artifact)
            _validate_stage(name, artifact, revision, earlier, staged_path, approved)
            os.rename(scratch, target.parent)
            _sync_dir(target.parent.parent)
        finally:
            if scratch.exists():
                shutil.rmtree(scratch)
        stage["artifact"] = {
            "path": relative,
            "sha256": file_digest(target),
            "content_sha256": digest(artifact),
        }
        stage["status"] = "complete"
        _event(stage, "complete", attempt=stage["attempts"])
        return _save(root, manifest)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init")
    init.add_argument("project", type=Path)
    init.add_argument("revision", type=Path)
    init.add_argument("--max-attempts", type=int, default=3)
    init.add_argument("--approved-references", type=Path)
    for name in ("status", "verify", "begin", "complete", "fail", "retry"):
        action = commands.add_parser(name)
        action.add_argument("project", type=Path)
        if name in ("begin", "complete", "fail", "retry"):
            action.add_argument("stage", choices=STAGES)
        if name == "complete":
            action.add_argument("artifact", type=Path)
        if name == "fail":
            action.add_argument("reason")
    args = parser.parse_args(argv)
    try:
        functions = {"status": status, "verify": verify, "begin": begin,
                     "complete": complete, "fail": fail, "retry": retry}
        if args.command == "init":
            result = initialize(args.project, args.revision, args.max_attempts,
                                args.approved_references)
        else:
            data = [args.project]
            if hasattr(args, "stage"):
                data += [args.stage]
            if hasattr(args, "artifact"):
                data += [args.artifact]
            if hasattr(args, "reason"):
                data += [args.reason]
            result = functions[args.command](*data)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
