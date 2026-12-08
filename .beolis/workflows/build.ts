import type { WorkflowCommandExecutionResult, WorkflowContext } from "./types.ts";

/**
 * Override of the builtin Beolis build workflow.
 *
 * Runs Maven install (-DskipTests=true) directly with the bootstrapped toolchain
 * instead of asking an agent to discover the build system. On failure, asks an
 * agent to fix the code, autocommits, and retries up to MAX_ATTEMPTS times.
 */

const MAX_ATTEMPTS = 3;

export async function main(ctx: WorkflowContext): Promise<void> {
  const runBuild = ctx.node.path.join(
    ctx.gitWorktreeDir,
    ".beolis",
    "workflows",
    "py",
    "run_build.py",
  );
  const python = await resolveVenvPython(ctx);

  let lastFailure = "";
  for (let attempt = 1; attempt <= MAX_ATTEMPTS; attempt++) {
    console.log(`Running Maven build (attempt ${attempt}/${MAX_ATTEMPTS})`);
    const result = await ctx.run.command([python, runBuild, ctx.gitWorktreeDir], {
      cwd: ctx.gitWorktreeDir,
      stdout: "pipe",
      stderr: "pipe",
    });

    if (result.exitCode === 0) {
      console.log("Build succeeded");
      return;
    }

    lastFailure = formatFailure(result);
    console.log(`Build failed on attempt ${attempt}/${MAX_ATTEMPTS}`);

    if (attempt === MAX_ATTEMPTS) {
      break;
    }

    const prompt = [
      "The PyDev Maven build failed.",
      "Fix the code so that `mvn install -DskipTests=true --batch-mode` passes.",
      "",
      ctx.ticket.ticketInformation || "",
      "",
      "Failure output:",
      lastFailure,
    ]
      .filter((line) => line !== undefined)
      .join("\n");

    await ctx.run.agent({
      prompt,
      cwd: ctx.gitWorktreeDir,
    });
    await ctx.git.autocommit(`build fix attempt ${attempt}`);
  }

  throw new Error(
    `Build still failing after ${MAX_ATTEMPTS} attempts.\n${lastFailure}`.trim(),
  );
}

export default main;

function formatFailure(result: WorkflowCommandExecutionResult): string {
  const parts = [
    `exitCode=${result.exitCode}`,
    result.stdout ? `stdout:\n${result.stdout}` : "",
    result.stderr ? `stderr:\n${result.stderr}` : "",
  ].filter((part) => part.length > 0);
  return parts.join("\n\n");
}

async function resolveVenvPython(ctx: WorkflowContext): Promise<string> {
  const home = await homeDirectory(ctx);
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
  return unix;
}

async function homeDirectory(ctx: WorkflowContext): Promise<string> {
  try {
    const osRelease = ctx.node.fs.readFileSync("/etc/os-release", "utf8");
    if (osRelease && osRelease.length > 0) {
      const result = await ctx.run.command(["printenv", "HOME"], { stdout: "pipe", stderr: "pipe" });
      return (result.stdout || "").trim() || ".";
    }
  } catch (_err) {
    // not linux
  }
  try {
    const plist = ctx.node.fs.readFileSync("/System/Library/CoreServices/SystemVersion.plist", "utf8");
    if (plist && plist.length > 0) {
      const result = await ctx.run.command(["printenv", "HOME"], { stdout: "pipe", stderr: "pipe" });
      return (result.stdout || "").trim() || ".";
    }
  } catch (_err) {
    // not mac
  }
  const result = await ctx.run.command(["cmd", "/c", "echo %USERPROFILE%"], {
    stdout: "pipe",
    stderr: "pipe",
  });
  return (result.stdout || "").trim() || ".";
}
