# FtpServer 项目约束

## 项目结构与模块组织
`ftpServer.py` 是 Windows 图形界面入口和 FTP 服务启动文件。仓库根目录下的 `Settings.py` 负责配置读写，`UserList.py` 负责多用户 CSV 解析，`myUtils.py` 提供图标、路径等通用工具。Qt 界面位于 `MainWindow.py`，服务生命周期由 `ServerController.py` 管理，网络地址/URL 由 `NetworkInfo.py` 生成，TLS 证书由 `TlsCert.py` 管理，密码哈希与认证分别由 `PasswordHash.py`、`Authorizer.py` 提供，日志与 Windows 平台适配分别位于 `LogBridge.py`、`WinPlatform.py`，单实例控制位于 `SingleInstance.py`。`mypyftpdlib/` 是本项目使用的定制版 FTP 库，`tests/` 存放 pytest 自动化测试，`.github/workflows/` 存放 CI 与 Release 工作流。`ftpServer.build/`、`ftpServer.dist/`、`ftpServer.onefile-build/` 都属于生成产物，不要手工修改。`FtpServer.json`、`FtpServerUserList.csv` 这类运行期数据提交前应先脱敏。

```
ftpServer.py          # 主入口：Qt 应用启动、单实例、日志初始化
├── MainWindow.py      # Qt 主窗口、托盘、帮助/关于对话框
├── ServerController.py# FTP/FTPS 服务生命周期管理
├── NetworkInfo.py     # 本机 IP 枚举、FTP URL 与端口解析
├── TlsCert.py         # 自签名证书生成/移除
├── PasswordHash.py    # scrypt 密码哈希与旧版 ENCRY 兼容
├── Authorizer.py      # DummyAuthorizer 密码校验扩展
├── LogBridge.py       # logging -> Qt 结构化信号桥接
├── Theme.py           # 设计令牌、QSS 与共享卡片/开关控件
├── LogView.py         # 深色高对比日志面板与传输高亮
├── TransferMonitor.py # 线程安全传输统计与监控 DTP 处理器
├── TransferDashboard.py # 传输监控仪表盘与 60 秒速度曲线
├── SpeedTest.py       # 回环/局域网测速与测速对话框
├── WinPlatform.py     # 注册表开机启动、旧快捷方式清理
├── SingleInstance.py  # QLocalServer 单实例控制
├── Settings.py        # 持久化配置 (JSON)
├── UserList.py        # 多用户 CSV 解析器
├── myUtils.py         # 路径、图标与帮助文本
├── tests/             # pytest 自动化测试
├── .github/workflows/ # CI 测试与 Release 发布工作流
└── mypyftpdlib/       # 本地化 pyftpdlib v2.2.0（中文日志）
    ├── authorizers.py # DummyAuthorizer 用户认证
    ├── handlers/      # FTPHandler, TLS_FTPHandler
    └── servers.py     # ThreadedFTPServer
```

## 构建、测试与开发命令
建议在 Windows PowerShell 中开发：

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python .\ftpServer.py
python -m pytest -q
```

`python .\ftpServer.py` 用于本地启动程序；`python -m pytest -q` 用于运行自动化测试。静态检查使用 `python -m ruff check .` 和 `python -m mypy ...`（命令见 README）。

## 编码风格与命名约定
遵循当前代码风格：使用 4 空格缩进，新写或修改的逻辑尽量补充类型标注；函数和局部变量使用 `snake_case`，类名使用 `PascalCase`。保留现有模块命名方式，如 `Settings.py`、`UserList.py`。优先抽取小型辅助函数，避免继续堆积超长内联逻辑；统一复用 `logging.getLogger("ftpserver")`；无明确必要不要新增第三方依赖。

界面颜色一律取 `Theme.py` 的设计令牌（`FG_*`、`SURFACE*`、`ACCENT*`、`*_NOTE_*`），不要在控件里写死十六进制色值；卡片用 `Theme.Card`，开关用 `Theme.ToggleSwitch`，保持与参考设计语言（近黑底、alpha 描边、靛蓝薄涂强调色）一致。

## 测试规范
仓库使用 `pytest`，测试位于 `tests/`，文件命名采用 `test_*.py`。新增逻辑时，应同步补充对应测试；涉及界面改动时，尽量把可测试的纯逻辑从 Qt/Tkinter 代码中拆出来。测试覆盖配置持久化、多用户 CSV 解析、FTP/FTPS 登录与文件传输等服务流程。

## CI 与发布
`.github/workflows/ci.yml` 在 `main`/`dev` 分支的 push 和 PR 上运行，Windows 环境下覆盖 Python 3.11、3.13、3.14，并执行 ruff、mypy 与 pytest。`.github/workflows/release.yml` 在推送 `v*` 标签或手动输入标签时运行：先执行测试，再调用 `build-nuitka.ps1` 构建，并发布 `ftpServer.exe` 与 `ftpServer-<version>-standalone.zip`。版本号从 `ftpServer.py` 的 `appVersion` 读取。

## 提交与合并请求规范
最近提交历史以简短、祈使式中文标题为主，例如 `改进端口验证逻辑`、`修复证书文件路径检查错误`。每次提交尽量只聚焦一个行为变化，标题描述结果而不是过程。提交 PR 时应说明用户可见变化、列出手动验证步骤、注明配置或打包影响；若涉及界面改动，请附截图。除非目标就是发布制品，否则不要提交新的生成二进制文件。

## 安全与配置提示
不要提交真实用户名、密码、TLS 私钥或证书。`FtpServer.json` 和 CSV 示例中请使用占位值；如果修改默认端口、权限行为或配置格式，需要同步更新 `README.md`。`permit_foreign_addresses` 与 `permit_privileged_ports` 默认关闭，只有明确了解 FTP bounce/端口探测风险时才可开启。
