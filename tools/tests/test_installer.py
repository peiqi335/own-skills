"""Exercise the standalone installer with toy skills in a separate directory."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools import install


class Installer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="总包 测试 ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "发行 包"
        self.root.mkdir()
        self.project = self.root.parent / "中文 项目"
        self.project.mkdir()
        self.base = self.project / ".agents/skills"
        self.target = self.base / "sample"
        self.script = self.root / "install.py"
        shutil.copyfile(install.__file__, self.script)
        self.bundle("1.0.0")

    def bundle(self, version, doctor=0):
        manifest = {"version": version, "skills": {}}
        (self.root / "VERSION").write_text(version, encoding="utf-8")
        for name in ("sample", "another"):
            files = {}
            for rel, text in {"SKILL.md": f"---\nname: {name}\n---\n",
                              "VERSION": version,
                              "scripts/run.py": f"import sys\nassert sys.argv[1:] == ['doctor']\nsys.exit({doctor})"}.items():
                path = self.root / "skills" / name / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(text.encode())
                files[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
            manifest["skills"][name] = {"version": version, "files": files}
        (self.root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    def invoke(self, *args, ok=True, stdin="", auto=True):
        command = [sys.executable, "-X", "utf8", "-B", self.script, *args]
        if auto:
            command.extend(["--project", self.project, "--skill", "sample"])
        result = subprocess.run(command, cwd=self.project, capture_output=True,
                                encoding="utf-8", input=stdin)
        self.assertEqual(result.returncode, 0 if ok else 1, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout + result.stderr

    def test_install_update_and_rollback(self):
        self.invoke("install")
        self.assertFalse((self.base / "another").exists())
        self.assertFalse((self.base.parent / "own-skills-env").exists())
        self.invoke("install", ok=False)
        self.invoke("doctor")
        self.bundle("1.0.1")
        self.invoke("update")
        local = self.target / "自定义.md"
        local.write_bytes(b"local")
        self.bundle("1.1.0")
        self.assertIn("本地有改动", self.invoke("status"))
        self.invoke("update", ok=False)
        self.assertEqual(local.read_bytes(), b"local")
        self.invoke("update", "--allow-modified")
        self.assertFalse(local.exists())
        self.bundle("1.0.0")
        self.invoke("update", "--allow-modified", ok=False)
        self.invoke("rollback")
        self.assertEqual(local.read_bytes(), b"local")
        self.assertEqual((self.target / "VERSION").read_bytes(), b"1.0.1")
        self.invoke("rollback", "--allow-modified")
        self.assertEqual((self.target / "VERSION").read_bytes(), b"1.0.0")
        self.invoke("rollback", ok=False)
        self.assertTrue(any(self.base.parent.rglob("自定义.md")))

    def test_failed_doctor_and_corrupt_package_preserve_old_version(self):
        self.invoke("install")
        self.bundle("1.0.1", doctor=1)
        self.invoke("update", ok=False)
        self.assertEqual((self.target / "VERSION").read_bytes(), b"1.0.0")
        (self.root / "skills/sample/scripts/run.py").write_bytes(b"")
        self.assertIn("清单不符", self.invoke("update", ok=False))
        self.assertEqual((self.target / "VERSION").read_bytes(), b"1.0.0")

    def test_interactive_and_custom_destination(self):
        self.invoke(auto=False, stdin=f"2\n1\n1\n{self.project}\nn\n")
        self.assertFalse(self.base.exists())
        self.invoke(auto=False, stdin=f"2\n1\n1\n{self.project}\ny\n")
        self.assertEqual(list(self.base.iterdir()), [self.target])
        other = self.project / "自定义"
        self.invoke("install", "--skills-dir", other, "--no-deps", auto=False)
        self.assertEqual({p.name for p in other.iterdir()}, {"sample", "another"})
        self.invoke("install", "--client", "opencode")
        self.assertTrue((self.project / ".opencode/skills/sample/SKILL.md").is_file())

    @unittest.skipIf(os.name == "nt", "Windows directory links may require extra permissions")
    def test_reject_directory_link(self):
        elsewhere = self.project / "other"
        elsewhere.mkdir()
        self.base.parent.symlink_to(elsewhere, target_is_directory=True)
        self.invoke("install", ok=False)
        self.assertFalse(list(elsewhere.iterdir()))

    def test_dependency_environment_and_cleanup(self):
        stage = self.project / "stage/sample"
        stage.mkdir(parents=True)
        (stage / "requirements.txt").write_bytes(b"")
        home = self.project / "own-skills-env"
        with patch.object(install.venv.EnvBuilder, "create"), patch.object(install.subprocess, "run") as run:
            install.prepare(stage, {"version": "1.0.0"}, False)
            ready, = home.glob("sample-*/READY")
            self.assertEqual(ready.read_text(encoding="utf-8").splitlines(), ["sample", "1.0.0"])
            self.assertEqual(run.call_args_list[0].args[0][1:5], ["-m", "pip", "install", "-r"])
            self.assertEqual(run.call_args_list[1].args[0][-1], "doctor")
            run.side_effect = subprocess.CalledProcessError(1, "pip")
            with self.assertRaises(subprocess.CalledProcessError):
                install.prepare(stage, {"version": "1.0.1"}, False)
            self.assertEqual(list(home.iterdir()), [ready.parent])


if __name__ == "__main__":
    unittest.main()
