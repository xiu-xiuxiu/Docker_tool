from __future__ import annotations

import json
import re
import shutil
import subprocess
import time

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

    def decode_output(self, payload: bytes) -> str:
        if not payload:
            return ""

        candidates: list[str] = []
        for encoding in ("utf-8", "utf-8-sig", "gb18030", "cp936"):
            try:
                decoded = payload.decode(encoding)
                candidates.append(self.repair_mojibake_text(decoded))
            except UnicodeDecodeError:
                continue

        if not candidates:
            candidates.append(self.repair_mojibake_text(payload.decode("utf-8", errors="replace")))

        return max(candidates, key=self.score_decoded_text)

    def repair_mojibake_text(self, text: str) -> str:
        cleaned = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text).replace("\x00", "")
        candidates = [cleaned]

        for source_encoding in ("latin1", "cp1252"):
            for target_encoding in ("utf-8", "gb18030"):
                try:
                    repaired = cleaned.encode(source_encoding).decode(target_encoding)
                except (UnicodeEncodeError, UnicodeDecodeError):
                    continue
                candidates.append(repaired)

        return max(candidates, key=self.score_decoded_text)

    def score_decoded_text(self, text: str) -> int:
        chinese_chars = sum(1 for char in text if "\u4e00" <= char <= "\u9fff")
        printable_chars = sum(1 for char in text if char.isprintable() or char in "\r\n\t")
        replacement_chars = text.count("�")
        suspicious_tokens = sum(text.count(token) for token in ("鍚", "浠", "銆", "鈥", "锟", "Ã", "Ð", "æ", "ç", "å"))
        return printable_chars + chinese_chars * 3 - replacement_chars * 10 - suspicious_tokens * 6

    def run(self, *args: str) -> str:
        command = [*self.resolve_command(), *args]
        if self.console_writer is not None:
            self.console_writer.write_line(f"> {' '.join(command)}")
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                check=False,
            )
        except OSError as exc:
            raise DockerCommandError(str(exc)) from exc

        stdout_text = self.decode_output(completed.stdout)
        stderr_text = self.decode_output(completed.stderr)

        if completed.returncode != 0:
            message = stderr_text.strip() or stdout_text.strip() or "Docker 命令执行失败"
            if self.console_writer is not None:
                self.console_writer.write_line(message)
            raise DockerCommandError(normalize_docker_error(message))

        if self.console_writer is not None:
            output = stdout_text.strip()
            if output:
                self.console_writer.write_line(output)

        return stdout_text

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

    def inspect_container(self, container_name: str) -> dict[str, object]:
        output = self.run("inspect", container_name)
        payload = json.loads(output)
        if not isinstance(payload, list) or not payload:
            raise DockerCommandError(f"无法读取容器 {container_name} 的详情")
        inspected = payload[0]
        if not isinstance(inspected, dict):
            raise DockerCommandError(f"容器 {container_name} 的详情格式无效")
        return inspected

    def get_container_logs(self, container_name: str, tail: int = 200) -> str:
        return self.run("logs", "--tail", str(tail), container_name).strip()

    def start_container(self, container_name: str) -> str:
        started = self.run("start", container_name)
        return started.strip() or container_name

    def stop_container(self, container_name: str) -> str:
        stopped = self.run("stop", container_name)
        return stopped.strip() or container_name

    def restart_container(self, container_name: str) -> str:
        restarted = self.run("restart", container_name)
        return restarted.strip() or container_name

    def batch_start_containers(self, container_names: list[str]) -> list[dict[str, object]]:
        return self.run_batch_operation(container_names, self.start_container)

    def batch_stop_containers(self, container_names: list[str]) -> list[dict[str, object]]:
        return self.run_batch_operation(container_names, self.stop_container)

    def batch_restart_containers(self, container_names: list[str]) -> list[dict[str, object]]:
        return self.run_batch_operation(container_names, self.restart_container)

    def run_batch_operation(self, container_names: list[str], operation: callable) -> list[dict[str, object]]:
        results: list[dict[str, object]] = []
        for container_name in container_names:
            started_at = time.perf_counter()
            try:
                result = operation(container_name)
                results.append(
                    {
                        "name": container_name,
                        "ok": True,
                        "result": result,
                        "elapsed_seconds": time.perf_counter() - started_at,
                    }
                )
            except DockerCommandError as exc:
                results.append(
                    {
                        "name": container_name,
                        "ok": False,
                        "error": str(exc),
                        "elapsed_seconds": time.perf_counter() - started_at,
                    }
                )
        return results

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