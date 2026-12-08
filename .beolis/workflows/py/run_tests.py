"""Run PyDev Maven integration tests with the bootstrapped toolchain.

``run.command`` has no env API, so JAVA_HOME / PATH / PYDEV_TEST_PLATFORM are set
here before invoking ``mvn integration-test --batch-mode``.
"""

from __future__ import print_function

import os
import sys

import bootstrap_env


def main(argv):
    if len(argv) != 2:
        raise SystemExit("usage: run_tests.py <git-worktree>")
    worktree = os.path.abspath(argv[1])
    if not os.path.isdir(worktree):
        raise SystemExit("git worktree does not exist: %s" % worktree)

    java_home = bootstrap_env.find_java_home(bootstrap_env.JDK_ROOT)
    if not java_home:
        raise SystemExit("Temurin JDK is missing under %s" % bootstrap_env.JDK_ROOT)
    mvn_path = bootstrap_env.find_maven(bootstrap_env.MAVEN_ROOT)
    if not mvn_path:
        raise SystemExit("Maven is missing under %s" % bootstrap_env.MAVEN_ROOT)

    env = bootstrap_env.maven_env(java_home, mvn_path)
    # Tycho surefire uses uitest / SWT GTK, which needs a display (tests-pydev.yml xvfb).
    env = bootstrap_env.ensure_virtual_display(env)

    # Re-apply after possible Beolis worktree resets between bootstrap and test.
    python = bootstrap_env.venv_python()
    if not os.path.isfile(python):
        raise SystemExit("venv interpreter is missing: %s" % python)
    add_tests = os.path.join(worktree, "builders", "org.python.pydev.build", "add_tests_to_plugins.py")
    if not os.path.isfile(add_tests):
        raise SystemExit("add_tests_to_plugins.py is missing: %s" % add_tests)
    bootstrap_env.run([python, add_tests], cwd=worktree, env=env)

    bootstrap_env.run(
        bootstrap_env.maven_command(mvn_path) + ["integration-test", "--batch-mode"],
        cwd=worktree,
        env=env,
    )


if __name__ == "__main__":
    main(sys.argv)
