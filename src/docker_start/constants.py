APP_TITLE = "Docker Container Starter"
CONTAINER_GROUPS = ["bikerental", "seastyle", "www2", "ysgear", "ehs"]
CONSOLE_TITLE = "Docker Start Tool Console"
IDLE_STATUS_TITLE = "准备就绪"
IDLE_STATUS_DETAIL = "可选择容器进行启动、停止、查看状态或打开浏览器"
DOCKER_GROUP_FIX_COMMAND = "sudo usermod -aG docker $USER\nnewgrp docker"
DOCKER_GROUP_FIX_TERMINAL_NOTICE = "修复终端已打开，请按窗口里的提示逐条执行命令。"
GROUP_ALIASES = {
    "bikerental": ["bikerental", "brs"],
    "seastyle": ["seastyle", "ss"],
    "www2": ["www2"],
    "ysgear": ["ysgear"],
    "ehs": ["ehs"],
}

STATE_LABELS = {
    "created": "已创建",
    "running": "运行中",
    "restarting": "重启中",
    "paused": "已暂停",
    "exited": "已停止",
    "dead": "异常",
}

STATE_ROW_TAGS = {
    "created": "state_created",
    "running": "state_running",
    "restarting": "state_restarting",
    "paused": "state_paused",
    "exited": "state_exited",
    "dead": "state_dead",
}

TIME_UNIT_LABELS = {
    "second": "秒",
    "seconds": "秒",
    "minute": "分钟",
    "minutes": "分钟",
    "hour": "小时",
    "hours": "小时",
    "day": "天",
    "days": "天",
    "week": "周",
    "weeks": "周",
    "month": "个月",
    "months": "个月",
}