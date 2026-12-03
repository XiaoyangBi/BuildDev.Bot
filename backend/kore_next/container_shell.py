"""Run approved workspace commands in a disposable local Podman or Docker container."""
from __future__ import annotations

import asyncio
import csv
import io
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from .sandbox import ProcessResult, SandboxError


DEFAULT_IMAGE = "docker.io/library/python:3.12-slim"


def _query(args: list[str]) -> str:
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=4,
                            encoding="utf-8", errors="replace", check=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return result.stdout.strip()


def _local_cli(engine: str, cli: str) -> list[str]:
    if engine == "docker":
        endpoint = os.getenv("DOCKER_HOST", "") if not os.getenv("DOCKER_CONTEXT") else ""
        if not endpoint:
            endpoint = _query([cli, "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"])
        if endpoint.startswith(("unix:///", "npipe:////./pipe/")):
            return [cli, "--host", endpoint]
    elif sys.platform.startswith("linux"):
        return [cli, "--remote=false"]
    else:
        for connection in json.loads(_query([cli, "system", "connection", "list", "--format", "json"])) or []:
            address = urlsplit(connection["URI"])
            if connection.get("Default") and address.hostname in {"localhost", "127.0.0.1", "::1"}:
                return [cli, "--connection", connection["Name"]]
    raise ValueError("A local container connection is required")


@dataclass(frozen=True)
class ContainerShell:
    engine: str
    cli: tuple[str, ...]
    image: str

    async def run(self, workspace: Path, command: str, timeout: float) -> ProcessResult:
        name = "builddev-shell-" + uuid4().hex
        mount = io.StringIO()
        csv.writer(mount).writerow(["type=bind", "src=" + str(workspace.resolve(strict=True)), "dst=/workspace"])
        uid = (os.getuid() or 65534) if hasattr(os, "getuid") else 65534
        gid = (os.getgid() or 65534) if hasattr(os, "getgid") else 65534
        userns = [f"--userns=keep-id:uid={uid},gid={gid}"] if self.engine == "podman" else []
        # Both CLIs can implicitly copy the user's proxy configuration into containers.
        proxy = [flag for key in ("http_proxy", "https_proxy", "all_proxy", "no_proxy", "ftp_proxy")
                 for alias in (key, key.upper()) for flag in ("--env", alias + "=")]
        args = [*self.cli, "run", "--rm", "--pull=never", "--name", name, "--network=none",
                "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                "--pids-limit=64", "--memory=512m", "--cpus=1", "--log-driver=none",
                *userns, *proxy, "--user", f"{uid}:{gid}", "--tmpfs", "/tmp:rw,nosuid,nodev,size=64m,mode=1777",
                "--mount", mount.getvalue().rstrip("\r\n"), "--workdir=/workspace", "--env", "HOME=/tmp",
                "--entrypoint=/bin/sh", self.image, "-c", command]
        process = await asyncio.create_subprocess_exec(
            *args, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

        async def tail(stream):
            data = bytearray()
            while chunk := await stream.read(16384):
                data.extend(chunk)
                del data[:-40000]
            return data.decode("utf-8", errors="replace")

        try:
            async with asyncio.timeout(timeout):
                stdout, stderr = await asyncio.gather(tail(process.stdout), tail(process.stderr))
                status = await process.wait()
        except (TimeoutError, asyncio.CancelledError) as exc:
            if process.returncode is None:
                process.kill()
            # Terminating the CLI alone leaves the workload alive in the engine.
            await asyncio.to_thread(subprocess.run, [*self.cli, "rm", "-f", name], capture_output=True,
                                    timeout=12, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            await process.communicate()
            if isinstance(exc, TimeoutError):
                raise SandboxError(f"Sandbox command timed out after {timeout:g}s") from exc
            raise
        return ProcessResult(status, stdout, stderr)


@lru_cache(maxsize=4)
def _discover(preference: str, image: str, interval: int) -> ContainerShell | None:
    for engine in ("podman", "docker") if preference == "auto" else (preference,):
        if engine not in {"podman", "docker"} or not (path := shutil.which(engine)):
            continue
        try:
            cli = _local_cli(engine, path)
            if _query([*cli, "image", "inspect", "--format", "{{.Os}}", image]) == "linux":
                return ContainerShell(engine, tuple(cli), image)
        except (OSError, subprocess.SubprocessError, ValueError, KeyError):
            continue
    return None


async def discover() -> ContainerShell | None:
    return await asyncio.to_thread(_discover, os.getenv("KORENEXT_SANDBOX_ENGINE", "auto"),
                                   os.getenv("KORENEXT_SANDBOX_IMAGE", DEFAULT_IMAGE), int(time.monotonic() // 20))
