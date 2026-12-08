from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_hasher = PasswordHasher()
# Dummy hash verified when an email is unknown so timing stays uniform.
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing-equalization")


def hash_password(plain: str) -> str:
    return _hasher.hash(plain)


def verify_password(plain: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, plain)
    except (VerifyMismatchError, InvalidHashError):
        return False


def verify_dummy_password(plain: str) -> None:
    verify_password(plain, _DUMMY_HASH)
