import PasswordHash


def test_hash_password_round_trip_and_salt():
    first = PasswordHash.hash_password("secret")
    second = PasswordHash.hash_password("secret")

    assert first.startswith("SCRYPT$")
    assert first != second
    assert PasswordHash.verify_password("secret", first)
    assert not PasswordHash.verify_password("wrong", first)


def test_empty_password():
    assert PasswordHash.hash_password("") == ""
    assert PasswordHash.verify_password("", "") is True


def test_legacy_hash_compatibility():
    legacy = PasswordHash.legacy_sha256("secret")
    assert legacy.startswith("ENCRY")
    assert PasswordHash.verify_password("secret", legacy)
    assert not PasswordHash.verify_password("wrong", legacy)
    assert PasswordHash.needs_rehash(legacy) is True


def test_current_hash_does_not_need_rehash():
    assert PasswordHash.needs_rehash(PasswordHash.hash_password("secret")) is False
    assert PasswordHash.needs_rehash("") is False


def test_unicode_password():
    stored = PasswordHash.hash_password("密码123")
    assert PasswordHash.verify_password("密码123", stored)
    assert not PasswordHash.verify_password("错误密码", stored)
