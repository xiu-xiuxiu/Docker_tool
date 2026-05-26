from __future__ import annotations

import json
import shutil
import subprocess

from .helpers import normalize_docker_error


class DockerCommandError(RuntimeError):
    pass


class DockerService:
    def __init__(self) -> None:
        self.console_writer = None

    def set_console_writer(self, console_writer: object | None) -> None:
        self.console_writer = console_writer

    def resolve_command(self) -> list[str]:
        wsl_path = shutil.which("wsl") or shutil.which("wsl.exe")
        if not wsl_path:
            raise DockerCommandError("未找到 WSL。请先安装并启用 WSL 后再运行此工具。")

        return [wsl_path, "--", "docker"]

    def run(self, *args: str) -> str:
        command = [*self.resolve_command(), *args]
        if self.console_writer is not None:
            self.console_writer.write_line(f"> {' '.join(command)}")
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        except OSError as exc:
            raise DockerCommandError(str(exc)) from exc

        if completed.returncode != 0:
            message = completed.stderr.strip() or completed.stdout.strip() or "Docker 命令执行失败"
            if self.console_writer is not None:
                self.console_writer.write_line(message)
            raise DockerCommandError(normalize_docker_error(message))

        if self.console_writer is not None:
            output = completed.stdout.strip()
            if output:
                self.console_writer.write_line(output)

        return completed.stdout

    def list_containers(self) -> list[dict[str, str]]:
        output = self.run("ps", "-a", "--format", "{{json .}}")
        containers: list[dict[str, str]] = []

        for line in output.splitlines():
            line = line.strip()
            if not line:
                continue
            payload = json.loads(line)
            containers.append(
                {
                    "id": payload.get("ID", ""),
                    "name": payload.get("Names", ""),
                    "image": payload.get("Image", ""),
                    "ports": payload.get("Ports", ""),
                    "status": payload.get("Status", ""),
                    "state": payload.get("State", ""),
                }
            )

        return containers

    def start_container(self, container_name: str) -> str:
        started = self.run("start", container_name)
        return started.strip() or container_name

    def stop_container(self, container_name: str) -> str:
        stopped = self.run("stop", container_name)
        return stopped.strip() or container_name

    def get_container(self, container_name: str) -> dict[str, str] | None:
        for container in self.list_containers():
            if container["name"] == container_name:
                return container
        return None

    def open_container_shell(self, container_name: str) -> None:
        wsl_command = subprocess.list2cmdline([*self.resolve_command(), "exec", "-it", container_name, "bash"])
        fallback_command = subprocess.list2cmdline([*self.resolve_command(), "exec", "-it", container_name, "sh"])
        safe_container_name = container_name.replace("'", "''")
        script = (
            f"$Host.UI.RawUI.WindowTitle = '容器终端 - {safe_container_name}'; "
            f"{wsl_command}; "
            f"if ($LASTEXITCODE -ne 0) {{ {fallback_command} }}"
        )
        try:
            subprocess.Popen(
                ["powershell.exe", "-NoExit", "-Command", script],
                creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
            )
        except OSError as exc:
            raise DockerCommandError(f"无法打开容器终端: {exc}") from exc

    def open_docker_group_fix_terminal(self) -> None:
        wsl_path = shutil.which("wsl") or shutil.which("wsl.exe")
        if not wsl_path:
            raise DockerCommandError("未找到 WSL。请先安装并启用 WSL 后再运行此工具。")

        history_script = (
            "printf '\nDocker 权限修复命令已准备好。\\n'; "
            "printf '请复制或手动输入下面两条命令，并逐条执行：\\n\\n'; "
            "printf 'sudo usermod -aG docker $USER\\n'; "
            "printf 'newgrp docker\\n\\n'; "
            "printf '执行完成后，请完全关闭当前 WSL 会话，再重新打开本工具。\\n\\n'; "
            "exec bash -i"
        )
        try:
            subprocess.Popen(
                [wsl_path, "bash", "-lc", history_script],
                creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
            )
        except OSError as exc:
            raise DockerCommandError(f"无法打开修复终端: {exc}") from exc