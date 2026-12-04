"""Application authorizer for the vendored pyftpdlib implementation."""

from __future__ import annotations

from typing import Any

import PasswordHash
from mypyftpdlib.authorizers import DummyAuthorizer
from mypyftpdlib.exceptions import AuthenticationFailed


class AppAuthorizer(DummyAuthorizer):
    """DummyAuthorizer variant that verifies scrypt/legacy password hashes."""

    def validate_authentication(self, username: str, password: str, handler: Any) -> None:
        msg = "Authentication failed."
        if not self.has_user(username):
            if username == "anonymous":
                msg = "Anonymous access not allowed."
            raise AuthenticationFailed(msg)
        if username == "anonymous":
            return
        stored = str(self.user_table[username]["pwd"])
        if not PasswordHash.verify_password(password, stored):
            raise AuthenticationFailed(msg)
        if PasswordHash.needs_rehash(stored):
            self.user_table[username]["pwd"] = PasswordHash.hash_password(password)
