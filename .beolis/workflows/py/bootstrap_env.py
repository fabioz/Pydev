"""Install the PyDev test toolchain under ~/.beolis and write TestDependent.beolis.properties.

The TypeScript workflow finds any host Python 3 and invokes named methods one-by-one:

  python bootstrap_env.py set_up_python_3_8 <worktree>
  python bootstrap_env.py set_up_jdk_17 <worktree>
  ...

Downloads use the stdlib only. Versions match .github/workflows/tests-pydev.yml:
CPython 3.8.12, Temurin JDK 17, and Maven 3.9.5. Pip package names match that
workflow and stay unpinned.
"""

from __future__ import print_function

import hashlib
import json
import os
import platform
import shutil
import ssl
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile

try:
    from urllib.error import HTTPError, URLError
except ImportError:  # pragma: no cover - Python 3 always has urllib.error
    HTTPError = URLError = Exception


PYTHON_VERSION = "3.8.12"
PBS_TAG = "20220227"
MAVEN_VERSION = "3.9.5"
JDK_MAJOR = "17"

BEOLIS_DIR = os.path.join(os.path.expanduser("~"), ".beolis")
PYTHON_ROOT = os.path.join(BEOLIS_DIR, "pydev-python", PYTHON_VERSION)
VENV_ROOT = os.path.join(BEOLIS_DIR, "pydev-venv")
JDK_ROOT = os.path.join(BEOLIS_DIR, "pydev-jdk", JDK_MAJOR)
MAVEN_ROOT = os.path.join(BEOLIS_DIR, "pydev-maven", MAVEN_VERSION)
TOOLCHAIN_JSON = os.path.join(BEOLIS_DIR, "pydev-toolchain.json")
MAVEN_ENV_SH = os.path.join(BEOLIS_DIR, "pydev-maven-env.sh")
MAVEN_LAUNCHER_MARKER = "beolis-pydev-maven-launcher"

# Mirror .github/workflows/tests-pydev.yml xvfb display (no apt installs here).
XVFB_DISPLAY = ":99.0"
XVFB_DISPLAY_NUM = "99"
XVFB_PIDFILE = os.path.join(BEOLIS_DIR, "pydev-xvfb-99.pid")
XVFB_LOG = os.path.join(BEOLIS_DIR, "pydev-xvfb-99.log")

PROPERTIES_RELATIVE = os.path.join(
    "plugins",
    "org.python.pydev.core",
    "tests",
    "org",
    "python",
    "pydev",
    "core",
    "TestDependent.beolis.properties",
)
INTERPRETER_INFO_RELATIVE = os.path.join(
    "plugins",
    "org.python.pydev.core",
    "pysrc",
    "interpreterInfo.py",
)

PIP_PACKAGES = ["PyQt5", "cython", "numpy", "django", "zope.interface"]

# python-build-standalone never published CPython 3.8.12 for linux arm64 or windows arm64.
# 20220227 is the last release that still ships exactly 3.8.12.
PBS_TRIPLES = {
    ("linux", "x64"): "x86_64-unknown-linux-gnu",
    ("mac", "x64"): "x86_64-apple-darwin",
    ("mac", "arm64"): "aarch64-apple-darwin",
    ("windows", "x64"): "x86_64-pc-windows-msvc-shared",
}

MAVEN_URLS = [
    "https://repo.apache.org/maven2/org/apache/maven/apache-maven/"
    + MAVEN_VERSION
    + "/apache-maven-"
    + MAVEN_VERSION
    + "-bin.tar.gz",
    "https://archive.apache.org/dist/maven/maven-3/"
    + MAVEN_VERSION
    + "/binaries/apache-maven-"
    + MAVEN_VERSION
    + "-bin.tar.gz",
]


def eprint(message):
    print(message, flush=True)


def is_windows():
    return sys.platform.startswith("win")


def detect_os_arch():
    if is_windows():
        os_name = "windows"
    elif sys.platform == "darwin":
        os_name = "mac"
    else:
        os_name = "linux"
    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64", "x64"):
        arch = "x64"
    elif machine in ("aarch64", "arm64"):
        arch = "arm64"
    else:
        raise SystemExit("Unsupported CPU architecture for the PyDev toolchain: %s" % machine)
    return os_name, arch


def scrubbed_env(extra=None):
    env = os.environ.copy()
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    if extra:
        env.update(extra)
    return env


def maven_env(java_home, mvn_path):
    return scrubbed_env(
        {
            "JAVA_HOME": java_home,
            "PYDEV_TEST_PLATFORM": "beolis",
            "PATH": os.pathsep.join(
                [
                    os.path.join(java_home, "bin"),
                    os.path.dirname(mvn_path),
                    os.environ.get("PATH", ""),
                ]
            ),
        }
    )


def display_responds(display, env=None):
    """Return True when ``display`` answers X11 clients."""
    if not display:
        return False
    probe_env = scrubbed_env(env)
    probe_env["DISPLAY"] = display
    xdpyinfo = shutil.which("xdpyinfo")
    if xdpyinfo:
        code, _text = capture([xdpyinfo], env=probe_env)
        return code == 0
    # Fallback when xdpyinfo is unavailable: Xvfb lock file.
    number = display.lstrip(":").split(".")[0]
    return os.path.exists("/tmp/.X%s-lock" % number)


def _pid_is_running(pid):
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _read_pidfile(path):
    if not os.path.isfile(path):
        return None
    try:
        text = open(path, "r", encoding="utf-8").read().strip()
        return int(text) if text else None
    except (OSError, ValueError):
        return None


def start_xvfb():
    """Start Xvfb on :99 the way tests-pydev.yml does (assumes Xvfb is already installed)."""
    if display_responds(XVFB_DISPLAY):
        eprint("Xvfb already responding on %s" % XVFB_DISPLAY)
        return XVFB_DISPLAY

    existing_pid = _read_pidfile(XVFB_PIDFILE)
    if existing_pid and _pid_is_running(existing_pid) and display_responds(XVFB_DISPLAY):
        eprint("Reusing Xvfb pid %s on %s" % (existing_pid, XVFB_DISPLAY))
        return XVFB_DISPLAY

    xvfb = shutil.which("Xvfb")
    if not xvfb:
        raise SystemExit(
            "Linux UI tests require Xvfb on PATH (see tests-pydev.yml xvfb step). "
            "Install xvfb on the host; apt packages are not installed by bootstrap."
        )

    if not os.path.isdir(BEOLIS_DIR):
        os.makedirs(BEOLIS_DIR)
    log_handle = open(XVFB_LOG, "ab")
    cmd = [
        xvfb,
        ":" + XVFB_DISPLAY_NUM,
        "-screen",
        "0",
        "1920x1200x24",
        "-ac",
        "+extension",
        "GLX",
    ]
    eprint("+ %s" % " ".join(cmd))
    # start_new_session keeps the server alive after this process exits.
    proc = subprocess.Popen(
        cmd,
        stdout=log_handle,
        stderr=log_handle,
        start_new_session=True,
    )
    with open(XVFB_PIDFILE, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("%s\n" % proc.pid)

    for _attempt in range(50):
        if display_responds(XVFB_DISPLAY):
            eprint("Xvfb ready on %s (pid %s)" % (XVFB_DISPLAY, proc.pid))
            return XVFB_DISPLAY
        if proc.poll() is not None:
            break
        time.sleep(0.1)
    raise SystemExit(
        "Xvfb failed to become ready on %s (see %s)" % (XVFB_DISPLAY, XVFB_LOG)
    )


def ensure_virtual_display(env=None):
    """Ensure env has a usable DISPLAY for SWT/GTK Tycho UI tests.

    On Linux, starts Xvfb on :99 when needed (same display as CI). Does not
    install apt packages. On macOS/Windows, leaves DISPLAY alone.
    """
    merged = {} if env is None else dict(env)
    if is_windows() or sys.platform == "darwin":
        return merged
    existing = (merged.get("DISPLAY") or os.environ.get("DISPLAY") or "").strip()
    if existing and display_responds(existing, env=merged):
        merged["DISPLAY"] = existing
        eprint("Using existing DISPLAY=%s" % existing)
        return merged
    merged["DISPLAY"] = start_xvfb()
    return merged


def maven_env_sh_contents(java_home):
    """Shell snippet sourced by the Beolis Maven launcher before Apache mvn runs.

    Autofix / ad-hoc ``mvn install`` invocations use the bootstrapped binary without
    going through run_tests.py, so the launcher must set DISPLAY / JAVA_HOME itself.
    """
    java_home = os.path.abspath(java_home) if java_home else ""
    lines = [
        "# Generated by PyDev Beolis bootstrap_env.set_up_maven — do not edit.",
        "# Sourced by the Beolis Maven launcher wrapper.",
        "if [ -z \"${JAVA_HOME}\" ] || [ ! -x \"${JAVA_HOME}/bin/java\" ]; then",
        "  if [ -x \"%s/bin/java\" ]; then" % java_home.replace('"', '\\"'),
        "    JAVA_HOME=\"%s\"" % java_home.replace('"', '\\"'),
        "    export JAVA_HOME",
        "  fi",
        "fi",
        "if [ -z \"${PYDEV_TEST_PLATFORM}\" ]; then",
        "  PYDEV_TEST_PLATFORM=beolis",
        "  export PYDEV_TEST_PLATFORM",
        "fi",
        "# SWT/GTK Tycho UI tests need a display (see tests-pydev.yml xvfb).",
        "if [ \"$(uname -s 2>/dev/null)\" != \"Darwin\" ] && [ \"$(uname -o 2>/dev/null)\" != \"Msys\" ]; then",
        "  _beolis_display_ok=0",
        "  if [ -n \"${DISPLAY}\" ] && command -v xdpyinfo >/dev/null 2>&1; then",
        "    if DISPLAY=\"${DISPLAY}\" xdpyinfo >/dev/null 2>&1; then",
        "      _beolis_display_ok=1",
        "    fi",
        "  fi",
        "  if [ \"${_beolis_display_ok}\" -eq 0 ]; then",
        "    if command -v xdpyinfo >/dev/null 2>&1 && DISPLAY=%s xdpyinfo >/dev/null 2>&1; then"
        % XVFB_DISPLAY,
        "      DISPLAY=%s" % XVFB_DISPLAY,
        "      export DISPLAY",
        "      _beolis_display_ok=1",
        "    elif [ -S /tmp/.X11-unix/X%s ]; then" % XVFB_DISPLAY_NUM,
        "      DISPLAY=%s" % XVFB_DISPLAY,
        "      export DISPLAY",
        "      _beolis_display_ok=1",
        "    elif command -v Xvfb >/dev/null 2>&1; then",
        "      mkdir -p \"%s\"" % BEOLIS_DIR.replace('"', '\\"'),
        "      Xvfb :%s -screen 0 1920x1200x24 -ac +extension GLX >>\"%s\" 2>&1 &"
        % (XVFB_DISPLAY_NUM, XVFB_LOG.replace('"', '\\"')),
        "      echo $! >\"%s\"" % XVFB_PIDFILE.replace('"', '\\"'),
        "      _i=0",
        "      while [ \"${_i}\" -lt 50 ]; do",
        "        if command -v xdpyinfo >/dev/null 2>&1 && DISPLAY=%s xdpyinfo >/dev/null 2>&1; then"
        % XVFB_DISPLAY,
        "          DISPLAY=%s" % XVFB_DISPLAY,
        "          export DISPLAY",
        "          _beolis_display_ok=1",
        "          break",
        "        fi",
        "        if [ -S /tmp/.X11-unix/X%s ]; then" % XVFB_DISPLAY_NUM,
        "          DISPLAY=%s" % XVFB_DISPLAY,
        "          export DISPLAY",
        "          _beolis_display_ok=1",
        "          break",
        "        fi",
        "        sleep 0.1",
        "        _i=$((_i + 1))",
        "      done",
        "    fi",
        "  fi",
        "  unset _beolis_display_ok _i",
        "fi",
        "",
    ]
    return "\n".join(lines)


def maven_launcher_contents(env_sh_path, mvn_original_path):
    """Shell wrapper that sources toolchain env then execs Apache ``mvn.original``.

    ``mvn.original`` is an absolute path so PATH shims under ``~/.local/bin`` still
    work (``dirname \"$0\"`` would otherwise resolve to the shim directory).

    Also re-applies ``add_tests_to_plugins.py`` when cwd is a PyDev worktree. Beolis
    build-autofix runs bare ``mvn install`` after resetting the tree, which would
    otherwise drop the XStream Bundle-ClassPath needed by refactoring tests.
    """
    env_sh_path = os.path.abspath(env_sh_path)
    mvn_original_path = os.path.abspath(mvn_original_path)
    return "\n".join(
        [
            "#!/bin/sh",
            "# %s — wraps Apache Maven with PyDev Beolis toolchain env." % MAVEN_LAUNCHER_MARKER,
            "BEOLIS_MAVEN_ENV=\"%s\"" % env_sh_path.replace('"', '\\"'),
            "if [ -f \"${BEOLIS_MAVEN_ENV}\" ]; then",
            "  # shellcheck disable=SC1090",
            "  . \"${BEOLIS_MAVEN_ENV}\"",
            "fi",
            "# Restore test plugin sources/classpath if this looks like a PyDev worktree.",
            "if [ -f builders/org.python.pydev.build/add_tests_to_plugins.py ]; then",
            "  _beolis_py=",
            "  if command -v python3 >/dev/null 2>&1; then",
            "    _beolis_py=python3",
            "  elif command -v python >/dev/null 2>&1; then",
            "    _beolis_py=python",
            "  fi",
            "  if [ -n \"${_beolis_py}\" ]; then",
            "    \"${_beolis_py}\" builders/org.python.pydev.build/add_tests_to_plugins.py || exit $?",
            "  fi",
            "  unset _beolis_py",
            "fi",
            "exec \"%s\" \"$@\"" % mvn_original_path.replace('"', '\\"'),
            "",
        ]
    )


def _file_contains_marker(path, marker):
    if not os.path.isfile(path):
        return False
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return marker in handle.read(4096)
    except OSError:
        return False


def path_shim_dir():
    """User PATH dir used for bootstrapped tool shims (same place as python/python3)."""
    return os.path.join(os.path.expanduser("~"), ".local", "bin")


def install_path_shim(name, target):
    """Expose ``target`` as ``~/.local/bin/<name>`` so bare invocations resolve after bootstrap.

    Beolis autofix / ad-hoc builds run ``mvn`` from PATH; the toolchain lives under
    ``~/.beolis`` and is otherwise invisible. Matches the existing python/python3 shims.
    """
    if is_windows():
        eprint("Skipping PATH shim for %s on Windows" % name)
        return None
    if not target or not os.path.isfile(target):
        raise SystemExit("Cannot install PATH shim; target missing: %s" % target)
    shim_dir = path_shim_dir()
    if not os.path.isdir(shim_dir):
        os.makedirs(shim_dir)
    shim = os.path.join(shim_dir, name)
    target = os.path.abspath(target)
    if os.path.islink(shim) or os.path.isfile(shim):
        try:
            if os.path.realpath(shim) == os.path.realpath(target):
                eprint("PATH shim already points at %s (%s)" % (target, shim))
                return shim
        except OSError:
            pass
        os.remove(shim)
    os.symlink(target, shim)
    eprint("Installed PATH shim %s -> %s" % (shim, target))
    return shim


def install_maven_launcher_hook(mvn_path, java_home):
    """Wrap the bootstrapped Unix ``mvn`` so plain invocations get DISPLAY/JAVA_HOME."""
    if is_windows():
        eprint("Skipping Maven launcher hook on Windows")
        return None
    if not mvn_path or not os.path.isfile(mvn_path):
        raise SystemExit("Cannot install Maven launcher hook; mvn missing: %s" % mvn_path)
    if not java_home:
        raise SystemExit("Cannot install Maven launcher hook; JAVA_HOME unknown")

    if not os.path.isdir(BEOLIS_DIR):
        os.makedirs(BEOLIS_DIR)
    with open(MAVEN_ENV_SH, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(maven_env_sh_contents(java_home))
    eprint("Wrote %s" % MAVEN_ENV_SH)

    bin_dir = os.path.dirname(os.path.abspath(mvn_path))
    original = os.path.join(bin_dir, "mvn.original")
    launcher = os.path.join(bin_dir, "mvn")

    if _file_contains_marker(launcher, MAVEN_LAUNCHER_MARKER):
        # Refresh wrapper text; keep mvn.original as-is.
        pass
    elif os.path.isfile(original):
        # Previous hook left original behind but launcher was replaced by a re-extract.
        pass
    else:
        os.rename(launcher, original)
        ensure_executable(original)

    if not os.path.isfile(original):
        raise SystemExit("Maven launcher hook is missing mvn.original under %s" % bin_dir)
    with open(launcher, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(maven_launcher_contents(MAVEN_ENV_SH, original))
    ensure_executable(launcher)
    eprint("Installed Beolis Maven launcher at %s" % launcher)
    # Beolis build autofix invokes bare ``mvn``; put the launcher on PATH.
    install_path_shim("mvn", launcher)
    return launcher


def capture(cmd, env=None):
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
        env=scrubbed_env() if env is None else env,
    )
    return proc.returncode, proc.stdout or ""


def run(cmd, cwd=None, env=None):
    eprint("+ %s" % " ".join(cmd))
    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        env=scrubbed_env() if env is None else env,
    )
    code = proc.wait()
    if code != 0:
        raise SystemExit("Command failed (%s): %s" % (code, " ".join(cmd)))


def output_has_python_3812(text):
    for line in text.splitlines():
        if line.strip() == "Python %s" % PYTHON_VERSION:
            return True
    return False


def output_has_java_17(text):
    marker = 'version "%s' % JDK_MAJOR
    return (marker + ".") in text or (marker + '"') in text


def output_has_maven(text):
    token = "Apache Maven %s" % MAVEN_VERSION
    index = text.find(token)
    if index < 0:
        return False
    after = text[index + len(token) : index + len(token) + 1]
    return after == "" or not after.isdigit()


def as_dir(path):
    text = os.path.abspath(path).replace("\\", "/")
    if not text.endswith("/"):
        text += "/"
    return text


def as_file(path):
    return os.path.abspath(path).replace("\\", "/")


def download(url, dest, min_size=1024):
    parent = os.path.dirname(dest)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    if os.path.isfile(dest) and os.path.getsize(dest) >= min_size:
        eprint("Reusing %s" % dest)
        return dest
    partial = dest + ".partial"
    if os.path.exists(partial):
        os.remove(partial)
    request = urllib.request.Request(url, headers={"User-Agent": "pydev-beolis-bootstrap"})
    context = ssl.create_default_context()
    eprint("Downloading %s" % url)
    try:
        response = urllib.request.urlopen(request, timeout=300, context=context)
    except HTTPError as exc:
        raise SystemExit("Download failed %s: HTTP %s" % (url, exc.code))
    except URLError as exc:
        raise SystemExit("Download failed %s: %s" % (url, exc.reason))
    try:
        with response:
            received = 0
            next_report = 10 * 1024 * 1024
            with open(partial, "wb") as handle:
                while True:
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    received += len(chunk)
                    if received >= next_report:
                        eprint("  %s MiB" % (received // (1024 * 1024)))
                        next_report += 10 * 1024 * 1024
    except Exception:
        if os.path.exists(partial):
            os.remove(partial)
        raise
    if not os.path.exists(partial) or os.path.getsize(partial) < min_size:
        if os.path.exists(partial):
            os.remove(partial)
        raise SystemExit("Download was empty: %s" % url)
    if os.path.exists(dest):
        os.remove(dest)
    os.rename(partial, dest)
    return dest


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def verify_sha256(archive_path, sha_url):
    sha_path = archive_path + ".sha256"
    download(sha_url, sha_path, min_size=64)
    text = open(sha_path, "r", encoding="utf-8").read().strip().split()
    if not text:
        raise SystemExit("Empty checksum file: %s" % sha_url)
    expected = text[0].lower()
    actual = sha256_file(archive_path)
    if actual != expected:
        os.remove(archive_path)
        raise SystemExit("Checksum mismatch for %s\n  expected %s\n  actual   %s" % (archive_path, expected, actual))
    os.remove(sha_path)


def extract_archive(archive_path, dest):
    os.makedirs(dest)
    if zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path) as archive:
            archive.extractall(dest)
        return
    with tarfile.open(archive_path, "r:*") as archive:
        if hasattr(tarfile, "data_filter"):
            archive.extractall(dest, filter="data")
        else:
            archive.extractall(dest)


def assert_archive(path):
    with open(path, "rb") as handle:
        magic = handle.read(4)
    if magic[:2] in (b"\x1f\x8b", b"PK"):
        return
    raise SystemExit("Downloaded file is not a gzip or zip archive: %s" % path)


def replace_tree(archive_path, dest):
    parent = os.path.dirname(dest)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    staging = dest + ".extracting"
    if os.path.isdir(staging):
        shutil.rmtree(staging)
    extract_archive(archive_path, staging)
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.rename(staging, dest)


def pbs_filename(os_name, arch):
    triple = PBS_TRIPLES.get((os_name, arch))
    if not triple:
        raise SystemExit(
            "python-build-standalone %s has no CPython %s install-only archive for %s/%s"
            % (PBS_TAG, PYTHON_VERSION, os_name, arch)
        )
    return "cpython-%s+%s-%s-install_only.tar.gz" % (PYTHON_VERSION, PBS_TAG, triple)


def pbs_url(os_name, arch):
    name = pbs_filename(os_name, arch)
    return "https://github.com/astral-sh/python-build-standalone/releases/download/%s/%s" % (PBS_TAG, name), name


def adoptium_url(os_name, arch):
    os_token = {"linux": "linux", "mac": "mac", "windows": "windows"}[os_name]
    arch_token = {"x64": "x64", "arm64": "aarch64"}[arch]
    return (
        "https://api.adoptium.net/v3/binary/latest/%s/ga/%s/%s/jdk/hotspot/normal/eclipse?project=jdk"
        % (JDK_MAJOR, os_token, arch_token)
    )


def find_named_executable(root, names):
    if not os.path.isdir(root):
        return None
    expected_dirs = []
    for name in names:
        if is_windows():
            expected_dirs.append(os.path.join(root, "python", name))
            expected_dirs.append(os.path.join(root, name))
        else:
            expected_dirs.append(os.path.join(root, "python", "bin", name))
            expected_dirs.append(os.path.join(root, "bin", name))
    for candidate in expected_dirs:
        if os.path.isfile(candidate):
            return candidate
    found = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in names:
            if name in filenames:
                found.append(os.path.join(dirpath, name))
    if not found:
        return None
    found.sort(key=lambda item: (len(item), item))
    return found[0]


def base_python():
    names = ["python.exe"] if is_windows() else ["python3", "python"]
    return find_named_executable(PYTHON_ROOT, names)


def venv_python():
    if is_windows():
        candidate = os.path.join(VENV_ROOT, "Scripts", "python.exe")
        return candidate if os.path.isfile(candidate) else candidate
    for name in ("python3", "python"):
        candidate = os.path.join(VENV_ROOT, "bin", name)
        if os.path.isfile(candidate):
            return candidate
    return os.path.join(VENV_ROOT, "bin", "python3")


def find_java_home(root):
    if not os.path.isdir(root):
        return None
    binary = "java.exe" if is_windows() else "java"
    found = []
    for dirpath, _dirnames, filenames in os.walk(root):
        if binary in filenames and os.path.basename(dirpath).lower() == "bin":
            found.append(os.path.dirname(dirpath))
    if not found:
        return None
    found.sort(key=lambda item: (len(item), item))
    return found[0]


def java_binary(java_home):
    name = "java.exe" if is_windows() else "java"
    return os.path.join(java_home, "bin", name)


def find_maven(root):
    if not os.path.isdir(root):
        return None
    name = "mvn.cmd" if is_windows() else "mvn"
    direct = os.path.join(root, "bin", name)
    if os.path.isfile(direct):
        return direct
    found = []
    for dirpath, _dirnames, filenames in os.walk(root):
        if name in filenames and os.path.basename(dirpath) == "bin":
            found.append(os.path.join(dirpath, name))
    if not found:
        return None
    found.sort(key=lambda item: (len(item), item))
    return found[0]


def maven_command(mvn_path):
    if is_windows():
        comspec = os.environ.get("COMSPEC", "cmd.exe")
        return [comspec, "/c", mvn_path]
    return [mvn_path]


def ensure_executable(path):
    if path and os.path.isfile(path) and not is_windows():
        mode = os.stat(path).st_mode
        os.chmod(path, mode | 0o111)


def set_up_python_3_8(worktree=None):
    """Install CPython 3.8.12 via python-build-standalone and create ~/.beolis/pydev-venv."""
    del worktree  # Reserved for CLI symmetry with other set_up_* methods.
    existing = base_python()
    if existing:
        code, text = capture([existing, "--version"])
        if code == 0 and output_has_python_3812(text):
            eprint("CPython %s already installed at %s" % (PYTHON_VERSION, existing))
            base = existing
        else:
            base = None
    else:
        base = None
    if base is None:
        os_name, arch = detect_os_arch()
        url, name = pbs_url(os_name, arch)
        archive_dir = os.path.join(BEOLIS_DIR, "downloads")
        archive_path = os.path.join(archive_dir, name)
        download(url, archive_path)
        assert_archive(archive_path)
        verify_sha256(archive_path, url + ".sha256")
        replace_tree(archive_path, PYTHON_ROOT)
        os.remove(archive_path)
        installed = base_python()
        if not installed:
            raise SystemExit("CPython archive did not contain a python executable under %s" % PYTHON_ROOT)
        ensure_executable(installed)
        code, text = capture([installed, "--version"])
        if code != 0 or not output_has_python_3812(text):
            raise SystemExit("Installed interpreter is not CPython %s:\n%s" % (PYTHON_VERSION, text))
        eprint("Installed CPython %s at %s" % (PYTHON_VERSION, installed))
        base = installed

    candidate = venv_python()
    if os.path.isfile(candidate):
        code, text = capture([candidate, "--version"])
        if code == 0 and output_has_python_3812(text):
            eprint("venv already at Python %s (%s)" % (PYTHON_VERSION, candidate))
            return candidate
    if os.path.isdir(VENV_ROOT):
        shutil.rmtree(VENV_ROOT)
    run([base, "-m", "venv", VENV_ROOT])
    candidate = venv_python()
    if not os.path.isfile(candidate):
        raise SystemExit("venv did not create %s" % candidate)
    code, text = capture([candidate, "--version"])
    if code != 0 or not output_has_python_3812(text):
        raise SystemExit("venv interpreter is not CPython %s:\n%s" % (PYTHON_VERSION, text))
    return candidate


def set_up_jdk_17(worktree=None):
    """Install Temurin JDK 17 under ~/.beolis/pydev-jdk/17."""
    del worktree
    home = find_java_home(JDK_ROOT)
    if home:
        binary = java_binary(home)
        code, text = capture([binary, "-version"])
        if code == 0 and output_has_java_17(text):
            eprint("Temurin JDK %s already installed at %s" % (JDK_MAJOR, home))
            return home
    os_name, arch = detect_os_arch()
    archive_path = os.path.join(BEOLIS_DIR, "downloads", "temurin-%s-jdk.archive" % JDK_MAJOR)
    download(adoptium_url(os_name, arch), archive_path)
    assert_archive(archive_path)
    replace_tree(archive_path, JDK_ROOT)
    os.remove(archive_path)
    home = find_java_home(JDK_ROOT)
    if not home:
        raise SystemExit("Temurin archive did not contain bin/java under %s" % JDK_ROOT)
    binary = java_binary(home)
    ensure_executable(binary)
    code, text = capture([binary, "-version"])
    if code != 0 or not output_has_java_17(text):
        raise SystemExit("Installed JDK is not Java %s:\n%s" % (JDK_MAJOR, text))
    eprint("Installed Temurin JDK %s at %s" % (JDK_MAJOR, home))
    return home


def set_up_maven(worktree=None):
    """Install Apache Maven 3.9.5 under ~/.beolis/pydev-maven/3.9.5."""
    del worktree
    java_home = find_java_home(JDK_ROOT)
    if not java_home:
        raise SystemExit("Temurin JDK is missing under %s; run set_up_jdk_17 first" % JDK_ROOT)
    env = maven_env(java_home, os.path.join(MAVEN_ROOT, "bin", "mvn"))
    existing = find_maven(MAVEN_ROOT)
    if existing:
        # Resolve through mvn.original when the Beolis launcher wrapper is already in place.
        version_mvn = existing
        original = os.path.join(os.path.dirname(existing), "mvn.original")
        if _file_contains_marker(existing, MAVEN_LAUNCHER_MARKER) and os.path.isfile(original):
            version_mvn = original
        code, text = capture(maven_command(version_mvn) + ["-version"], env=env)
        if code == 0 and output_has_maven(text):
            eprint("Maven %s already installed at %s" % (MAVEN_VERSION, existing))
            install_maven_launcher_hook(existing, java_home)
            return existing
    archive_path = os.path.join(BEOLIS_DIR, "downloads", "apache-maven-%s-bin.tar.gz" % MAVEN_VERSION)
    last_error = None
    for url in MAVEN_URLS:
        try:
            download(url, archive_path)
            assert_archive(archive_path)
            last_error = None
            break
        except SystemExit as exc:
            last_error = exc
            eprint(str(exc))
    if last_error is not None or not os.path.isfile(archive_path):
        raise SystemExit("Could not download Maven %s" % MAVEN_VERSION)
    replace_tree(archive_path, MAVEN_ROOT)
    os.remove(archive_path)
    # The binary archive nests apache-maven-3.9.5/. Hoist it so the cache path is stable.
    nested = os.path.join(MAVEN_ROOT, "apache-maven-%s" % MAVEN_VERSION)
    if os.path.isdir(os.path.join(nested, "bin")):
        hoisted = MAVEN_ROOT + ".hoisted"
        if os.path.isdir(hoisted):
            shutil.rmtree(hoisted)
        os.rename(nested, hoisted)
        shutil.rmtree(MAVEN_ROOT)
        os.rename(hoisted, MAVEN_ROOT)
    installed = find_maven(MAVEN_ROOT)
    if not installed:
        raise SystemExit("Maven archive did not contain bin/mvn under %s" % MAVEN_ROOT)
    ensure_executable(installed)
    code, text = capture(maven_command(installed) + ["-version"], env=env)
    if code != 0 or not output_has_maven(text):
        raise SystemExit("Installed Maven is not %s:\n%s" % (MAVEN_VERSION, text))
    eprint("Installed Maven %s at %s" % (MAVEN_VERSION, installed))
    install_maven_launcher_hook(installed, java_home)
    return installed


def query_json(python, script):
    code, text = capture([python, "-c", script])
    if code != 0:
        raise SystemExit("Failed to query interpreter %s\n%s" % (python, text))
    line = text.strip().splitlines()[-1]
    return json.loads(line)


def packages_ready(python):
    script = """\
import importlib.util, sys
for name in ('numpy', 'django', 'hmac', 'Cython', 'zope.interface'):
    __import__(name)
spec = importlib.util.find_spec('PyQt5')
sys.exit(0 if spec is not None else 1)
"""
    code, _text = capture([python, "-c", script])
    return code == 0


def set_up_python_packages(worktree=None):
    """Install the unpinned pip packages used by tests-pydev.yml into the venv."""
    del worktree
    python = venv_python()
    if not os.path.isfile(python):
        raise SystemExit("venv interpreter is missing: %s; run set_up_python_3_8 first" % python)
    if packages_ready(python):
        eprint("Python packages already importable; skipping pip install")
        return
    code, _text = capture([python, "-m", "pip", "--version"])
    if code != 0:
        run([python, "-m", "ensurepip", "--upgrade"])
    run([python, "-m", "pip", "install", "--upgrade", "pip"])
    run([python, "-m", "pip", "install"] + PIP_PACKAGES)


def layout_paths(base, venv):
    base_info = query_json(
        base,
        """\
import json, os, sys
stdlib = sys.prefix
try:
    import sysconfig
    stdlib = sysconfig.get_path('stdlib')
except Exception:
    pass
dynload = os.path.join(stdlib, 'lib-dynload')
if not os.path.isdir(dynload):
    dynload = os.path.join(sys.prefix, 'DLLs')
print(json.dumps({'prefix': sys.prefix, 'stdlib': stdlib, 'dynload': dynload, 'dlls': os.path.join(sys.prefix, 'DLLs')}))
""",
    )
    site = query_json(
        venv,
        """\
import json, os, site, sys
paths = [p for p in site.getsitepackages() if 'site-packages' in p.replace('\\\\', '/')]
preferred = [p for p in paths if os.path.abspath(p).startswith(os.path.abspath(sys.prefix))]
chosen = (preferred or paths)[0]
print(json.dumps({'site': chosen}))
""",
    )
    return base_info, site["site"]


def write_test_dependent_beolis_properties(worktree):
    """Write TestDependent.beolis.properties with absolute paths for this worktree."""
    worktree = os.path.abspath(worktree)
    base = base_python()
    venv = venv_python()
    java_home = find_java_home(JDK_ROOT)
    if not base or not os.path.isfile(base):
        raise SystemExit("CPython is missing under %s; run set_up_python_3_8 first" % PYTHON_ROOT)
    if not os.path.isfile(venv):
        raise SystemExit("venv interpreter is missing: %s; run set_up_python_3_8 first" % venv)
    if not java_home:
        raise SystemExit("Temurin JDK is missing under %s; run set_up_jdk_17 first" % JDK_ROOT)

    base_info, site_packages = layout_paths(base, venv)
    plugins = os.path.join(worktree, "plugins")
    if not os.path.isdir(plugins):
        raise SystemExit("plugins directory is missing under %s" % worktree)
    properties_path = os.path.join(worktree, PROPERTIES_RELATIVE)
    parent = os.path.dirname(properties_path)
    if not os.path.isdir(parent):
        raise SystemExit("TestDependent properties directory is missing: %s" % parent)
    lines = [
        "# Generated by .beolis/workflows/bootstrap_git_worktree.ts",
        "# Local worktree paths for PYDEV_TEST_PLATFORM=beolis.",
        "PYTHON_INSTALL=%s" % as_dir(base_info["prefix"]),
        "PYTHON_EXE=%s" % as_file(venv),
        "PYTHON_LIB=%s" % as_dir(base_info["stdlib"]),
        "PYTHON_LIB_DYNLOAD=%s" % as_dir(base_info["dynload"]),
        "PYTHON2_SITE_PACKAGES=%s" % as_dir(site_packages),
    ]
    if is_windows():
        lines.append("PYTHON_DLLS=%s" % as_dir(base_info["dlls"]))
    lines.extend(
        [
            "PYTHON_NUMPY_PACKAGES=%s" % as_dir(site_packages),
            "PYTHON_DJANGO_PACKAGES=%s" % as_dir(site_packages),
            "PYTHON38_QT5_PACKAGES=%s" % as_dir(site_packages),
            "TEST_PYDEV_BASE_LOC=%s" % as_dir(plugins),
            "JAVA_LOCATION=%s" % as_file(java_binary(java_home)),
            "",
            "# Optional interpreters are left unset so those tests skip.",
            "# JAVA_RT_JAR_LOCATION is omitted on JDK 17 (no rt.jar).",
            "",
        ]
    )
    required_dirs = [
        base_info["prefix"],
        base_info["stdlib"],
        base_info["dynload"],
        site_packages,
        plugins,
    ]
    if is_windows():
        required_dirs.append(base_info["dlls"])
    for directory in required_dirs:
        if not os.path.isdir(directory):
            raise SystemExit("Required directory does not exist: %s" % directory)
    java = java_binary(java_home)
    if not os.path.isfile(java):
        raise SystemExit("JAVA_LOCATION does not exist: %s" % java)
    with open(properties_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines))
    eprint("Wrote %s" % properties_path)
    return properties_path


def verify_toolchain(worktree):
    """Run the same Python/Java/Maven probes as tests-pydev.yml (skip PyQt5 import)."""
    worktree = os.path.abspath(worktree)
    venv = venv_python()
    java_home = find_java_home(JDK_ROOT)
    mvn_path = find_maven(MAVEN_ROOT)
    if not os.path.isfile(venv):
        raise SystemExit("venv interpreter is missing: %s" % venv)
    if not java_home:
        raise SystemExit("Temurin JDK is missing under %s" % JDK_ROOT)
    if not mvn_path:
        raise SystemExit("Maven is missing under %s" % MAVEN_ROOT)

    info = os.path.join(worktree, INTERPRETER_INFO_RELATIVE)
    if not os.path.isfile(info):
        raise SystemExit("interpreterInfo.py is missing: %s" % info)
    probes = [
        [venv, "-c", "import numpy;print(numpy.__version__, numpy.__file__)"],
        [venv, "-c", "import django;print(django.__file__)"],
        [venv, "-c", "import hmac;print(hmac.__file__)"],
    ]
    for cmd in probes:
        run(cmd, cwd=worktree)
    eprint('SKIPPED python -c "import PyQt5;print(PyQt5.__file__)"')
    run([venv, info], cwd=worktree)
    eprint("")
    env = maven_env(java_home, mvn_path)
    # Leave Xvfb running for later plain ``mvn`` / Tycho UI test invocations.
    env = ensure_virtual_display(env)
    java = java_binary(java_home)
    code, text = capture([java, "-version"], env=env)
    if code != 0 or not output_has_java_17(text):
        raise SystemExit("java -version check failed:\n%s" % text)
    eprint(text.strip())
    code, text = capture(maven_command(mvn_path) + ["-version"], env=env)
    if code != 0 or not output_has_maven(text):
        raise SystemExit("mvn -version check failed:\n%s" % text)
    eprint(text.strip())


def write_report(worktree):
    venv = venv_python()
    java_home = find_java_home(JDK_ROOT)
    mvn_path = find_maven(MAVEN_ROOT)
    report = {
        "python_exe": as_file(venv),
        "java_home": as_dir(java_home).rstrip("/"),
        "java": as_file(java_binary(java_home)),
        "mvn": as_file(mvn_path),
        "worktree": as_dir(worktree).rstrip("/"),
    }
    if not os.path.isdir(BEOLIS_DIR):
        os.makedirs(BEOLIS_DIR)
    with open(TOOLCHAIN_JSON, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    eprint("BEOLIS_TOOLCHAIN %s" % json.dumps(report, sort_keys=True))
    return report


SETUP_METHODS = (
    "set_up_python_3_8",
    "set_up_jdk_17",
    "set_up_maven",
    "set_up_python_packages",
    "write_test_dependent_beolis_properties",
    "verify_toolchain",
)


def main(argv):
    if len(argv) != 3:
        raise SystemExit(
            """\
usage: bootstrap_env.py <method> <git-worktree>
methods: %s"""
            % ", ".join(SETUP_METHODS)
        )
    method_name = argv[1]
    worktree = os.path.abspath(argv[2])
    if method_name not in SETUP_METHODS:
        raise SystemExit("unknown method: %s" % method_name)
    if not os.path.isdir(worktree):
        raise SystemExit("git worktree does not exist: %s" % worktree)
    # Resolve via module attribute so tests can patch individual methods.
    method = globals()[method_name]
    method(worktree)
    if method_name == "verify_toolchain":
        write_report(worktree)


if __name__ == "__main__":
    main(sys.argv)
