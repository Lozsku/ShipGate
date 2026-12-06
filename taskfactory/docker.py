"""Docker helpers: render the task Dockerfile, build it, run scripts in it.

Sandbox support: some build machines sit behind a TLS-intercepting proxy that
containers cannot reach by default (our development sandbox was one). If
TASKFACTORY_SANDBOX_CA (path to a CA bundle) and optionally
TASKFACTORY_SANDBOX_PROXY (an https proxy URL reachable from containers) are
set, the pipeline's *own* builds add a few lines that trust that CA and use that
proxy. The Dockerfiles written into task packages never contain these lines.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from .util import log, run


def render_dockerfile(cfg: dict) -> str:
    env = cfg["environment"]
    repo = cfg["repo"]
    packages = " ".join(env["system_packages"])
    return f"""\
# Environment for {repo['name']} at {repo['base_ref']} ({repo['base_commit']}).
# Only the base commit is fetched, so no later upstream history is present.
FROM {env['base_image']}

RUN apt-get update \\
    && apt-get install -y --no-install-recommends {packages} \\
    && rm -rf /var/lib/apt/lists/*

ARG REPO_URL={repo['url']}
ARG BASE_COMMIT={repo['base_commit']}

RUN git init -q /app \\
    && cd /app \\
    && git remote add origin "$REPO_URL" \\
    && git fetch -q --depth 1 origin "$BASE_COMMIT" \\
    && git checkout -q FETCH_HEAD \\
    && test "$(git rev-parse HEAD)" = "$BASE_COMMIT" \\
    && git config --global --add safe.directory /app \\
    && git config --global user.email "task@example.invalid" \\
    && git config --global user.name "task"

WORKDIR /app

RUN {env['install_command']}
"""


def sandbox_overlay(dockerfile: str, context_dir: Path) -> str:
    """Return the Dockerfile with sandbox CA/proxy lines, if configured."""
    ca = os.environ.get("TASKFACTORY_SANDBOX_CA")
    if not ca:
        return dockerfile
    shutil.copy(ca, context_dir / "sandbox-ca.crt")
    proxy = os.environ.get("TASKFACTORY_SANDBOX_PROXY", "")
    extra = [
        "COPY sandbox-ca.crt /usr/local/share/ca-certificates/sandbox-ca.crt",
        "ENV SSL_CERT_FILE=/usr/local/share/ca-certificates/sandbox-ca.crt "
        "PIP_CERT=/usr/local/share/ca-certificates/sandbox-ca.crt "
        "GIT_SSL_CAINFO=/usr/local/share/ca-certificates/sandbox-ca.crt",
    ]
    if proxy:
        extra += [f"ARG HTTPS_PROXY={proxy}", f"ARG https_proxy={proxy}"]
    lines = dockerfile.splitlines()
    idx = next(i for i, line in enumerate(lines) if line.startswith("FROM "))
    return "\n".join(lines[: idx + 1] + extra + lines[idx + 1 :]) + "\n"


def build_image(cfg: dict, tag: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        ctx = Path(tmp)
        (ctx / "Dockerfile").write_text(sandbox_overlay(render_dockerfile(cfg), ctx))
        log(f"docker build {tag}")
        run(["docker", "build", "-q", "-t", tag, str(ctx)], timeout=1800)


def image_exists(tag: str) -> bool:
    return run(["docker", "image", "inspect", tag], check=False).returncode == 0


def run_script(image: str, script: str, mounts: dict[Path, str] | None = None,
               timeout: float = 1800) -> tuple[int, str]:
    """Run a bash script in a throwaway container with no network access."""
    cmd = ["docker", "run", "--rm", "--network", "none"]
    for host, target in (mounts or {}).items():
        cmd += ["-v", f"{Path(host).resolve()}:{target}"]
    cmd += [image, "bash", "-c", script]
    proc = run(cmd, check=False, timeout=timeout)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
