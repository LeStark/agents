"""Persistent stage engine checks using fictional evidence and authored test prose."""
import copy
import importlib.util
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/lestark-manuscript-engine/scripts/engine.py"
SPEC = importlib.util.spec_from_file_location("test_engine_module", SCRIPT)
E = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(E)


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.project = self.base / "project"
        self.revision = json.loads((ROOT / "src/evidence/example.json").read_bytes())
        self.revision["tesis"] = "Conclusión ficticia para pruebas."
        self.revision["pendientes"] = 0
        self.source = self.artifact("revision-original.json", self.revision)

    def artifact(self, name, value):
        path = self.base / name
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return path

    def setup_plan(self):
        E.initialize(self.project, self.source, max_attempts=3)
        self.plan = E._planning().build_plan(self.revision)
        E.begin(self.project, "plan")
        E.complete(self.project, "plan", self.artifact("plan.json", self.plan))

    def setup_review(self):
        self.setup_plan()
        writer = {
            "revision_sha256": self.plan["revision_sha256"],
            "plan_sha256": E.digest(self.plan),
            "resumen": "Resumen ficticio.",
            "abstract": "Fictional abstract.",
            "apartados": [{"section_id": s["section_id"], "texto": "Texto ficticio.",
                           "ids": s["evidence_ids"]} for s in self.plan["sections"]],
        }
        self.draft = E._planning().compile_draft(self.revision, self.plan, writer)
        E.begin(self.project, "draft")
        E.complete(self.project, "draft", self.artifact("draft.json", self.draft))
        self.review = {
            role: {"rol": role, "evaluador": "fixture-" + role, "modo": "subagente",
                   "conclusion": "Evaluación ficticia.", "objeciones": [],
                   "manuscrito_sha256": E.digest(self.draft),
                   "puntuaciones": {d: 2 for d in E._evaluation().DOMAINS},
                   "ubicaciones": {d: "Sección de prueba" for d in E._evaluation().DOMAINS}}
            for role in ("metodo", "estilo")
        }
        self.review["decisiones"] = []
        E.begin(self.project, "review")

    def test_init_isolated_source_and_no_overwrite(self):
        E.initialize(self.project, self.source)
        self.assertEqual(E.status(self.project)["revision_sha256"], E.digest(self.revision))
        self.source.write_text("source can change after snapshot")
        self.assertEqual(E.verify(self.project)["stages"]["plan"]["status"], "pending")
        with self.assertRaisesRegex(ValueError, "already exists"):
            E.initialize(self.project, self.project / "revision.json")

    def test_bad_revision_or_duplicate_json_does_not_create_project(self):
        bad = copy.deepcopy(self.revision)
        bad["secciones"][0]["ids"].append("UNKNOWN")
        with self.assertRaises(ValueError):
            E.initialize(self.project, self.artifact("bad.json", bad))
        self.assertFalse(self.project.exists())
        self.source.write_text('{"a": 1, "a": 2}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            E.initialize(self.project, self.source)

    def test_order_retry_after_failure_and_running_interruption(self):
        E.initialize(self.project, self.source, max_attempts=3)
        with self.assertRaisesRegex(ValueError, "Previous stages"):
            E.begin(self.project, "draft")
        E.begin(self.project, "plan")
        E.fail(self.project, "plan", "Synthetic model timeout")
        E.retry(self.project, "plan")
        # Unexpected interruption: a running checkpoint is explicitly retried.
        E.retry(self.project, "plan")
        with self.assertRaisesRegex(ValueError, "Attempt limit"):
            E.retry(self.project, "plan")
        E.complete(self.project, "plan", self.artifact("plan.json", E._planning().build_plan(self.revision)))
        stage = E.verify(self.project)["stages"]["plan"]
        self.assertEqual(stage["attempts"], 3)
        self.assertEqual([event["event"] for event in stage["history"]],
                         ["begin", "failed", "retry", "retry", "complete"])
        with self.assertRaises(ValueError):
            E.begin(self.project, "plan")

    def test_retry_preserves_orphan_checkpoint(self):
        E.initialize(self.project, self.source)
        E.begin(self.project, "plan")
        orphan = self.project / "checkpoints/plan-1"
        orphan.mkdir()
        (orphan / "artifact.json").write_text("orphan")
        plan = self.artifact("plan.json", E._planning().build_plan(self.revision))
        with self.assertRaisesRegex(ValueError, "Checkpoint already exists"):
            E.complete(self.project, "plan", plan)
        E.retry(self.project, "plan")
        E.complete(self.project, "plan", plan)
        self.assertEqual((orphan / "artifact.json").read_text(), "orphan")
        self.assertEqual(E.verify(self.project)["stages"]["plan"]["artifact"]["path"],
                         "checkpoints/plan-2/artifact.json")

    def test_modified_checkpoint_rejected_even_on_status(self):
        self.setup_plan()
        checkpoint = self.project / "checkpoints/plan-1/artifact.json"
        checkpoint.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Modified stage artifact"):
            E.status(self.project)
        with self.assertRaises(ValueError):
            E.begin(self.project, "draft")

    def test_revision_and_approved_snapshots_detect_tamper(self):
        E.initialize(self.project, self.source)
        snapshot = self.project / "approved_references.json"
        approved = E.read_json(snapshot)
        original_bytes = snapshot.read_bytes()
        approved["required_ids"] = [approved["ids"][0]]
        snapshot.write_text(json.dumps(approved), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Frozen approved"):
            E.verify(self.project)
        snapshot.write_bytes(original_bytes)
        (self.project / "revision.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Frozen evidence"):
            E.verify(self.project)

    def test_custom_approved_set_frozen_before_draft(self):
        approved = {"revision_sha256": E.digest(self.revision), "ids": ["P1", "P2"],
                    "required_ids": ["P1"]}
        path = self.artifact("approved.json", approved)
        E.initialize(self.project, self.source, approved_reference_path=path)
        self.assertEqual(E.read_json(self.project / "approved_references.json"), approved)
        self.assertEqual(E.verify(self.project)["approved_references_sha256"], E.digest(approved))

    def test_reject_forged_stage_and_tampered_plan(self):
        E.initialize(self.project, self.source)
        E.begin(self.project, "plan")
        with self.assertRaises(ValueError):
            E.complete(self.project, "plan", self.artifact("forged.json", {"status": "pass"}))
        plan = E._planning().build_plan(self.revision)
        plan["sections"][0]["title"] = "Forged"
        with self.assertRaises(ValueError):
            E.complete(self.project, "plan", self.artifact("invalid.json", plan))
        self.assertEqual(E.verify(self.project)["stages"]["plan"]["status"], "running")

    def test_manifest_traversal_and_stage_order_detected(self):
        self.setup_plan()
        path = self.project / "manifest.json"
        manifest = E.read_json(path)
        original = copy.deepcopy(manifest)
        manifest["stages"]["plan"]["artifact"]["path"] = "../outside.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unexpected checkpoint path"):
            E.verify(self.project)
        original["stages"]["review"]["attempts"] = 1
        original["stages"]["review"]["status"] = "running"
        path.write_text(json.dumps(original), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "out of order"):
            E.verify(self.project)

    def test_symlink_checkpoint_rejected(self):
        self.setup_plan()
        checkpoint = self.project / "checkpoints/plan-1/artifact.json"
        original = checkpoint.read_bytes()
        external = self.base / "outside.json"
        external.write_bytes(original)
        checkpoint.unlink()
        try:
            checkpoint.symlink_to(external)
        except (OSError, NotImplementedError):
            self.skipTest("Symbolic links unavailable on this platform")
        with self.assertRaisesRegex(ValueError, "Symbolic link"):
            E.verify(self.project)

    def test_unchanged_refine_cannot_discard_unresolved_review(self):
        self.setup_review()
        self.review["metodo"]["objeciones"] = [{
            "id": "O1", "ubicacion": "Resumen", "evidencia": "Ficticia.",
            "correccion": "Ajuste pendiente.", "gravedad": "mayor"}]
        E.complete(self.project, "review", self.artifact("review.json", self.review))
        E.begin(self.project, "refine")
        with self.assertRaisesRegex(ValueError, "still needs"):
            E.complete(self.project, "refine", self.artifact(
                "refine.json", {"manuscript": self.draft, "review_bundle": self.review}))

    def test_unchanged_refinement_and_validation_recompute(self):
        self.setup_review()
        E.complete(self.project, "review", self.artifact("review.json", self.review))
        E.begin(self.project, "refine")
        E.complete(self.project, "refine", self.artifact(
            "refine.json", {"manuscript": self.draft, "review_bundle": self.review}))
        E.begin(self.project, "validate")
        approvals = E.read_json(self.project / "approved_references.json")
        result = E._evaluation().validate(
            self.revision, self.draft, {r: self.review[r] for r in ("metodo", "estilo")},
            approvals, responses=[], comparison=None, baseline=self.draft)
        self.assertEqual(result["status"], "pass", result)
        fake = copy.deepcopy(result)
        fake["citations"]["precision"] = 0.123
        with self.assertRaisesRegex(ValueError, "does not match"):
            E.complete(self.project, "validate", self.artifact("forged-validation.json", fake))
        altered = dict(approvals, required_ids=[approvals["ids"][0]])
        changed = E._evaluation().validate(
            self.revision, self.draft, {r: self.review[r] for r in ("metodo", "estilo")},
            altered, responses=[], comparison=None, baseline=self.draft)
        with self.assertRaisesRegex(ValueError, "frozen approved"):
            E.complete(self.project, "validate", self.artifact("changed-validation.json", changed))
        E.complete(self.project, "validate", self.artifact("validation.json", result))
        self.assertEqual(E.verify(self.project)["stages"]["validate"]["status"], "complete")

    def test_changed_refine_requires_replayed_history(self):
        self.setup_review()
        self.review["metodo"]["puntuaciones"]["resumen"] = 1
        E.complete(self.project, "review", self.artifact("review.json", self.review))
        E.begin(self.project, "refine")
        candidate = copy.deepcopy(self.draft)
        candidate["resumen"] = "Resumen ficticio con una conclusión más clara."
        reviews = copy.deepcopy(self.review)
        reviews["metodo"]["puntuaciones"]["resumen"] = 2
        for role in ("metodo", "estilo"):
            reviews[role]["manuscrito_sha256"] = E.digest(candidate)
        candidate_without_history = {"manuscript": candidate, "review_bundle": reviews}
        with self.assertRaisesRegex(ValueError, "requires verified refinement history"):
            E.complete(self.project, "refine", self.artifact("forged-refine.json", candidate_without_history))
        R = E._refinement()
        history = self.base / "refinement"
        R.initialize(history, self.revision, self.draft, self.review)
        proposed = R.propose(history, candidate, reviews)
        self.assertTrue(proposed["accepted"], proposed)
        bundle = R.history_bundle(history)
        fake = copy.deepcopy(bundle)
        fake["history"][-1]["payload"]["result"]["accepted"] = False
        with self.assertRaises(ValueError):
            E.complete(self.project, "refine", self.artifact("tampered-history.json", fake))
        E.complete(self.project, "refine", self.artifact("refinement.json", bundle))
        self.assertEqual(E.verify(self.project)["stages"]["refine"]["status"], "complete")

    def test_mixed_install_resolver_isolated_cli(self):
        home = self.base / "home"
        user = home / ".agents/skills"
        codex = self.base / "custom-codex"
        legacy = codex / "skills"
        installed = user / "lestark-manuscript-engine"
        shutil.copytree(SCRIPT.parents[1], installed,
                        ignore=shutil.ignore_patterns("__pycache__"))
        for slug in ("lestark-scientific-storytelling", "lestark-review-article",
                     "lestark-journal-editor", "lestark-scientific-report"):
            target = legacy / slug
            target.mkdir(parents=True)
            shutil.copytree(ROOT / "skills" / slug / "scripts", target / "scripts",
                            ignore=shutil.ignore_patterns("__pycache__"))
        scripts = installed / "scripts"
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), CODEX_HOME=str(codex))

        def run(script, *args):
            return subprocess.run([sys.executable, "-I", str(scripts / script), *map(str, args)],
                                  cwd=self.base, env=env, capture_output=True, timeout=20)

        result = run("engine.py", "init", self.project, self.source)
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = self.base / "mixed-plan.json"
        result = run("planning.py", "plan", self.source, plan)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(run("engine.py", "begin", self.project, "plan").returncode, 0)
        result = run("engine.py", "complete", self.project, "plan", plan)
        self.assertEqual(result.returncode, 0, result.stderr)
        # These loads are performed under isolated Python as installed tools do.
        code = """
import importlib.util
from pathlib import Path
import sys
folder = Path(sys.argv[1])
for slug in ('evaluation', 'refinement', 'export'):
    path = folder / (slug + '.py')
    spec = importlib.util.spec_from_file_location(slug, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if slug == 'evaluation':
        assert callable(mod._dictamen().assess)
    elif slug == 'refinement':
        assert callable(mod.editor.assess)
    else:
        chosen = mod._runtime_paths().resolve(path, 'lestark-scientific-report', 'articulo.py')
        assert chosen.is_relative_to(Path(sys.argv[2]))
"""
        result = subprocess.run([sys.executable, "-I", "-c", code, str(scripts), str(legacy)],
                                cwd=self.base, env=env, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        # A partially present sibling fails closed, rather than mixing versions.
        (user / "lestark-scientific-storytelling").mkdir()
        result = run("engine.py", "verify", self.project)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"Incomplete skill installation", result.stderr)

    def test_resolver_rejects_source_fallback_and_linked_sibling(self):
        R = E._runtime_paths()
        source = self.base / "source/skills"
        caller = source / "lestark-manuscript-engine/scripts/engine.py"
        caller.parent.mkdir(parents=True)
        caller.touch()
        with self.assertRaisesRegex(ValueError, "Missing Einstein helper"):
            R.resolve(caller, "lestark-journal-editor", "dictamen.py")
        sibling = source / "lestark-journal-editor"
        actual = ROOT / "skills/lestark-journal-editor"
        try:
            sibling.symlink_to(actual, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symbolic links unavailable on this platform")
        with self.assertRaisesRegex(ValueError, "Linked skill path"):
            R.resolve(caller, "lestark-journal-editor", "dictamen.py")

    def test_cli_isolated(self):
        out = subprocess.run([sys.executable, "-I", str(SCRIPT), "init", str(self.project),
                              str(self.source)], capture_output=True, cwd=self.base, timeout=20)
        self.assertEqual(out.returncode, 0, out.stderr)
        out = subprocess.run([sys.executable, "-I", str(SCRIPT), "verify", str(self.project)],
                             capture_output=True, cwd=self.base, timeout=20)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout)["revision_sha256"], E.digest(self.revision))
