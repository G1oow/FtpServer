import os
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QStyle

appLabel: str = "FTP文件服务器"
appVersion: str = "v1.27"
appAuthor: str = "JARK006"
githubLink: str = "https://github.com/jark006/FtpServer"
releaseLink: str = "https://github.com/jark006/FtpServer/releases"
lanzouLink: str = "https://jark006.lanzout.com/b0koxtm7g"
baiduLink: str = "https://pan.baidu.com/s/1955qjdrnPtxhNhtksjqvfg?pwd=6666"
windowsTitle: str = f"{appLabel} {appVersion}"


helpTips: str = r"""以下是 安全加密连接FTPS 和 多用户配置 说明，普通用户一般不需要。

==== FTPS 配置 ====

本软件默认使用 FTP 明文传输数据，如果数据比较敏感，或者网络环境不安全，则可以按以下步骤启用 FTPS 加密传输数据。

只需生成TLS/SSL证书文件即可启用 "FTPS [TLS/SSL显式加密]"，以下两种方式均可:

1. 在 "托盘图标" 右键菜单中选择 "生成 FTPS TLS/SSL 证书"。

2. 在 "Linux" 或 "MinGW64" 终端使用 "openssl" 命令生成TLS/SSL证书文件("ftpServer.key" 和 "ftpServer.crt")，"不要重命名" 文件为其他名称，直接将 "ftpServer.key" 和 "ftpServer.crt" 放到程序所在目录，开启服务时若存在这两个文件，则启用加密传输 。

  openssl req -x509 -newkey rsa:2048 -keyout ftpServer.key -out ftpServer.crt -nodes -days 3653

Windows文件管理器对 "显式FTPS" 支持不佳，推荐使用开源客户端软件 [WinSCP](https://winscp.net/eng/index.php)，对 FTPS 支持比较好。启用 FTPS 加密传输后，会 "影响传输性能"，最大传输速度会降到 "50MiB/s" 左右。若对网络安全没那么高要求，不建议加密。


==== 多用户配置 ====

一般单人使用时，只需在软件主页面设置用户名和密码即可。如果需要开放给多人使用，可以按以下步骤建立多个用户，分配不同的读写权限和根目录。

在主程序所在目录新建文件 "FtpServerUserList.csv" , 使用 "Excel"或文本编辑器(需熟悉csv文件格式)编辑, 一行一个配置:
第一列: 用户名, 限定英文大小写/数字。
第二列: 密码, 限定英文大小写/数字/符号。
第三列: 权限, 详细配置如下。
第四列: 根目录路径。

例如:
| JARK006   | 123456 | readonly  | D:/Downloads |
| JARK007   | 456789 | readwrite | D:/Data      |
| JARK008   | abc123 | 只读      | D:/FtpRoot   |
| JARK009   | abc456 | elr       | D:/FtpRoot   |
| anonymous |        | elr       | D:/FtpRoot   |
| ...       |        |           |              |
注: anonymous 是匿名用户, 允许不设密码, 其他用户必须设置密码。

权限配置:
使用 "readonly" 或 "只读" 设置为 "只读权限"。
使用 "readwrite" 或 "读写" 设置为 "读写权限"。
使用 "自定义" 权限设置, 从以下权限挑选自行组合(注意大小写)。

参考链接: https://pyftpdlib.readthedocs.io/en/latest/api.html#pyftpdlib.authorizers.DummyAuthorizer.add_user

读取权限:
 "e" = 更改目录 (CWD 命令)
 "l" = 列出文件 (LIST、NLST、STAT、MLSD、MLST、SIZE、MDTM 命令)
 "r" = 从服务器检索文件 (RETR 命令)

写入权限:
 "a" = 将数据附加到现有文件 (APPE 命令)
 "d" = 删除文件或目录 (DELE、RMD 命令)
 "f" = 重命名文件或目录 (RNFR、RNTO 命令)
 "m" = 创建目录 (MKD 命令)
 "w" = 将文件存储到服务器 (STOR、STOU 命令)
 "M" = 更改文件模式 (SITE CHMOD 命令)
 "T" = 更新文件上次修改时间 (MFMT 命令)

其他:
1. 若读取到有效配置, 则自动 "禁用"主页面的用户/密码设置。
2. 密码不要出现英文逗号 "," 字符, 以免和csv文本格式冲突。
3. 若临时不需多用户配置, 可将配置文件 "删除" 或 "重命名" 为其他名称。
4. 配置文件可以是UTF-8或GBK编码。
"""


def getAppDirectory() -> str:
    appDirectory = str(os.path.dirname(os.path.abspath(sys.argv[0]))).replace("\\", "/")
    if len(appDirectory) > 2 and appDirectory[0].islower() and appDirectory[1] == ":":
        appDirectory = appDirectory[0].upper() + appDirectory[1:]
    return appDirectory


def certFilePath() -> str:
    return os.path.join(getAppDirectory(), "ftpServer.crt")


def keyFilePath() -> str:
    return os.path.join(getAppDirectory(), "ftpServer.key")


def load_app_icon() -> QIcon:
    application = QApplication.instance()
    if not isinstance(application, QApplication):
        return QIcon()
    candidates = [
        Path(getAppDirectory()) / "ftpServer.ico",
        Path(__file__).resolve().parent / "ftpServer.ico",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return QIcon(str(candidate))
    return application.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
