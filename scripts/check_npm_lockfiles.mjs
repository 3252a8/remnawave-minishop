import { execFileSync, spawn } from "node:child_process";
import { copyFile, mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join, relative, resolve, sep } from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const repositoryRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const projectNames = ["frontend", "docs-site"];
const rootPackage = JSON.parse(
  await readFile(join(repositoryRoot, "package.json"), "utf8"),
);
const command = process.platform === "win32" ? (process.env.ComSpec ?? "cmd.exe") : "npm";
const prefix = process.platform === "win32" ? ["/d", "/s", "/c", "npm"] : [];
const npmVersion = execFileSync(command, [...prefix, "--version"], {
  encoding: "utf8",
}).trim();
if (`npm@${npmVersion}` !== rootPackage.packageManager) {
  throw new Error(
    `Expected ${rootPackage.packageManager}, found npm@${npmVersion}. Run npm install --global ${rootPackage.packageManager}.`,
  );
}

function selectedProjects(arguments_) {
  if (arguments_.length === 0) return projectNames;

  const selected = projectNames.filter((projectName) =>
    arguments_.some((argument) => {
      const pathFromRoot = relative(
        repositoryRoot,
        resolve(repositoryRoot, argument),
      );
      return (
        pathFromRoot === projectName ||
        pathFromRoot.startsWith(`${projectName}${sep}`)
      );
    }),
  );
  return selected.length > 0 ? selected : projectNames;
}

function run(command, arguments_, options) {
  return new Promise((resolvePromise, rejectPromise) => {
    const child = spawn(command, arguments_, { ...options, stdio: "inherit" });
    child.once("error", rejectPromise);
    child.once("exit", (code, signal) => {
      if (code === 0) {
        resolvePromise();
        return;
      }
      const detail = signal ? `signal ${signal}` : `exit code ${code}`;
      rejectPromise(new Error(`${command} failed with ${detail}`));
    });
  });
}

async function checkProject(projectName) {
  const projectRoot = join(repositoryRoot, projectName);
  const packageJsonPath = join(projectRoot, "package.json");
  const lockfilePath = join(projectRoot, "package-lock.json");
  const packageJson = JSON.parse(await readFile(packageJsonPath, "utf8"));
  if (packageJson.packageManager !== rootPackage.packageManager) {
    throw new Error(
      `${projectName}/package.json must use ${rootPackage.packageManager} from the root package.json`,
    );
  }
  const temporaryRoot = await mkdtemp(
    join(tmpdir(), `minishop-${projectName}-lockfile-`),
  );
  const npmArguments = [
    ...prefix,
    "ci",
    "--strict-peer-deps",
    "--dry-run",
    "--ignore-scripts",
    "--no-audit",
    "--no-fund",
    "--loglevel=error",
    "--silent",
  ];

  try {
    await copyFile(packageJsonPath, join(temporaryRoot, "package.json"));
    await copyFile(lockfilePath, join(temporaryRoot, "package-lock.json"));
    console.log(
      `Checking ${projectName}/package-lock.json with npm ${npmVersion}...`,
    );
    await run(command, npmArguments, {
      cwd: temporaryRoot,
      env: { ...process.env, npm_config_update_notifier: "false" },
    });
  } catch (error) {
    console.error(
      `\n${projectName}/package-lock.json is not synchronized with package.json.`,
    );
    console.error(
      `Regenerate it with npm ${npmVersion}: cd ${projectName} && npm install --package-lock-only --ignore-scripts --no-audit --no-fund`,
    );
    throw error;
  } finally {
    await rm(temporaryRoot, { recursive: true, force: true });
  }
}

for (const projectName of selectedProjects(process.argv.slice(2))) {
  await checkProject(projectName);
}

console.log("npm lockfiles are synchronized.");
