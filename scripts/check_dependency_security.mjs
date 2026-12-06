import { execFileSync, spawnSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { mkdir, mkdtemp, realpath, rm, unlink } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { repositoryRoot, run } from "./test_runtime.mjs";

const trivyImage =
  "docker.io/aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36";
const trivyOptions = [
  "--cache-dir", "/scan/cache",
  "--db-repository", "ghcr.io/aquasecurity/trivy-db:2",
  "--no-progress",
  "--scanners", "vuln",
  "--severity", "CRITICAL,HIGH",
  "--exit-code", "1",
];
const roles = ["backend", "worker", "frontend"];

async function main() {
  const tree = execFileSync("git", ["write-tree"], {
    cwd: repositoryRoot,
    encoding: "utf8",
  }).trim();
  const tempRoot = await realpath(tmpdir());
  const workDir = await mkdtemp(join(tempRoot, "minishop-dependency-scan-"));
  const source = join(workDir, "source");
  const archive = join(workDir, "staged.tar");
  const imageArchive = join(workDir, "image.tar");
  const localTag = `precommit-${randomUUID()}`;
  const images = roles.map((role) => `3252a8/remnawave-minishop-${role}:${localTag}`);
  const scan = (kind, ...target) =>
    run("docker", [
      "run", "--rm",
      "--mount", `type=bind,source=${workDir},target=/scan`,
      trivyImage, kind, ...trivyOptions, ...target,
    ]);

  try {
    await mkdir(source);
    await run("git", ["archive", "--format=tar", "--output", archive, tree]);
    await run("tar", ["-xf", "-"], { cwd: source, inputPath: archive });
    await unlink(archive);
    await scan("fs", "/scan/source");

    await run("docker", [
      "buildx", "bake", "--load", "--pull", "--provenance=false", "--sbom=false",
      "--file", "deploy/docker/images.hcl",
      "--set", "*.args.VERSION_SOURCE=ci",
      "--set", `*.args.REMNAWAVE_MINISHOP_APK_REFRESH=${localTag}`,
    ], {
      cwd: source,
      env: { ...process.env, CANDIDATE_TAG: "", CACHE_SUFFIX: "", LOCAL_TAG: localTag },
    });

    for (const image of images) {
      console.log(`Scanning ${image}`);
      await run("docker", ["image", "save", "--output", imageArchive, image]);
      await scan("image", "--input", "/scan/image.tar");
      await unlink(imageArchive);
    }
  } finally {
    spawnSync("docker", ["image", "rm", ...images], { stdio: "ignore", windowsHide: true });
    if (dirname(await realpath(workDir)) === tempRoot) {
      await rm(workDir, { recursive: true, force: true });
    }
  }
}

main().catch((error) => {
  console.error(`Dependency security check failed: ${error.message}`);
  process.exitCode = error.exitCode ?? 1;
});
