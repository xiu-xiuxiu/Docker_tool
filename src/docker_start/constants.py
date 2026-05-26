APP_TITLE = "Docker 启动工具"
CONSOLE_TITLE = "Docker 启动工具控制台"
IDLE_STATUS_TITLE = "准备就绪"
IDLE_STATUS_DETAIL = "可选择容器进行启动、停止、查看状态或打开浏览器"
DOCKER_GROUP_FIX_COMMAND = "sudo usermod -aG docker $USER\nnewgrp docker"
DOCKER_GROUP_FIX_TERMINAL_NOTICE = "修复终端已打开，请按窗口里的提示逐条执行命令。"
GROUP_RULES_DIRNAME = "config"
GROUP_RULES_FILENAME = "group_rules.json"
GROUP_MATCH_LABELS = {
    "contains": "包含关键字",
    "prefix": "前缀匹配",
}
DEFAULT_CONTAINER_GROUP_RULES = [
    {"name": "bikerental", "match": "contains", "patterns": ["bikerental", "brs"]},
    {"name": "seastyle", "match": "contains", "patterns": ["seastyle", "ss"]},
    {"name": "www2", "match": "contains", "patterns": ["www2"]},
    {"name": "ysgear", "match": "contains", "patterns": ["ysgear"]},
    {"name": "ehs", "match": "contains", "patterns": ["ehs"]},
]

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