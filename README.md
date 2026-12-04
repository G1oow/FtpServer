# 🖥️ FTP文件服务器

[![Version](https://img.shields.io/github/v/release/jark006/ftpServer)](https://github.com/jark006/FtpServer/releases/latest) ![Download](https://img.shields.io/github/downloads/jark006/FtpServer/total) [![Stars](https://img.shields.io/github/stars/jark006/ftpServer)](https://github.com/jark006/FtpServer/stargazers) [![License](https://img.shields.io/github/license/jark006/FtpServer/blob/main/LICENSE)](https://github.com/jark006/FtpServer/blob/main/LICENSE) ![Platform](https://img.shields.io/badge/OS-Windows%2010/11%2064%20bit-00adef.svg)

一键开启 FTP 文件服务器，方便其他设备通过网络传输、管理文件，支持 IPv4/IPv6、多用户、FTPS。

![](preview.png)

## 🚀 运行环境

- Windows 10/11 64 位
- Python 3.11 或更高版本（本地开发/运行）
- 发布版使用 Nuitka 打包，无需安装 Python

## 🔐 FTPS 配置

*本软件默认使用 FTP 明文传输数据，如果数据比较敏感，或者网络环境不安全，则可以按以下步骤开启 FTPS 加密传输数据。*

只需生成 TLS/SSL 证书文件即可启用 `FTPS [TLS/SSL显式加密]`，以下两种方式均可:

1. 在 `托盘图标` 右键菜单中选择 `生成 FTPS TLS/SSL 证书`。
2. 在 `Linux` 或 `MinGW64` 终端使用 `openssl` 命令生成 TLS/SSL 证书文件（`ftpServer.key` 和 `ftpServer.crt`），`不要重命名` 文件为其他名称，直接将 `ftpServer.key` 和 `ftpServer.crt` 放到程序所在目录，开启服务时若存在这两个文件，则启用加密传输。

```sh
openssl req -x509 -newkey rsa:2048 -keyout ftpServer.key -out ftpServer.crt -nodes -days 3653
```

Windows 文件管理器对 `显式 FTPS` 支持不佳，推荐使用开源客户端软件 [WinSCP](https://winscp.net/eng/index.php)，对 FTPS 支持比较好。启用 FTPS 加密传输后，会 `影响传输性能`，最大传输速度会降到 `50MiB/s` 左右。若对网络安全没那么高要求，不建议加密。

程序生成的证书包含本机主机名和局域网 IP 的 Subject Alternative Name（SAN），最低支持 TLS 1.2。

---

## 📊 传输监控与测速

主窗口的“传输监控”标签页每 500 ms 刷新一次，实时显示当前总速度、活动任务数、本次累计上传/下载、采样峰值和最近 60 秒速度曲线。活动任务表会列出方向、文件名、进度、已传输字节、实时速度、控制/数据端口和客户端地址；下载任务按文件大小显示百分比，上传任务在总大小未知时只显示已传输字节，不伪造进度。最近完成表最多保留 5 条记录，包含大小、平均速度和用时。

“测速…”按钮提供两种模式：

### 本机回环自测

通过完整的 FTP/FTPS 服务栈在本机传输测试数据，用于评估服务端处理上限。可选 64 / 256 / 512 / 1024 MiB 和下载/上传方向，结果包含平均速度、采样峰值和用时。

> 回环测试不经过网卡，结果不代表真实内网带宽，不能当作局域网最大速度。

### 局域网实测

1. 在“局域网实测”页选择文件大小并生成测速文件（默认 256 MiB，最大 1 GiB）。
2. 复制生成的 `ftp://IP:端口/FtpServer_SpeedTest_...bin` 地址，用手机或另一台电脑下载。
3. 回到“传输监控”页观察真实速度；测速传输会以 ⚡ 标记，并在完成后显示平均速度与用时。

生成前会检查磁盘剩余空间并额外预留 64 MiB。测速文件可在对话框内删除。所有速度单位均为 MiB/s（1 MiB = 1024 × 1024 字节）。

---

## 👥 多用户配置

*一般单人使用时，只需在软件主页面设置用户名和密码即可。如果需要开放给多人使用，可以按以下步骤建立多个用户，分配不同的读写权限和根目录。*

在主程序所在目录新建文件 `FtpServerUserList.csv`，使用 `Excel` 或文本编辑器（需熟悉 csv 文件格式）编辑，一行一个配置：

1. 第一列：用户名，限定英文大小写/数字。
2. 第二列：密码，限定英文大小写/数字/符号。
3. 第三列：权限，详细配置如下。
4. 第四列：根目录路径。

**📇 样例**

|           |        |            |              |
| --------- | ------ | ---------- | ------------ |
| JARK006   | 123456 | readonly   | D:\Downloads |
| JARK007   | 456789 | readwrite  | D:\Data      |
| JARK008   | abc123 | 只读       | D:\FtpRoot   |
| JARK009   | abc456 | elradfmwMT | D:\FtpRoot   |
| anonymous |        | elr        | D:\FtpRoot   |
| ...       |        |            |              |

注：anonymous 是匿名用户，允许不设密码，其他用户必须设置密码。CSV 中的密码在读取后会在内存中哈希保存，不会以明文参与认证。

📜 详细权限配置：

1. 使用 `readonly` 或 `只读` 设置为 `只读权限`。
2. 使用 `readwrite` 或 `读写` 设置为 `读写权限`。
3. 使用 `自定义` 权限设置，从以下权限挑选自行组合（注意大小写）。

参考链接：https://pyftpdlib.readthedocs.io/en/latest/api.html#pyftpdlib.authorizers.DummyAuthorizer.add_user

📄 读取权限：

- `e` : 更改目录 (CWD 命令)
- `l` : 列出文件 (LIST、NLST、STAT、MLSD、MLST、SIZE、MDTM 命令)
- `r` : 从服务器检索文件 (RETR 命令)

📝 写入权限：

- `a` : 将数据附加到现有文件 (APPE 命令)
- `d` : 删除文件或目录 (DELE、RMD 命令)
- `f` : 重命名文件或目录 (RNFR、RNTO 命令)
- `m` : 创建目录 (MKD 命令)
- `w` : 将文件存储到服务器 (STOR、STOU 命令)
- `M` : 更改文件模式 (SITE CHMOD 命令)
- `T` : 更新文件上次修改时间 (MFMT 命令)

**📌 其他**

1. 若读取到有效配置，则自动 `禁用` 主页面的用户/密码设置。
2. 密码不要出现英文逗号 `,` 字符，以免和 csv 文本格式冲突。
3. 若不需要多用户配置，可将配置文件 `删除` 或 `重命名` 为其他名称。
4. 配置文件可以是 UTF-8 或 GBK 编码。
5. 主配置文件为 `FtpServer.json`；旧版 `ftpServer.json` 会自动迁移。

---

## 🧩 使用到的库

1. [PySide6-Essentials](https://doc.qt.io/qtforpython-6/) —— Qt for Python 桌面界面与托盘
2. [pyftpdlib](https://github.com/giampaolo/pyftpdlib) —— `mypyftpdlib/` 为带中文日志的定制版 2.2.0
3. [pyOpenSSL](https://github.com/pyca/pyopenssl) —— FTPS TLS 后端
4. [cryptography](https://github.com/pyca/cryptography) —— TLS 证书生成

PySide6/Qt 使用 LGPLv3/GPLv3/商业许可；发布二进制时请保留 Qt 动态库的可替换性并附带 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 中的许可证说明。

---

## 🧪 自动化测试

测试位于 `tests/`，基于 `pytest`，覆盖配置读写、多用户 CSV 解析、FTP/FTPS 登录与文件传输流程。

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

静态检查：

```powershell
python -m ruff check .
python -m mypy Theme.py Settings.py UserList.py PasswordHash.py Authorizer.py NetworkInfo.py TlsCert.py ServerController.py LogBridge.py WinPlatform.py SingleInstance.py MainWindow.py ftpServer.py
```

CI 在 `main`/`dev` 分支的推送和 PR 上运行，覆盖 Python 3.11、3.13、3.14；推送 `v*` 标签会触发 Release 工作流，使用 Nuitka 构建并发布 `ftpServer.exe` 与独立版压缩包。

## 📦 本地打包

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements-build.txt
.\build-nuitka.ps1
```

Nuitka 打包建议使用 Python 3.11/3.12（可用 MinGW 工具链）；Python 3.13/3.14 需要本机安装 Visual Studio Build Tools，CI 的 `windows-latest` 环境已具备。

首次构建会在 `ftpServer.build/`、`ftpServer.dist/`、`ftpServer.onefile-build/` 生成缓存，这些目录不应提交到仓库。
