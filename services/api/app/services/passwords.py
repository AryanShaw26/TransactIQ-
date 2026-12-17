from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from zxcvbn import zxcvbn

from app.config import Settings, get_settings

_hasher_cache: dict[tuple[int, int, int], PasswordHasher] = {}
_dummy_hash: str | None = None


def get_hasher(settings: Settings | None = None) -> PasswordHasher:
    s = settings or get_settings()
    key = (s.argon2_time_cost, s.argon2_memory_kib, s.argon2_parallelism)
    h = _hasher_cache.get(key)
    if h is None:
        h = PasswordHasher(time_cost=key[0], memory_cost=key[1], parallelism=key[2])
        _hasher_cache[key] = h
    return h


def _get_dummy_hash(hasher: PasswordHasher) -> str:
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hasher.hash("not-a-real-password-transactiq")
    return _dummy_hash


def hash_password(password: str, settings: Settings | None = None) -> str:
    return get_hasher(settings).hash(password)


def verify_password(stored: str | None, candidate: str, settings: Settings | None = None) -> bool:
    hasher = get_hasher(settings)
    target = stored if stored is not None else _get_dummy_hash(hasher)
    try:
        hasher.verify(target, candidate)
        return stored is not None
    except (VerifyMismatchError, InvalidHashError):
        return False


def check_needs_rehash(stored: str, settings: Settings | None = None) -> bool:
    return get_hasher(settings).check_needs_rehash(stored)


def check_policy(password: str, *, email: str, name: str, company: str = "") -> list[str]:
    errs: list[str] = []
    if not 10 <= len(password) <= 128:
        errs.append("Use between 10 and 128 characters.")
    user_inputs = [v for v in (email, email.split("@")[0] if "@" in email else "", name, company) if v]
    result = zxcvbn(password[:72], user_inputs=user_inputs)
    if result["score"] < 3:
        errs.append("Choose a less guessable password.")
    return errs
