import type { WorkflowCommandExecutionResult, WorkflowContext } from "./types.ts";

/**
 * Prepare a ticket worktree so it can later run the same PyDev tests as
 * `.github/workflows/tests-pydev.yml`.
 *
 * Checks out the worktree, finds a host Python 3, then invokes named set_up_*
 * helpers in bootstrap_env.py one-by-one. Does not run the test suite and does not commit.
 */

type HostOs = "linux" | "mac" | "windows";
type HostArch = "x64" | "arm64";

const PBS_TAG = "20220528";
const PYTHON_VERSION = "3.9.13";

const PBS_TRIPLES: { [key: string]: string } = {
  "linux/x64": "x86_64-unknown-linux-gnu",
  "mac/x64": "x86_64-apple-darwin",
  "mac/arm64": "aarch64-apple-darwin",
  "windows/x64": "x86_64-pc-windows-msvc-shared",
};

const SETUP_METHODS = [
  "set_up_python_3_9",
  "set_up_jdk_17",
  "set_up_maven",
  "set_up_python_packages",
  "write_test_dependent_beolis_properties",
  "verify_toolchain",
] as const;

export async function main(ctx: WorkflowContext): Promise<void> {
  console.log("Ensuring the ticket git worktree");
  await ctx.git.worktree.ensureWorktree();
  const submodules = await ctx.git.worktree.execute(["submodule", "update", "--init", "--recursive"]);
  assertExit(submodules, "git submodule update --init --recursive");

  await ctx.withLock(async () => {
    const host = await findHostPython(ctx);
    const pythonCmd = host ? host : await downloadInstallOnlyPython(ctx);
    const script = ctx.node.path.join(ctx.gitWorktreeDir, ".beolis", "workflows", "py", "bootstrap_env.py");

    for (const method of SETUP_METHODS) {
      console.log(`Bootstrapping: ${method}`);
      const result = await ctx.run.command([...pythonCmd, script, method, ctx.gitWorktreeDir], {
        cwd: ctx.gitWorktreeDir,
        stdout: "pipe",
        stderr: "pipe",
      });
      assertExit(result, `bootstrap_env.py ${method}`);
    }
  }, { lockName: "pydev-toolchain" });

  const prepare = ctx.node.path.join(ctx.gitWorktreeDir, ".beolis", "workflows", "py", "prepare_tests.py");
  const venvPython = await resolveVenvPython(ctx);
  console.log("Installing Maven modules and adding test sources");
  const prepared = await ctx.run.command([venvPython, prepare, ctx.gitWorktreeDir], {
    cwd: ctx.gitWorktreeDir,
    stdout: "pipe",
    stderr: "pipe",
  });
  assertExit(prepared, "prepare_tests.py");
}

export default main;

function assertExit(result: WorkflowCommandExecutionResult, label: string): void {
  if (result.exitCode !== 0) {
    const detail = `${result.stderr || ""}\n${result.stdout || ""}`.trim();
    throw new Error(`${label} failed with exit ${result.exitCode}${detail ? `\n${detail}` : ""}`);
  }
}

async function resolveVenvPython(ctx: WorkflowContext): Promise<string> {
  const home = await homeDirectory(ctx, detectOs(ctx));
  const unix = ctx.node.path.join(home, ".beolis", "pydev-venv", "bin", "python3");
  const windows = ctx.node.path.join(home, ".beolis", "pydev-venv", "Scripts", "python.exe");
  try {
    ctx.node.fs.readFileSync(unix);
    return unix;
  } catch (_err) {
    // fall through
  }
  try {
    ctx.node.fs.readFileSync(windows);
    return windows;
  } catch (_err) {
    // fall through
  }
  // Prefer the unix layout path in error messages; prepare_tests also validates.
  return unix;
}

async function findHostPython(ctx: WorkflowContext): Promise<string[] | null> {
  const candidates = [["python3"], ["python"], ["py", "-3"]];
  for (const cmd of candidates) {
    const result = await tryCommand(ctx, [...cmd, "--version"]);
    if (!result || result.exitCode !== 0) {
      continue;
    }
    const text = `${result.stdout || ""}\n${result.stderr || ""}`;
    if (/Python 3\./.test(text)) {
      console.log(`Using host interpreter: ${cmd.join(" ")}`);
      return cmd;
    }
  }
  console.log("No host Python 3 found; downloading the install-only CPython archive");
  return null;
}

async function tryCommand(
  ctx: WorkflowContext,
  args: string[],
): Promise<WorkflowCommandExecutionResult | null> {
  try {
    return await ctx.run.command(args, { stdout: "pipe", stderr: "pipe" });
  } catch (_err) {
    return null;
  }
}

function detectOs(ctx: WorkflowContext): HostOs {
  try {
    const osRelease = ctx.node.fs.readFileSync("/etc/os-release", "utf8");
    if (osRelease && osRelease.length > 0) {
      return "linux";
    }
  } catch (_err) {
    // Not a Linux system with os-release.
  }
  try {
    const plist = ctx.node.fs.readFileSync("/System/Library/CoreServices/SystemVersion.plist", "utf8");
    if (plist && plist.length > 0) {
      return "mac";
    }
  } catch (_err) {
    // Not macOS.
  }
  return "windows";
}

async function detectArch(ctx: WorkflowContext, osName: HostOs): Promise<HostArch> {
  const args = osName === "windows" ? ["cmd", "/c", "echo %PROCESSOR_ARCHITECTURE%"] : ["uname", "-m"];
  const result = await ctx.run.command(args, { stdout: "pipe", stderr: "pipe" });
  assertExit(result, osName === "windows" ? "echo %PROCESSOR_ARCHITECTURE%" : "uname -m");
  const raw = (result.stdout || "").trim().toLowerCase();
  if (raw === "x86_64" || raw === "amd64" || raw === "x64") {
    return "x64";
  }
  if (raw === "aarch64" || raw === "arm64") {
    return "arm64";
  }
  throw new Error(`Unsupported CPU architecture: ${raw || "(empty)"}`);
}

async function homeDirectory(ctx: WorkflowContext, osName: HostOs): Promise<string> {
  const args =
    osName === "windows"
      ? ["cmd", "/c", "echo %USERPROFILE%"]
      : ["printenv", "HOME"];
  const result = await ctx.run.command(args, { stdout: "pipe", stderr: "pipe" });
  assertExit(result, "resolve home directory");
  const home = (result.stdout || "").trim();
  if (!home) {
    throw new Error("Home directory was empty");
  }
  return home;
}

async function downloadInstallOnlyPython(ctx: WorkflowContext): Promise<string[]> {
  const osName = detectOs(ctx);
  const arch = await detectArch(ctx, osName);
  const triple = PBS_TRIPLES[`${osName}/${arch}`];
  if (!triple) {
    throw new Error(
      `python-build-standalone ${PBS_TAG} has no CPython ${PYTHON_VERSION} install-only archive for ${osName}/${arch}`,
    );
  }
  const fileName = `cpython-${PYTHON_VERSION}+${PBS_TAG}-${triple}-install_only.tar.gz`;
  const url = `https://github.com/astral-sh/python-build-standalone/releases/download/${PBS_TAG}/${fileName}`;
  const home = await homeDirectory(ctx, osName);
  const destDir = ctx.node.path.join(home, ".beolis", "pydev-python", PYTHON_VERSION);
  ctx.node.fs.mkdirSync(destDir, { recursive: true });
  const archive = ctx.node.path.join(destDir, fileName);

  if (osName === "windows") {
    const command =
      "Invoke-WebRequest -Uri " + psQuote(url) + " -OutFile " + psQuote(archive);
    const downloaded = await ctx.run.command(
      ["powershell", "-NoProfile", "-Command", command],
      { cwd: destDir },
    );
    assertExit(downloaded, "download CPython");
  } else {
    const downloaded = await ctx.run.command(["curl", "-fL", "--retry", "3", "-o", archive, url], {
      cwd: destDir,
    });
    assertExit(downloaded, "download CPython");
  }

  const extracted = await ctx.run.command(["tar", "-xzf", archive, "-C", destDir], { cwd: destDir });
  assertExit(extracted, "extract CPython");

  const python =
    osName === "windows"
      ? ctx.node.path.join(destDir, "python", "python.exe")
      : ctx.node.path.join(destDir, "python", "bin", "python3");
  return [python];
}

function psQuote(value: string): string {
  return `'${value.replace(/'/g, "''")}'`;
}
