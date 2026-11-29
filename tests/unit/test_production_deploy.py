"""Exercise deployment failure boundaries without touching Docker or production."""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/deploy-production.sh"
COMMIT = "a" * 40


@pytest.mark.parametrize(
    ("scenario", "returncode", "stops", "starts"),
    [
        ("success", 0, True, True),
        ("stale", 0, False, False),
        ("dirty", 1, False, False),
        ("build-fails", 1, False, False),
        ("postgres-start-fails", 1, True, False),
        ("migration-fails", 1, True, False),
    ],
)
def test_deployment_boundaries(
    tmp_path: Path, scenario: str, returncode: int, *, stops: bool, starts: bool
) -> None:
    checkout = tmp_path / "checkout"
    (checkout / ".git").mkdir(parents=True)
    (checkout / ".env").write_text("TEST_ONLY=1\n")
    commands = tmp_path / "bin"
    commands.mkdir()
    log = tmp_path / "docker.log"
    stubs = {
        "git": """#!/bin/bash
case "$1 $2" in
  'remote get-url') echo https://github.com/losogudok/remnawave-minishop.git;;
  'branch --show-current') echo main;;
  'status --porcelain') if [[ $SCENARIO == dirty ]]; then echo ' M tracked'; fi;;
  'rev-parse origin/main')
    if [[ $SCENARIO == stale ]]; then printf '%040d\\n' 0; else echo "$COMMIT"; fi;;
  'rev-parse HEAD') echo "$COMMIT";;
  'merge --ff-only') printf 'updated\\n' > "$PWD/merged-file.py";;
esac
exit 0
""",
        "df": (
            "#!/bin/bash\nprintf 'Filesystem 1024-blocks Used Available Capacity Mounted\\n"
            "mock 99999999 0 99999999 0%% /\\n'\n"
        ),
        "docker": """#!/bin/bash
if [[ $2 == build ]]; then
  echo "COMPOSE_BAKE=${COMPOSE_BAKE:-unset} $*" >> "$COMMAND_LOG"
  if [[ $SCENARIO == build-fails ]]; then exit 1; fi
  exit 0
fi
echo "$*" >> "$COMMAND_LOG"
if [[ $2 == up && $* == *" postgres" ]]; then
  if [[ $SCENARIO == postgres-start-fails ]]; then exit 1; fi
fi
if [[ $2 == run ]]; then
  for arg in "$@"; do
    if [[ $arg == --no-build ]]; then
      echo 'unknown flag: --no-build' >&2
      exit 1
    fi
  done
  if [[ $SCENARIO == migration-fails ]]; then exit 1; fi
fi
if [[ $2 == exec ]]; then
  cat >/dev/null
  echo 'mock-database-dump'
fi
exit 0
""",
    }
    for name, contents in stubs.items():
        executable = commands / name
        executable.write_text(contents)
        executable.chmod(0o700)
    result = subprocess.run(
        ["bash", "-s", "--", COMMIT],
        input=SCRIPT.read_text(),
        env={
            **os.environ,
            "PATH": f"{commands}:{os.environ['PATH']}",
            "DEPLOY_DIR": str(checkout),
            "SCENARIO": scenario,
            "COMMIT": COMMIT,
            "COMMAND_LOG": str(log),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == returncode, result.stdout + result.stderr
    calls = log.read_text() if log.exists() else ""
    postgres_up = (
        "compose up -d --no-build --no-recreate --pull missing --wait --wait-timeout 60 postgres"
    )
    app_up = "compose up -d --no-build --pull never --wait --wait-timeout 180"
    assert ("compose stop backend worker" in calls) == stops
    assert (postgres_up in calls) == stops
    assert (app_up in calls) == starts
    if scenario == "postgres-start-fails":
        assert "compose exec" not in calls
        assert "compose run" not in calls
    if starts:
        assert f"Deployed {COMMIT}" in result.stdout
        assert "COMPOSE_BAKE=false compose build backend" in calls
        assert "COMPOSE_BAKE=false compose build worker" in calls
        assert "COMPOSE_BAKE=false compose build frontend" in calls
        assert "compose build migrate" not in calls
        assert calls.index("COMPOSE_BAKE=false compose build backend") < calls.index(
            "COMPOSE_BAKE=false compose build worker"
        )
        assert calls.index("COMPOSE_BAKE=false compose build worker") < calls.index(
            "COMPOSE_BAKE=false compose build frontend"
        )
        assert calls.index("COMPOSE_BAKE=false compose build frontend") < calls.index(
            "compose stop"
        )
        assert calls.index("compose stop") < calls.index(postgres_up)
        assert calls.index(postgres_up) < calls.index("compose exec")
        assert calls.index("compose exec") < calls.index("compose run")
        assert calls.index("compose run") < calls.index(app_up)
        assert (checkout / "merged-file.py").stat().st_mode & 0o044 == 0o044
        backups = list((checkout / "backups").iterdir())
        assert len(backups) == 1
        assert backups[0].stat().st_mode & 0o077 == 0
        assert (backups[0] / "env").stat().st_mode & 0o077 == 0
        assert (backups[0] / "database.dump").stat().st_mode & 0o077 == 0
