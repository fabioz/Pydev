"""Unit tests for prepare_tests.py, run_build.py, and run_tests.py (TDD)."""

from __future__ import print_function

import importlib
import os
import sys
import tempfile
import unittest
from unittest import mock


HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


class RunBuildScriptTests(unittest.TestCase):
    def test_run_build_invokes_mvn_install_skip_tests(self):
        run_build = importlib.import_module("run_build")
        bootstrap = importlib.import_module("bootstrap_env")

        with tempfile.TemporaryDirectory() as worktree:
            calls = []

            def fake_run(cmd, cwd=None, env=None):
                calls.append({"cmd": list(cmd), "cwd": cwd, "env": env})

            with mock.patch.object(bootstrap, "find_java_home", return_value="/jdk"), mock.patch.object(
                bootstrap, "find_maven", return_value="/maven/bin/mvn"
            ), mock.patch.object(
                bootstrap, "maven_command", side_effect=lambda p: [p]
            ), mock.patch.object(
                bootstrap,
                "maven_env",
                return_value={"JAVA_HOME": "/jdk", "PYDEV_TEST_PLATFORM": "beolis"},
            ), mock.patch.object(bootstrap, "run", side_effect=fake_run):
                run_build.main(["run_build.py", worktree])

            self.assertEqual(len(calls), 1)
            self.assertEqual(
                calls[0]["cmd"],
                ["/maven/bin/mvn", "install", "-DskipTests=true", "--batch-mode"],
            )
            self.assertEqual(calls[0]["cwd"], os.path.abspath(worktree))
            self.assertEqual(calls[0]["env"]["PYDEV_TEST_PLATFORM"], "beolis")


class PrepareTestsScriptTests(unittest.TestCase):
    def test_prepare_runs_mvn_install_then_add_tests(self):
        prepare = importlib.import_module("prepare_tests")
        bootstrap = importlib.import_module("bootstrap_env")

        with tempfile.TemporaryDirectory() as worktree:
            add_tests = os.path.join(
                worktree, "builders", "org.python.pydev.build", "add_tests_to_plugins.py"
            )
            os.makedirs(os.path.dirname(add_tests))
            open(add_tests, "w").close()

            calls = []

            def fake_run(cmd, cwd=None, env=None):
                calls.append({"cmd": list(cmd), "cwd": cwd, "env": env})

            with mock.patch.object(bootstrap, "find_java_home", return_value="/jdk"), mock.patch.object(
                bootstrap, "find_maven", return_value="/maven/bin/mvn"
            ), mock.patch.object(
                bootstrap, "venv_python", return_value="/venv/bin/python3"
            ), mock.patch.object(
                bootstrap, "maven_command", side_effect=lambda p: [p]
            ), mock.patch.object(
                bootstrap,
                "maven_env",
                return_value={"JAVA_HOME": "/jdk", "PYDEV_TEST_PLATFORM": "beolis"},
            ), mock.patch.object(bootstrap, "run", side_effect=fake_run), mock.patch(
                "os.path.isfile", side_effect=lambda p: True
            ):
                prepare.main(["prepare_tests.py", worktree])

            self.assertEqual(len(calls), 2)
            self.assertEqual(
                calls[0]["cmd"],
                ["/maven/bin/mvn", "install", "-DskipTests=true", "--batch-mode"],
            )
            self.assertEqual(calls[0]["cwd"], os.path.abspath(worktree))
            self.assertEqual(calls[0]["env"]["PYDEV_TEST_PLATFORM"], "beolis")
            self.assertEqual(calls[1]["cmd"], ["/venv/bin/python3", add_tests])


class RunTestsScriptTests(unittest.TestCase):
    def test_run_tests_invokes_maven_integration_test_with_beolis_platform(self):
        run_tests = importlib.import_module("run_tests")
        bootstrap = importlib.import_module("bootstrap_env")

        with tempfile.TemporaryDirectory() as worktree:
            add_tests = os.path.join(
                worktree, "builders", "org.python.pydev.build", "add_tests_to_plugins.py"
            )
            os.makedirs(os.path.dirname(add_tests))
            open(add_tests, "w").close()

            base_env = {"JAVA_HOME": "/jdk", "PYDEV_TEST_PLATFORM": "beolis"}
            display_env = dict(base_env)
            display_env["DISPLAY"] = ":99.0"
            calls = []

            def fake_run(cmd, cwd=None, env=None):
                calls.append({"cmd": list(cmd), "cwd": cwd, "env": env})

            with mock.patch.object(bootstrap, "find_java_home", return_value="/jdk"), mock.patch.object(
                bootstrap, "find_maven", return_value="/maven/bin/mvn"
            ), mock.patch.object(
                bootstrap, "venv_python", return_value="/venv/bin/python3"
            ), mock.patch.object(
                bootstrap, "maven_command", side_effect=lambda p: [p]
            ), mock.patch.object(
                bootstrap,
                "maven_env",
                return_value=base_env,
            ), mock.patch.object(
                bootstrap,
                "ensure_virtual_display",
                side_effect=lambda env: display_env,
            ) as display_mock, mock.patch.object(bootstrap, "run", side_effect=fake_run), mock.patch(
                "os.path.isfile", side_effect=lambda p: True
            ):
                run_tests.main(["run_tests.py", worktree])

            display_mock.assert_called_once_with(base_env)
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0]["cmd"], ["/venv/bin/python3", add_tests])
            self.assertEqual(calls[0]["cwd"], os.path.abspath(worktree))
            self.assertEqual(
                calls[1]["cmd"],
                ["/maven/bin/mvn", "integration-test", "--batch-mode"],
            )
            self.assertEqual(calls[1]["cwd"], os.path.abspath(worktree))
            self.assertEqual(calls[1]["env"].get("PYDEV_TEST_PLATFORM"), "beolis")
            self.assertEqual(calls[1]["env"].get("DISPLAY"), ":99.0")


if __name__ == "__main__":
    unittest.main()
