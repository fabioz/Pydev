"""Unit tests for bootstrap_env.py (TDD)."""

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


REQUIRED_SETUP_METHODS = [
    "set_up_python_3_9",
    "set_up_jdk_17",
    "set_up_maven",
    "set_up_python_packages",
    "write_test_dependent_beolis_properties",
    "verify_toolchain",
]


class BootstrapEnvApiTests(unittest.TestCase):
    def setUp(self):
        self.mod = importlib.import_module("bootstrap_env")

    def test_exposes_named_setup_methods(self):
        for name in REQUIRED_SETUP_METHODS:
            self.assertTrue(callable(getattr(self.mod, name, None)), "missing %s" % name)

    def test_versions_match_ci(self):
        self.assertEqual(self.mod.PYTHON_VERSION, "3.9.13")
        self.assertEqual(self.mod.PBS_TAG, "20220528")
        self.assertEqual(self.mod.MAVEN_VERSION, "3.9.5")
        self.assertEqual(self.mod.JDK_MAJOR, "17")
        self.assertEqual(
            self.mod.PIP_PACKAGES,
            ["PyQt5", "cython", "numpy", "django", "zope.interface"],
        )

    def test_as_dir_uses_forward_slashes_and_trailing_separator(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "plugins")
            os.makedirs(path)
            rendered = self.mod.as_dir(path)
            self.assertTrue(rendered.endswith("/"))
            self.assertNotIn("\\", rendered)
            self.assertTrue(rendered.startswith(tmp.replace("\\", "/")[:3]) or "/" in rendered)

    def test_as_file_uses_forward_slashes_without_forcing_trailing_slash(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "bin", "java")
            os.makedirs(os.path.dirname(path))
            open(path, "w").close()
            rendered = self.mod.as_file(path)
            self.assertFalse(rendered.endswith("/"))
            self.assertNotIn("\\", rendered)

    def test_maven_env_sets_platform_java_home_and_path(self):
        with mock.patch.dict(os.environ, {"PATH": "/usr/bin", "PYTHONHOME": "x", "PYTHONPATH": "y"}, clear=False):
            env = self.mod.maven_env("/opt/jdk", "/opt/maven/bin/mvn")
        self.assertEqual(env["JAVA_HOME"], "/opt/jdk")
        self.assertEqual(env["PYDEV_TEST_PLATFORM"], "beolis")
        self.assertIn(os.path.join("/opt/jdk", "bin"), env["PATH"])
        self.assertIn("/opt/maven/bin", env["PATH"])
        self.assertNotIn("PYTHONHOME", env)
        self.assertNotIn("PYTHONPATH", env)

    def test_ensure_virtual_display_reuses_working_display(self):
        with mock.patch.object(self.mod, "is_windows", return_value=False), mock.patch.object(
            self.mod, "display_responds", return_value=True
        ), mock.patch.dict(os.environ, {"DISPLAY": ":1"}, clear=False):
            env = self.mod.ensure_virtual_display({"JAVA_HOME": "/jdk"})
        self.assertEqual(env["DISPLAY"], ":1")
        self.assertEqual(env["JAVA_HOME"], "/jdk")

    def test_ensure_virtual_display_starts_xvfb_when_needed(self):
        with mock.patch.object(self.mod, "is_windows", return_value=False), mock.patch(
            "sys.platform", "linux"
        ), mock.patch.object(self.mod, "display_responds", return_value=False), mock.patch.object(
            self.mod, "start_xvfb", return_value=":99.0"
        ) as start_mock, mock.patch.dict(os.environ, {"DISPLAY": ""}, clear=False):
            env = self.mod.ensure_virtual_display({"PYDEV_TEST_PLATFORM": "beolis"})
        start_mock.assert_called_once_with()
        self.assertEqual(env["DISPLAY"], ":99.0")
        self.assertEqual(env["PYDEV_TEST_PLATFORM"], "beolis")

    def test_maven_launcher_hook_wraps_unix_mvn(self):
        with tempfile.TemporaryDirectory() as tmp:
            beolis = os.path.join(tmp, ".beolis")
            local_bin = os.path.join(tmp, ".local", "bin")
            maven_root = os.path.join(beolis, "pydev-maven", "3.9.5")
            bin_dir = os.path.join(maven_root, "bin")
            os.makedirs(bin_dir)
            mvn = os.path.join(bin_dir, "mvn")
            with open(mvn, "w", encoding="utf-8", newline="\n") as handle:
                handle.write("#!/bin/sh\necho apache-maven\n")
            os.chmod(mvn, 0o755)
            java_home = os.path.join(tmp, "jdk")
            os.makedirs(os.path.join(java_home, "bin"))
            open(os.path.join(java_home, "bin", "java"), "w").close()

            with mock.patch.object(self.mod, "is_windows", return_value=False), mock.patch.object(
                self.mod, "BEOLIS_DIR", beolis
            ), mock.patch.object(
                self.mod, "MAVEN_ENV_SH", os.path.join(beolis, "pydev-maven-env.sh")
            ), mock.patch.object(self.mod, "path_shim_dir", return_value=local_bin):
                self.mod.install_maven_launcher_hook(mvn, java_home)

            original = os.path.join(bin_dir, "mvn.original")
            self.assertTrue(os.path.isfile(original))
            with open(mvn, encoding="utf-8") as handle:
                launcher = handle.read()
            self.assertIn(self.mod.MAVEN_LAUNCHER_MARKER, launcher)
            # Absolute path to mvn.original (symlink-safe for ~/.local/bin shims).
            self.assertIn(original, launcher)
            self.assertNotIn('dirname "$0"', launcher)
            # Beolis may reset the worktree; launcher must re-apply add_tests.
            self.assertIn("add_tests_to_plugins.py", launcher)
            env_sh = os.path.join(beolis, "pydev-maven-env.sh")
            self.assertTrue(os.path.isfile(env_sh))
            with open(env_sh, encoding="utf-8") as handle:
                env_text = handle.read()
            self.assertIn("PYDEV_TEST_PLATFORM=beolis", env_text)
            self.assertIn("Xvfb", env_text)
            self.assertIn(java_home, env_text)
            shim = os.path.join(local_bin, "mvn")
            self.assertTrue(os.path.islink(shim))
            self.assertEqual(os.path.realpath(shim), os.path.realpath(mvn))

            # Idempotent refresh must not nest wrappers.
            with mock.patch.object(self.mod, "is_windows", return_value=False), mock.patch.object(
                self.mod, "BEOLIS_DIR", beolis
            ), mock.patch.object(
                self.mod, "MAVEN_ENV_SH", os.path.join(beolis, "pydev-maven-env.sh")
            ), mock.patch.object(self.mod, "path_shim_dir", return_value=local_bin):
                self.mod.install_maven_launcher_hook(mvn, java_home)
            self.assertFalse(os.path.isfile(os.path.join(bin_dir, "mvn.original.original")))
            with open(original, encoding="utf-8") as handle:
                self.assertIn("apache-maven", handle.read())
            self.assertEqual(os.path.realpath(shim), os.path.realpath(mvn))

    def test_install_path_shim_creates_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "real-mvn")
            with open(target, "w", encoding="utf-8") as handle:
                handle.write("#!/bin/sh\n")
            os.chmod(target, 0o755)
            shim_dir = os.path.join(tmp, "bin")
            with mock.patch.object(self.mod, "is_windows", return_value=False), mock.patch.object(
                self.mod, "path_shim_dir", return_value=shim_dir
            ):
                shim = self.mod.install_path_shim("mvn", target)
            self.assertEqual(shim, os.path.join(shim_dir, "mvn"))
            self.assertTrue(os.path.islink(shim))
            self.assertEqual(os.path.realpath(shim), os.path.realpath(target))

    def test_version_probe_helpers(self):
        self.assertTrue(self.mod.output_has_python_3913("Python 3.9.13\n"))
        self.assertFalse(self.mod.output_has_python_3913("Python 3.9.14\n"))
        self.assertTrue(self.mod.output_has_java_17('openjdk version "17.0.21" 2024-10-15\n'))
        self.assertTrue(self.mod.output_has_maven("Apache Maven 3.9.5 (abc)\n"))
        self.assertFalse(self.mod.output_has_maven("Apache Maven 3.9.50 (abc)\n"))


class BootstrapEnvCliTests(unittest.TestCase):
    def setUp(self):
        self.mod = importlib.import_module("bootstrap_env")

    def test_cli_dispatches_named_methods_with_worktree(self):
        calls = []

        def fake(name):
            def _inner(worktree=None):
                calls.append((name, worktree))

            return _inner

        with tempfile.TemporaryDirectory() as worktree:
            patches = {
                name: fake(name) for name in REQUIRED_SETUP_METHODS
            }
            with mock.patch.multiple(self.mod, **patches):
                self.mod.main(
                    ["bootstrap_env.py", "set_up_jdk_17", worktree]
                )
                self.mod.main(
                    [
                        "bootstrap_env.py",
                        "write_test_dependent_beolis_properties",
                        worktree,
                    ]
                )
        self.assertEqual(
            calls,
            [
                ("set_up_jdk_17", os.path.abspath(worktree)),
                ("write_test_dependent_beolis_properties", os.path.abspath(worktree)),
            ],
        )

    def test_cli_rejects_unknown_method(self):
        with self.assertRaises(SystemExit):
            self.mod.main(["bootstrap_env.py", "not_a_real_method", "/tmp"])


class WritePropertiesTests(unittest.TestCase):
    def setUp(self):
        self.mod = importlib.import_module("bootstrap_env")

    def test_write_test_dependent_beolis_properties_content(self):
        with tempfile.TemporaryDirectory() as worktree:
            plugins = os.path.join(worktree, "plugins")
            props_dir = os.path.join(
                worktree,
                "plugins",
                "org.python.pydev.core",
                "tests",
                "org",
                "python",
                "pydev",
                "core",
            )
            os.makedirs(props_dir)

            base_prefix = os.path.join(worktree, "python-prefix")
            stdlib = os.path.join(base_prefix, "lib", "python3.9")
            dynload = os.path.join(stdlib, "lib-dynload")
            site = os.path.join(worktree, "venv", "lib", "python3.9", "site-packages")
            java_home = os.path.join(worktree, "jdk")
            java_bin = os.path.join(java_home, "bin")
            for path in (stdlib, dynload, site, java_bin):
                os.makedirs(path)
            java = os.path.join(java_bin, "java")
            open(java, "w").close()
            base = os.path.join(base_prefix, "bin", "python3")
            os.makedirs(os.path.dirname(base))
            open(base, "w").close()
            venv = os.path.join(worktree, "venv", "bin", "python3")
            os.makedirs(os.path.dirname(venv))
            open(venv, "w").close()

            with mock.patch.object(
                self.mod,
                "layout_paths",
                return_value=(
                    {
                        "prefix": base_prefix,
                        "stdlib": stdlib,
                        "dynload": dynload,
                        "dlls": os.path.join(base_prefix, "DLLs"),
                    },
                    site,
                ),
            ), mock.patch.object(self.mod, "base_python", return_value=base), mock.patch.object(
                self.mod, "venv_python", return_value=venv
            ), mock.patch.object(self.mod, "find_java_home", return_value=java_home):
                out = self.mod.write_test_dependent_beolis_properties(worktree)

            self.assertTrue(os.path.isfile(out))
            with open(out, encoding="utf-8") as handle:
                text = handle.read()
            self.assertIn("Local worktree paths for PYDEV_TEST_PLATFORM=beolis", text)
            self.assertIn("PYTHON_INSTALL=%s" % self.mod.as_dir(base_prefix), text)
            self.assertIn("PYTHON_EXE=%s" % self.mod.as_file(venv), text)
            self.assertIn("PYTHON_LIB=%s" % self.mod.as_dir(stdlib), text)
            self.assertIn("PYTHON_LIB_DYNLOAD=%s" % self.mod.as_dir(dynload), text)
            self.assertIn("PYTHON2_SITE_PACKAGES=%s" % self.mod.as_dir(site), text)
            self.assertIn("PYTHON_NUMPY_PACKAGES=%s" % self.mod.as_dir(site), text)
            self.assertIn("PYTHON_DJANGO_PACKAGES=%s" % self.mod.as_dir(site), text)
            self.assertIn("PYTHON38_QT5_PACKAGES=%s" % self.mod.as_dir(site), text)
            self.assertIn("TEST_PYDEV_BASE_LOC=%s" % self.mod.as_dir(plugins), text)
            self.assertIn("JAVA_LOCATION=%s" % self.mod.as_file(java), text)
            self.assertNotIn("JAVA_RT_JAR_LOCATION=", text)
            self.assertNotIn("JYTHON_JAR_LOCATION=", text)


if __name__ == "__main__":
    unittest.main()
