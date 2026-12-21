import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from prreview.web.config import ENV_VARS

ROOT = Path(__file__).resolve().parent.parent
DOCKERFILE = (ROOT / "Dockerfile").read_text()
RENDER = yaml.safe_load((ROOT / "render.yaml").read_text())
DEPLOY = (ROOT / "docs" / "DEPLOY.md").read_text()


# ---- Dockerfile (inspected as text: this project never starts Docker in tests) -------------------------------------------------

def test_dockerfile_is_slim_pinned_non_root_and_takes_port_from_env():
    assert re.search(r"^FROM python:3\.\d+-slim", DOCKERFILE, re.M) and ":latest" not in DOCKERFILE
    users = re.findall(r"^USER\s+(\S+)", DOCKERFILE, re.M)
    assert users and users[-1] not in ("root", "0")
    assert 'CMD ["python", "-m", "prreview.web"]' in DOCKERFILE and "PORT" in DOCKERFILE
    assert "--no-cache-dir" in DOCKERFILE and "HEALTHCHECK" in DOCKERFILE


def test_dockerfile_copies_only_what_the_demo_needs_and_no_env_files():
    copies = re.findall(r"^COPY\s+(.+)$", DOCKERFILE, re.M)
    joined = "\n".join(copies)
    for needed in ("prreview", "bench/data", "docs/results/bench-mock.json", "docs/results/quality-mock.json", "requirements.txt"):
        assert needed in joined, needed
    assert ".env" not in joined and "COPY . " not in DOCKERFILE
    ign = (ROOT / ".dockerignore").read_text()
    for pat in (".env", ".git", ".venv"):
        assert pat in ign


def test_files_the_dockerfile_copies_exist():
    for line in re.findall(r"^COPY\s+(?!--)(.+)$", DOCKERFILE, re.M):
        *srcs, _dest = line.split()
        for s in srcs:
            assert (ROOT / s).exists(), s


# ---- render.yaml ---------------------------------------------------------------------------------------------------------------

def test_render_blueprint_shape_health_check_and_docker_runtime():
    svc = RENDER["services"][0]
    assert svc["type"] == "web" and svc["runtime"] == "docker" and svc["healthCheckPath"] == "/health"
    assert svc["dockerfilePath"] == "./Dockerfile"


def test_render_env_vars_exist_in_config_and_docs_and_secrets_are_sync_false_without_values():
    env = RENDER["services"][0]["envVars"]
    keys = [e["key"] for e in env]
    assert len(keys) == len(set(keys))
    for e in env:
        assert e["key"] in ENV_VARS, e["key"]
        assert e["key"] in DEPLOY, e["key"]
        secret = ENV_VARS[e["key"]][1]
        if secret:
            assert e.get("sync") is False and "value" not in e, e["key"]
    assert next(e for e in env if e["key"] == "REVIEWER_BACKEND")["value"] == "mock"       # the public default is the mock
    assert "PORT" not in keys                                                              # Render injects PORT itself


def test_every_config_variable_is_documented_in_deploy_md():
    for name in ENV_VARS:
        assert name in DEPLOY, name


def test_check_env_vars_script_passes_on_the_repo_and_catches_problems(tmp_path):
    ok = subprocess.run([sys.executable, "scripts/check_env_vars.py"], cwd=ROOT, capture_output=True, text=True)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    bad = tmp_path / "render.yaml"
    bad.write_text(yaml.safe_dump({"services": [{"type": "web", "envVars": [{"key": "GATEWAY_API_KEY", "value": "x" * 30}, {"key": "NOT_A_SETTING", "value": "1"}]}]}))
    r = subprocess.run([sys.executable, "scripts/check_env_vars.py", "--render", str(bad)], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 1 and "NOT_A_SETTING" in r.stdout and "GATEWAY_API_KEY" in r.stdout


def test_deploy_doc_has_exact_steps_and_a_troubleshooting_table():
    for needle in ("| Symptom |", "CORS", "PORT", "cold start", "429", "GATEWAY_URL", "scripts/predeploy_check.sh", "scripts/postdeploy_check.sh", "render.yaml"):
        assert needle.lower() in DEPLOY.lower(), needle


# ---- scripts -------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["predeploy_check.sh", "postdeploy_check.sh", "run_real_bench.sh"])
def test_scripts_are_executable_and_valid_bash(name):
    p = ROOT / "scripts" / name
    assert p.stat().st_mode & stat.S_IXUSR
    assert subprocess.run(["bash", "-n", str(p)]).returncode == 0


def test_predeploy_quick_mode_passes_here_and_prints_a_table():
    p = subprocess.run(["bash", "scripts/predeploy_check.sh", "--quick"], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stdout + p.stderr
    for name in ("env vars", "secret scan", "dockerfile non-root", "no .env tracked"):
        assert re.search(rf"PASS\s+{name}", p.stdout), (name, p.stdout)
    assert "FAIL" not in p.stdout


def test_predeploy_fails_when_a_dockerfile_runs_as_root(tmp_path):
    bad = tmp_path / "Dockerfile"
    bad.write_text("FROM python:3.13-slim\nCMD [\"python\"]\n")
    p = subprocess.run(["bash", "scripts/predeploy_check.sh", "--quick"], cwd=ROOT, capture_output=True, text=True, env={**__import__("os").environ, "PREDEPLOY_DOCKERFILE": str(bad)}, timeout=120)
    assert p.returncode == 1 and re.search(r"FAIL\s+dockerfile non-root", p.stdout)
