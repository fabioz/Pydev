"""Run the PyDev Maven build with the bootstrapped toolchain.

Matches the ``Build with Maven`` step in ``.github/workflows/tests-pydev.yml``:
``mvn install -DskipTests=true``. Integration tests stay in the test workflow.
``run.command`` has no env API, so JAVA_HOME / PATH / PYDEV_TEST_PLATFORM are set
here before invoking Maven.
"""

from __future__ import print_function

import os
import sys

import bootstrap_env


def main(argv):
    if len(argv) != 2:
        raise SystemExit("usage: run_build.py <git-worktree>")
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
    bootstrap_env.run(
        bootstrap_env.maven_command(mvn_path) + ["install", "-DskipTests=true", "--batch-mode"],
        cwd=worktree,
        env=env,
    )


if __name__ == "__main__":
    main(sys.argv)
