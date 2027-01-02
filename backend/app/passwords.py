"""Password input validation and legacy bcrypt compatibility helpers."""

BCRYPT_MAX_PASSWORD_BYTES = 72


def password_validation_error(password):
    """Return a safe validation message for a new password, or None."""
    if "\x00" in password:
        return "Password cannot contain null bytes"
    if len(password) < 8:
        return "Password must be at least 8 characters"
    if len(password.encode("utf-8")) > BCRYPT_MAX_PASSWORD_BYTES:
        return "Password must not exceed 72 UTF-8 bytes"
    return None


def verify_password_hash(bcrypt, stored_hash, password):
    """Verify bcrypt hashes, preserving pre-bcrypt-5 truncation semantics.

    Older bcrypt releases silently used only the first 72 password bytes.
    Keep that behavior for existing accounts while new passwords are rejected
    above the limit, so bcrypt 5+ cannot raise a ValueError during login.
    """
    candidate = password.encode("utf-8")[:BCRYPT_MAX_PASSWORD_BYTES]
    if b"\x00" in candidate:
        return False
    return bcrypt.check_password_hash(stored_hash, candidate)
