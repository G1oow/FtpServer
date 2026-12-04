import csv
import io
import logging
import os
from dataclasses import dataclass

import myUtils
import PasswordHash

logger = logging.getLogger("ftpserver")

PERM_READ_ONLY: str = "elr"
PERM_READ_WRITE: str = "elradfmwMT"


@dataclass
class UserConfig:
    userName: str
    password: str
    perm: str
    path: str


def permTranslate(perm: str) -> str:
    if perm == PERM_READ_ONLY:
        return "只读"
    if perm == PERM_READ_WRITE:
        return "读写"
    return perm


def permConvert(permInput: str) -> str:
    """
    Link: https://pyftpdlib.readthedocs.io/en/latest/api.html#pyftpdlib.authorizers.DummyAuthorizer.add_user
    读取权限：
    - "e" = 更改目录 (CWD 命令)
    - "l" = 列出文件 (LIST、NLST、STAT、MLSD、MLST、SIZE、MDTM 命令)
    - "r" = 从服务器检索文件 (RETR 命令)

    写入权限：
    - "a" = 将数据附加到现有文件 (APPE 命令)
    - "d" = 删除文件或目录 (DELE、RMD 命令)
    - "f" = 重命名文件或目录 (RNFR、RNTO 命令)
    - "m" = 创建目录 (MKD 命令)
    - "w" = 将文件存储到服务器 (STOR、STOU 命令)
    - "M" = 更改文件模式 (SITE CHMOD 命令)
    - "T" = 更新文件上次修改时间 (MFMT 命令)
    """
    if permInput.lower() == "readonly" or permInput == "只读":
        return PERM_READ_ONLY
    if permInput.lower() == "readwrite" or permInput == "读写":
        return PERM_READ_WRITE

    invalid_chars = {c for c in permInput if not c.isspace() and c not in PERM_READ_WRITE}
    if invalid_chars:
        logger.warning("权限字符串包含无法识别的字符: %s (%s)", "".join(sorted(invalid_chars)), permInput)
    char_set = {c for c in permInput if c in PERM_READ_WRITE}
    if not char_set:
        return PERM_READ_ONLY
    return "".join(c for c in PERM_READ_WRITE if c in char_set)


class UserList:
    def __init__(self) -> None:
        self.appDirectory = myUtils.getAppDirectory()
        self.userListCsvPath = os.path.join(self.appDirectory, "FtpServerUserList.csv")
        self.userList: list[UserConfig] = []
        self.userNameSet: set[str] = set()
        self.load()

    def readFileContent(self) -> str:
        for encoding in ["utf-8-sig", "gbk"]:
            try:
                with open(self.userListCsvPath, "r", encoding=encoding, newline="") as file:
                    return file.read()
            except (UnicodeDecodeError, ValueError):
                continue
        logger.warning("无法使用UTF-8或GBK编码读取文件 %s", self.userListCsvPath)
        return ""

    def validateRow(self, row: list[str], lineNum: int, rawLine: str) -> UserConfig | None:
        if len(row) < 4:
            logger.warning("第%d行 解析错误(列数不足) [%s]", lineNum, rawLine)
            return None

        userName = row[0].strip()
        password = row[1].strip()
        permInput = row[2].strip()
        rootPath = row[3].strip()

        if not userName or not rootPath:
            logger.warning("第%d行 解析错误(用户名或路径为空) [%s]", lineNum, rawLine)
            return None
        if not password and userName != "anonymous":
            logger.warning(
                "第%d行 该用户名条目 [%s] 没有密码"
                "(只有匿名用户 anonymous 可以不设密码)，已跳过此内容 [%s]",
                lineNum,
                userName,
                rawLine,
            )
            return None
        if userName in self.userNameSet:
            logger.warning("第%d行 发现重复的用户名条目 [%s], 已跳过此内容 [%s]", lineNum, userName, rawLine)
            return None
        if not os.path.isdir(rootPath):
            logger.warning(
                "第%d行 该用户名条目 [%s] 的路径不存在或不是目录 [%s]，已跳过此内容 [%s]",
                lineNum,
                userName,
                rootPath,
                rawLine,
            )
            return None

        return UserConfig(
            userName,
            PasswordHash.hash_password(password),
            permConvert(permInput),
            rootPath,
        )

    def load(self) -> None:
        self.userList.clear()
        self.userNameSet.clear()

        if not os.path.exists(self.userListCsvPath):
            return

        try:
            content = self.readFileContent()
            if not content or not content.strip():
                return

            reader = csv.reader(io.StringIO(content))
            for lineNum, row in enumerate(reader, start=1):
                if not row or all(cell.strip() == "" for cell in row):
                    continue
                rawLine = ",".join(row)
                node = self.validateRow(row, lineNum, rawLine)
                if node is not None:
                    self.userNameSet.add(node.userName)
                    self.userList.append(node)
        except (OSError, csv.Error, UnicodeError, ValueError) as e:
            logger.error("用户列表文件读取异常: %s\n%s", self.userListCsvPath, e)

    def printUserList(self) -> None:
        if not self.userList:
            logger.info("用户列表空白")
            return
        logger.info(
            "主页面的用户/密码/权限/根路径将会忽略，现将使用以下%d条用户配置:",
            len(self.userList),
        )
        for userItem in self.userList:
            logger.info(
                "[%s] [******] [%s] [%s]",
                userItem.userName,
                permTranslate(userItem.perm),
                userItem.path,
            )

    def isEmpty(self) -> bool:
        return not self.userList
