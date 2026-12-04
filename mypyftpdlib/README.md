# mypyftpdlib

This directory is a localized fork of
[pyftpdlib](https://github.com/giampaolo/pyftpdlib) 2.2.0, used by FtpServer.

## Local changes

- Chinese log messages and log formatting for the desktop GUI.
- `ftp_PASS` no longer hashes the client password via the application's
  `Settings` module; authentication is handled by `Authorizer.AppAuthorizer`.
- `log.py` no longer imports the unused `curses` module.
- Small fixes for connection counters and service shutdown behavior.

## Updating upstream

1. Download the target pyftpdlib release and compare it with this directory.
2. Re-apply the Chinese log strings and the local shutdown/counter fixes.
3. Keep the MIT copyright headers intact.
4. Run `python -m pytest -q` and manually verify FTP/FTPS login and transfer.
