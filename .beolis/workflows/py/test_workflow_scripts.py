"""Structural tests for Beolis TypeScript workflows and gitignore (TDD)."""

from __future__ import print_function

import os
import re
import unittest


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
WORKFLOWS = os.path.join(ROOT, ".beolis", "workflows")
BOOTSTRAP_TS = os.path.join(WORKFLOWS, "bootstrap_git_worktree.ts")
TEST_TS = os.path.join(WORKFLOWS, "test.ts")
BUILD_TS = os.path.join(WORKFLOWS, "build.ts")
TYPES_TS = os.path.join(WORKFLOWS, "types.ts")
GITIGNORE = os.path.join(ROOT, ".gitignore")
PROPERTIES_REL = os.path.join(
    "plugins",
    "org.python.pydev.core",
    "tests",
    "org",
    "python",
    "pydev",
    "core",
    "TestDependent.beolis.properties",
)


SETUP_METHODS = [
    "set_up_python_3_8",
    "set_up_jdk_17",
    "set_up_maven",
    "set_up_python_packages",
    "write_test_dependent_beolis_properties",
    "verify_toolchain",
]


class BootstrapWorkflowScriptTests(unittest.TestCase):
    def test_bootstrap_workflow_exists(self):
        self.assertTrue(os.path.isfile(BOOTSTRAP_TS), BOOTSTRAP_TS)

    def test_bootstrap_imports_types_but_does_not_commit_types_ts(self):
        with open(BOOTSTRAP_TS, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn('from "./types.ts"', text)
        self.assertIn("import type", text)
        # Beolis generates types.ts at runtime; it must not be invented/committed here.
        tracked_hint = os.path.isfile(TYPES_TS)
        if tracked_hint:
            # Allow a local generated copy, but the workflow source must not define the API itself.
            self.assertNotIn("export interface WorkflowContext", text)

    def test_bootstrap_calls_each_setup_method_via_python(self):
        with open(BOOTSTRAP_TS, encoding="utf-8") as handle:
            text = handle.read()
        for name in SETUP_METHODS:
            self.assertIn(name, text, "bootstrap must invoke %s" % name)
        self.assertIn("bootstrap_env.py", text)
        self.assertIn("prepare_tests.py", text)
        self.assertIn('lockName: "pydev-toolchain"', text)
        self.assertIn("submodule", text)
        self.assertIn("ensureWorktree", text)


class TestWorkflowScriptTests(unittest.TestCase):
    def test_test_workflow_exists(self):
        self.assertTrue(os.path.isfile(TEST_TS), TEST_TS)

    def test_test_workflow_retries_up_to_three_times_with_agent_fix(self):
        with open(TEST_TS, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("run_tests.py", text)
        self.assertIn("run.agent", text)
        self.assertIn("autocommit", text)
        self.assertRegex(text, r"\b3\b")
        # Prefer an explicit max-attempt constant or loop bound.
        self.assertTrue(
            re.search(r"(MAX_ATTEMPTS|maxAttempts|attempt).{0,40}3", text, re.I | re.S)
            or re.search(r"for\s*\(.*3", text)
            or re.search(r"while\s*\(.*<\s*3", text),
            "expected a 3-attempt retry loop",
        )
        self.assertIn('from "./types.ts"', text)


class BuildWorkflowScriptTests(unittest.TestCase):
    def test_build_workflow_exists(self):
        self.assertTrue(os.path.isfile(BUILD_TS), BUILD_TS)

    def test_build_workflow_runs_maven_directly_with_agent_fix_loop(self):
        with open(BUILD_TS, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("run_build.py", text)
        self.assertIn("run.agent", text)
        self.assertIn("autocommit", text)
        self.assertRegex(text, r"\b3\b")
        self.assertTrue(
            re.search(r"(MAX_ATTEMPTS|maxAttempts|attempt).{0,40}3", text, re.I | re.S)
            or re.search(r"for\s*\(.*3", text)
            or re.search(r"while\s*\(.*<\s*3", text),
            "expected a 3-attempt retry loop",
        )
        self.assertIn('from "./types.ts"', text)
        # Must not ask an agent to discover the build system.
        self.assertNotIn("BUILD_UNKNOWN", text)
        self.assertNotIn("Figure out how this project is built", text)


class GitIgnoreTests(unittest.TestCase):
    def test_beolis_properties_are_gitignored(self):
        self.assertTrue(os.path.isfile(GITIGNORE), GITIGNORE)
        with open(GITIGNORE, encoding="utf-8") as handle:
            text = handle.read()
        self.assertTrue(
            "TestDependent.beolis.properties" in text or PROPERTIES_REL.replace("\\", "/") in text,
            "gitignore must ignore generated TestDependent.beolis.properties",
        )


if __name__ == "__main__":
    unittest.main()
