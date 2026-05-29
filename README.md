# Docker Start Tool

一个使用 Python + Tkinter 编写的小工具，用来查看本机已有 Docker 容器，并选择后启动容器。

## 功能

- 查询当前机器上的全部容器（包括未运行容器）
- 默认按 bikerental、seastyle、www2、ysgear、ehs 分组显示容器，未匹配的容器归入未分组
- 支持在界面中管理分组规则，可新增例如 dealer 前缀分组，无需修改代码
- 支持按容器名、端口、状态模糊搜索，只显示匹配结果
- 展示容器名、端口、状态、详细信息
- 端口只显示主机侧端口号，例如 8002
- 状态列会按运行状态显示不同颜色，端口、状态、详情会尽量用更友好的中文形式显示
- 选择单个容器并执行启动
- 支持多选容器后批量启动、停止、重启
- 支持查看容器最近日志，并可一键复制最近日志
- 启动或重启后会展示更明确的耗时、失败原因和权限诊断提示
- 固定通过默认 WSL 环境调用 Docker
- 可打包为 Windows EXE

## 分组规则

- 点击主界面的“管理分组”可以新增、更新、删除容器分组规则。
- 分组管理窗口支持直接拖动排序，并提供高亮与提示条作为更明显的拖动反馈，保存后会按当前顺序显示分组。
- 规则支持两种匹配方式：包含关键字、前缀匹配。
- 例如希望 dealer 开头的容器进入 dealer 分组，可新增：分组名 dealer，匹配方式 前缀匹配，关键字 dealer。
- 分组规则会保存到当前项目内的配置文件：[config/group_rules.json](config/group_rules.json)。

## 使用说明

- 主列表支持多选容器，可直接批量启动、停止、重启。
- “查看最近日志”会在具体容器窗口里读取最近日志，并支持自定义日志条数；留空时使用工具默认条数。
- “复制最近日志”会整理容器当前状态和最近日志，方便贴到问题单或发给同事。

## 克隆后如何运行

### 方式一：直接运行仓库内的 EXE

1. 克隆项目

```powershell
git clone http://10.191.6.229:8080/cdc/cdc-offshore/common/docker_start.git
cd docker_start
```

2. 直接运行根目录下的可执行文件

```powershell
.\Docker启动工具.exe
```

说明：当前仓库会同时管理源码和根目录下的 `Docker启动工具.exe`，Windows 用户拉取后可直接双击或命令行启动，无需先安装 Python 或重新打包。

工具固定通过默认 WSL 环境执行 `wsl -- docker ps -a` 和 `wsl -- docker start <container>`。

如果提示 `permission denied while trying to connect to the docker API at unix:///var/run/docker.sock`，说明当前 WSL 用户没有访问 Docker 的权限。先在对应 WSL 发行版里执行：

```bash
sudo usermod -aG docker $USER
newgrp docker
```

执行后请完全关闭并重新打开 WSL，再重新运行工具。

### 方式二：直接运行 Python 源码

1. 克隆项目后，确认本机已安装 Python 3

```powershell
python --version
```

2. 直接启动程序

```powershell
python src\app.py
```

说明：当前项目运行时不依赖额外第三方库，Tkinter 为 Python 标准库的一部分；如果你的 Python 发行版未包含 Tkinter，需要先补装对应组件。

### 方式三：重新打包 EXE

1. 安装打包依赖

```powershell
python -m pip install -r scripts\requirements-dev.txt
```

2. 执行打包脚本

```powershell
scripts\build_exe.bat
```

3. 运行生成的 EXE

```powershell
.\Docker启动工具.exe
```

打包脚本内部会自动执行 PyInstaller，并将生成的文件复制到项目根目录。

## 单独打包 EXE

```powershell
scripts\build_exe.bat
```

打包完成后可执行文件位于：

```text
Docker启动工具.exe
```

同时也会保留一份在：

```text
dist/Docker启动工具.exe
```

## 仓库中的 EXE 说明

- 根目录 `Docker启动工具.exe` 会随源码一起纳入 Git，方便 Windows 用户拉取后直接使用
- 如果修改了源码，需要重新执行 `scripts\build_exe.bat` 更新仓库中的 exe
- `build/` 是重新打包时自动生成的中间目录，不需要纳入仓库
- `dist/` 目录仍然保持忽略，避免提交整套中间构建产物

## 目录结构

```text
docker_start/
├─ Docker启动工具.exe
├─ README.md
├─ assets/
├─ config/
├─ dist/
├─ scripts/
│  ├─ build_exe.bat
│  └─ requirements-dev.txt
└─ src/
	├─ app.py
	└─ docker_start/
```

## 说明

- 当前实现通过 Docker CLI 调用 `docker ps -a` 和 `docker start`
- 当前实现固定调用形式是 `wsl -- docker ps -a` 和 `wsl -- docker start <container>`
- 如果 WSL 中运行 Docker 需要 sudo，本工具不会也不应该接收 sudo 密码；正确做法是给当前 WSL 用户配置 docker 组权限
- 如果要扩展，可以继续加停止容器、重启容器、查看日志等功能