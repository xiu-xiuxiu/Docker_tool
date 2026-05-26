# Docker Start Tool

一个使用 Python + Tkinter 编写的小工具，用来查看本机已有 Docker 容器，并选择后启动容器。

## 功能

- 查询当前机器上的全部容器（包括未运行容器）
- 默认按 bikerental、seastyle、www2、ysgear、ehs 分组显示容器，未匹配的容器归入未分组
- 支持按容器名、端口、状态模糊搜索，只显示匹配结果
- 展示容器名、端口、状态、详细信息
- 端口只显示主机侧端口号，例如 8002
- 状态列会按运行状态显示不同颜色，端口、状态、详情会尽量用更友好的中文形式显示
- 选择单个容器并执行启动
- 固定通过默认 WSL 环境调用 Docker
- 可打包为 Windows EXE

## 运行

```powershell
python src\app.py
```

工具固定通过默认 WSL 环境执行 `wsl -- docker ps -a` 和 `wsl -- docker start <container>`。

如果提示 `permission denied while trying to connect to the docker API at unix:///var/run/docker.sock`，说明当前 WSL 用户没有访问 Docker 的权限。先在对应 WSL 发行版里执行：

```bash
sudo usermod -aG docker $USER
newgrp docker
```

执行后请完全关闭并重新打开 WSL，再重新运行工具。

## 打包 EXE

```powershell
scripts\build_exe.bat
```

打包完成后可执行文件位于：

```text
docker_start_tool.exe
```

## 目录结构

```text
docker_start/
├─ docker_start_tool.exe
├─ README.md
├─ build/
├─ dist/
├─ scripts/
│  ├─ build_exe.bat
│  └─ requirements-dev.txt
└─ src/
	└─ app.py
```

## 说明

- 当前实现通过 Docker CLI 调用 `docker ps -a` 和 `docker start`
- 当前实现固定调用形式是 `wsl -- docker ps -a` 和 `wsl -- docker start <container>`
- 如果 WSL 中运行 Docker 需要 sudo，本工具不会也不应该接收 sudo 密码；正确做法是给当前 WSL 用户配置 docker 组权限
- 如果要扩展，可以继续加停止容器、重启容器、查看日志等功能