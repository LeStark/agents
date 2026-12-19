"""Resolve Einstein helpers across source and installed skill layouts.

The installer preserves pre-existing skills in CODEX_HOME/skills and places new
skills under ~/.agents/skills. A source checkout never searches either installed
root. A missing installed sibling can fall back only to the other known root.
"""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import re
import sys

_SAFE_NAME = re.compile(r"[a-zA-Z0-9_-]+\Z")


def linked(path):
    return path.is_symlink() or bool(getattr(path, "is_junction", lambda: False)())


def check_path(root, path):
    """Reject redirects along managed path components without following them."""
    if not path.is_relative_to(root):
        raise ValueError("Skill helper outside the managed root.")
    for component in (path, *path.parents):
        if component.is_relative_to(root) and linked(component):
            raise ValueError(f"Linked skill path is not trusted: {component}")


def _installed_roots():
    codex = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().absolute()
    user = (Path.home() / ".agents" / "skills").absolute()
    # Deduplication covers a CODEX_HOME explicitly set to the user agent root.
    return dict.fromkeys((user, codex / "skills"))


def _managed_root(root):
    for installed in _installed_roots():
        if root == installed:
            # Installer treats CODEX_HOME itself as a managed directory; user
            # skill root starts at ~/.agents/skills.
            codex = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().absolute()
            return codex if root == codex / "skills" else root
    return root


def resolve(caller, skill, script):
    """Resolve a fixed packaged helper; no arbitrary paths or cwd imports."""
    if (not isinstance(skill, str) or not _SAFE_NAME.fullmatch(skill)
            or not isinstance(script, str) or not script.endswith(".py")
            or not _SAFE_NAME.fullmatch(script[:-3])):
        raise ValueError("Unsafe skill or helper name.")
    caller = Path(caller).absolute()
    if caller.parent.name != "scripts" or caller.parents[1].name != "lestark-manuscript-engine":
        raise ValueError("Unknown manuscript-engine runtime layout.")
    root = caller.parents[2]
    check_path(_managed_root(root), caller)
    roots = list(_installed_roots())
    # A checkout may be named arbitrarily, but only sibling skills may load.
    candidates = [root] + ([r for r in roots if r != root] if root in roots else [])
    for candidate in candidates:
        skill_root = candidate / skill
        managed = _managed_root(candidate)
        check_path(managed, skill_root)
        if not skill_root.exists():
            continue
        if not skill_root.is_dir():
            raise ValueError(f"Invalid installed skill directory: {skill_root}")
        target = skill_root / "scripts" / script
        check_path(managed, target)
        # A partially installed sibling is not silently replaced by a different version.
        if not target.is_file():
            raise ValueError(f"Incomplete skill installation: {target}")
        return target
    raise ValueError(f"Missing Einstein helper: {skill}/scripts/{script}")


def load(caller, skill, script, module_name):
    target = resolve(caller, skill, script)
    spec = importlib.util.spec_from_file_location(module_name, target)
    if spec is None or spec.loader is None:
        raise ValueError(f"Cannot import Einstein helper: {target}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module
