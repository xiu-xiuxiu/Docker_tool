from __future__ import annotations

from datetime import datetime
import re

from .constants import DOCKER_GROUP_FIX_COMMAND, STATE_LABELS, TIME_UNIT_LABELS


def normalize_docker_error(message: str) -> str:
    lowered = message.lower()

    if any(keyword in lowered for keyword in ("context deadline exceeded", "deadline exceeded", "i/o timeout", "timed out", "timeout")):
        return "读取 Docker 数据超时。通常是首次唤醒 WSL 或 Docker 过慢导致的；工具已自动重试。请先稍等片刻，再点击“重新读取”。"

    if "permission denied while trying to connect to the docker api" in lowered:
        return (
            "WSL 中当前用户还不在 docker 用户组里，暂时无法继续使用本工具。\n\n"
            "请先在 WSL 终端里把当前用户加入 docker 组，再重新打开本工具：\n\n"
            "sudo usermod -aG docker $USER\n"
            "newgrp docker\n\n"
            "执行完成后，请完全关闭当前 WSL 会话，再重新打开 WSL，必要时重启 Windows 后再启动本工具。\n\n"
            "如果执行后仍然失败，请再检查 Docker 服务是否已经启动。"
        )

    if "cannot connect to the docker daemon" in lowered:
        return "Docker daemon 未启动，请先启动 Docker 后再重试。"

    if "executable file not found" in lowered or "not found" in lowered:
        return "WSL 中未找到 docker 命令，请确认 Docker 已安装在默认 WSL 环境中。"

    if "windows subsystem for linux has no installed distributions" in lowered or "wsl has no installed distributions" in lowered:
        return "未检测到可用的 WSL 发行版。请先安装并初始化一个 WSL 发行版，然后再运行本工具。"

    if "wsl is not supported with your current machine configuration" in lowered or "please enable the virtual machine platform windows feature" in lowered:
        return "当前系统中的 WSL 环境不可用。请先启用 WSL 和 Virtual Machine Platform 功能，并重启系统后再运行本工具。"

    if "the system cannot find the path specified" in lowered and "wsl" in lowered:
        return "当前系统中的 WSL 环境异常。请先确认 WSL 已正确安装并可在终端中正常运行。"

    return message


def format_elapsed_seconds(seconds: float) -> str:
    if seconds < 1:
        return f"{seconds * 1000:.0f} 毫秒"
    if seconds < 10:
        return f"{seconds:.1f} 秒"
    return f"{seconds:.0f} 秒"


def get_error_panel_content(message: str) -> tuple[str, str, str | None]:
    if "docker 用户组" in message:
        detail = (
            "当前 WSL 用户还没有加入 docker 组，因此本工具暂时无法读取容器列表。\n\n"
            "请打开修复终端，按提示依次执行下面两条命令，然后完全关闭并重新打开 WSL，再回到本工具点击“重新读取”。"
        )
        return "当前无法读取 Docker 容器", detail, DOCKER_GROUP_FIX_COMMAND

    if "Docker daemon 未启动" in message:
        detail = "Docker 服务当前没有启动。请先启动 Docker，再回到本工具点击“重新读取”。"
        return "当前无法读取 Docker 容器", detail, None

    if "未找到 docker 命令" in message:
        detail = "默认 WSL 环境里没有可用的 docker 命令。请先确认 WSL 内已安装 Docker，并能在终端中直接执行 docker。"
        return "当前无法读取 Docker 容器", detail, None

    if "未检测到可用的 WSL 发行版" in message:
        detail = "当前系统里没有可用的 WSL 发行版，因此工具无法通过 WSL 调用 Docker。请先安装并初始化一个发行版，再重新打开工具。"
        return "工具加载失败", detail, None

    if "当前系统中的 WSL 环境不可用" in message:
        detail = "当前机器上的 WSL 功能还不能正常工作。请先启用 WSL 和 Virtual Machine Platform，并在重启后确认 wsl 命令可用。"
        return "工具加载失败", detail, None

    if "当前系统中的 WSL 环境异常" in message or "未找到 WSL" in message:
        detail = "当前无法正常调用 WSL，因此工具无法加载容器列表。请先确认 wsl 命令可在终端中正常运行，再重新打开工具。"
        return "工具加载失败", detail, None

    return "当前无法读取 Docker 容器", message, None


def format_inspect_timestamp(value: object) -> str:
    text = str(value or "").strip()
    if not text or text.startswith("0001-01-01"):
        return "未知"

    normalized = text.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return text.replace("T", " ")

    return parsed.strftime("%Y-%m-%d %H:%M:%S")


def get_container_exit_reason(inspect_data: dict[str, object] | None) -> str:
    if not inspect_data:
        return "未拿到容器 inspect 信息。"

    state = inspect_data.get("State")
    if not isinstance(state, dict):
        return "容器未返回可用的状态详情。"

    status = str(state.get("Status", "") or "").strip()
    exit_code = str(state.get("ExitCode", "") or "").strip()
    error = str(state.get("Error", "") or "").strip()
    oom_killed = bool(state.get("OOMKilled", False))
    finished_at = format_inspect_timestamp(state.get("FinishedAt"))

    parts: list[str] = []
    if status:
        parts.append(f"当前状态：{format_state(status)}")
    if exit_code and exit_code != "0":
        parts.append(f"退出码：{exit_code}")
    elif exit_code:
        parts.append(f"退出码：{exit_code}")
    if oom_killed:
        parts.append("容器曾被系统因内存不足强制终止")
    if error:
        parts.append(f"Docker 返回错误：{error}")
    if finished_at != "未知":
        parts.append(f"最近结束时间：{finished_at}")

    return "；".join(parts) if parts else "最近没有拿到明确的退出原因。"


def extract_recent_error_logs(logs: str, max_lines: int = 25) -> str:
    cleaned_lines = [line.rstrip() for line in logs.splitlines() if line.strip()]
    if not cleaned_lines:
        return "最近没有读取到日志输出。"

    keywords = ("error", "exception", "traceback", "failed", "fatal", "panic", "denied", "refused", "timeout")
    matched_lines = [line for line in cleaned_lines if any(keyword in line.lower() for keyword in keywords)]
    selected = matched_lines[-max_lines:] if matched_lines else cleaned_lines[-max_lines:]
    return "\n".join(selected)


def extract_recent_log_lines(logs: str, max_lines: int = 20) -> str:
    cleaned_lines = [line.rstrip() for line in logs.splitlines() if line.strip()]
    if not cleaned_lines:
        return "最近没有读取到日志输出。"

    return "\n".join(cleaned_lines[-max_lines:])


def build_container_diagnostic_report(
    container: dict[str, str],
    inspect_data: dict[str, object] | None,
    logs: str,
    action_label: str | None = None,
    elapsed_seconds: float | None = None,
    max_lines: int = 20,
) -> str:
    header_lines = [f"容器：{container['name']}"]
    if action_label:
        header_lines.append(f"操作：{action_label}")
    if elapsed_seconds is not None:
        header_lines.append(f"耗时：{format_elapsed_seconds(elapsed_seconds)}")
    header_lines.append(f"列表状态：{format_status_detail(container['status'])}")
    header_lines.append(f"退出原因：{get_container_exit_reason(inspect_data)}")

    log_lines = extract_recent_log_lines(logs, max_lines=max_lines)
    return "\n".join(header_lines + ["", "最近日志：", log_lines])


def build_container_error_summary(
    container: dict[str, str],
    inspect_data: dict[str, object] | None,
    logs: str,
    action_label: str | None = None,
    elapsed_seconds: float | None = None,
    max_lines: int = 20,
) -> str:
    summary_lines = [f"容器：{container['name']}"]
    if action_label:
        summary_lines.append(f"最近操作：{action_label}")
    if elapsed_seconds is not None:
        summary_lines.append(f"耗时：{format_elapsed_seconds(elapsed_seconds)}")
    summary_lines.append(f"当前状态：{format_status_detail(container['status'])}")
    summary_lines.append("")
    summary_lines.append("最近日志：")
    summary_lines.append(extract_recent_log_lines(logs, max_lines=max_lines))
    return "\n".join(summary_lines)


def build_operation_error_message(action_label: str, error: str, elapsed_seconds: float | None = None) -> str:
    parts = [f"{action_label}失败：{error}"]
    if elapsed_seconds is not None:
        parts.append(f"本次调用耗时 {format_elapsed_seconds(elapsed_seconds)}")

    if "docker 用户组" in error:
        parts.append("建议先点击“打开修复终端”，按提示把当前 WSL 用户加入 docker 组。")
    elif "Docker daemon 未启动" in error:
        parts.append("请先确认 Docker Desktop 或 WSL 内的 Docker 服务已经启动。")
    elif "未找到 docker 命令" in error:
        parts.append("请先确认默认 WSL 环境中可以直接执行 docker。")

    return "\n".join(parts)


def localize_duration(text: str) -> str:
    result = text

    for english, chinese in TIME_UNIT_LABELS.items():
        result = re.sub(rf"\b(\d+)\s+{english}\b", rf"\1{chinese}", result, flags=re.IGNORECASE)

    replacements = {
        "less than a second": "不到 1 秒",
        "about a minute": "约 1 分钟",
        "about an hour": "约 1 小时",
        "about a month": "约 1 个月",
        "ago": "前",
    }
    for source, target in replacements.items():
        result = re.sub(rf"\b{re.escape(source)}\b", target, result, flags=re.IGNORECASE)

    result = re.sub(r"\s+前\b", "前", result)

    return result


def format_ports(ports: str) -> str:
    if not ports.strip():
        return "未映射"

    host_ports: list[str] = []
    for item in ports.split(","):
        part = item.strip()
        if not part:
            continue

        if "->" in part:
            host, _container = [value.strip() for value in part.split("->", 1)]
            host_port = host.rsplit(":", 1)[-1]
            if host_port and host_port not in host_ports:
                host_ports.append(host_port)

    return ", ".join(host_ports) or "未映射"


def extract_host_ports(ports: str) -> list[str]:
    if not ports.strip():
        return []

    host_ports: list[str] = []
    for item in ports.split(","):
        part = item.strip()
        if not part or "->" not in part:
            continue

        host, _container = [value.strip() for value in part.split("->", 1)]
        host_port = host.rsplit(":", 1)[-1]
        if host_port and host_port not in host_ports:
            host_ports.append(host_port)

    return host_ports


def get_preferred_browser_port(ports: str) -> str | None:
    if not ports.strip():
        return None

    fallback_ports: list[str] = []
    for item in ports.split(","):
        part = item.strip()
        if not part or "->" not in part:
            continue

        host, container = [value.strip() for value in part.split("->", 1)]
        host_port = host.rsplit(":", 1)[-1]
        container_port = container.split("/", 1)[0]
        if not host_port:
            continue

        if container_port == "80":
            return host_port
        if container_port == "443":
            return host_port
        if host_port not in fallback_ports:
            fallback_ports.append(host_port)

    return fallback_ports[0] if fallback_ports else None


def format_state(state: str) -> str:
    return STATE_LABELS.get(state.strip().lower(), state or "未知")


def format_status_detail(status: str) -> str:
    text = status.strip()
    lowered = text.lower()

    if lowered.startswith("up "):
        return f"运行中，已持续 {localize_duration(text[3:].strip())}"

    exited_match = re.match(r"Exited \((?P<code>\d+)\) (?P<duration>.+)", text, flags=re.IGNORECASE)
    if exited_match:
        code = exited_match.group("code")
        duration = localize_duration(exited_match.group("duration"))
        return f"已退出，代码 {code}，{duration}"

    restarting_match = re.match(r"Restarting \((?P<code>\d+)\) (?P<duration>.+)", text, flags=re.IGNORECASE)
    if restarting_match:
        code = restarting_match.group("code")
        duration = localize_duration(restarting_match.group("duration"))
        return f"重启中，代码 {code}，{duration}"

    if lowered == "created":
        return "已创建，尚未启动"
    if lowered == "paused":
        return "已暂停"

    return localize_duration(text)


def get_container_group(container_name: str, group_rules: list[dict[str, object]]) -> str | None:
    lowered_name = container_name.lower()
    for rule in group_rules:
        group_name = str(rule.get("name", "")).strip()
        if not group_name:
            continue

        match_mode = str(rule.get("match", "contains")).strip().lower()
        patterns = rule.get("patterns", [])
        if not isinstance(patterns, list):
            continue

        for pattern in patterns:
            normalized_pattern = str(pattern).strip().lower()
            if not normalized_pattern:
                continue
            if match_mode == "prefix" and lowered_name.startswith(normalized_pattern):
                return group_name
            if match_mode != "prefix" and normalized_pattern in lowered_name:
                return group_name
    return None