"""Prepare a worktree the way tests-pydev.yml does before integration-test.

Runs ``mvn install -DskipTests=true`` with the pinned Temurin JDK and Maven, then
``builders/org.python.pydev.build/add_tests_to_plugins.py``. Test execution itself
stays in a later workflow. ``PYDEV_TEST_PLATFORM=beolis`` is set so TestDependent
loads the properties file written by bootstrap_env.py.
"""

from __future__ import print_function

import os
import sys

import bootstrap_env


def main(argv):
    if len(argv) != 2:
        raise SystemExit("usage: prepare_tests.py <git-worktree>")
    worktree = os.path.abspath(argv[1])
    if not os.path.isdir(worktree):
        raise SystemExit("git worktree does not exist: %s" % worktree)

    java_home = bootstrap_env.find_java_home(bootstrap_env.JDK_ROOT)
    if not java_home:
        raise SystemExit("Temurin JDK is missing under %s" % bootstrap_env.JDK_ROOT)
    mvn_path = bootstrap_env.find_maven(bootstrap_env.MAVEN_ROOT)
    if not mvn_path:
        raise SystemExit("Maven is missing under %s" % bootstrap_env.MAVEN_ROOT)
    python = bootstrap_env.venv_python()
    if not os.path.isfile(python):
        raise SystemExit("venv interpreter is missing: %s" % python)

    env = bootstrap_env.maven_env(java_home, mvn_path)
    bootstrap_env.run(
        bootstrap_env.maven_command(mvn_path) + ["install", "-DskipTests=true", "--batch-mode"],
        cwd=worktree,
        env=env,
    )
    add_tests = os.path.join(worktree, "builders", "org.python.pydev.build", "add_tests_to_plugins.py")
    if not os.path.isfile(add_tests):
        raise SystemExit("add_tests_to_plugins.py is missing: %s" % add_tests)
    bootstrap_env.run([python, add_tests], cwd=worktree, env=env)


if __name__ == "__main__":
    main(sys.argv)
