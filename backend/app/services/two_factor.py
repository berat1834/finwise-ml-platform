"""Two-step verification with time-based one-time codes (TOTP, RFC 6238).

The same standard as Google Authenticator and Microsoft Authenticator: the server and the
phone share a secret, and both turn the current 30-second window into a 6-digit code.
The secret is stored encrypted, and a used window cannot be used again.
"""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

import segno
from cryptography.fernet import Fernet
from werkzeug.security import check_password_hash, generate_password_hash

ISSUER = "FinWise"
STEP_SECONDS = 30
DIGITS = 6
RECOVERY_CODES = 8


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(
        base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1
    ).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 10**DIGITS:0{DIGITS}d}"


def matching_step(secret: str, code, last_step=None, now=None) -> int | None:
    """The window the code belongs to, allowing one window of clock difference.

    Windows up to ``last_step`` were used already and are refused.
    """
    code = str(code or "").replace(" ", "").strip()
    if len(code) != DIGITS or not code.isdigit():
        return None
    current = int((time.time() if now is None else now) // STEP_SECONDS)
    for step in (current - 1, current, current + 1):
        if last_step is not None and step <= last_step:
            continue
        if hmac.compare_digest(code_at(secret, step), code):
            return step
    return None


def provisioning_uri(secret: str, username: str) -> str:
    label = quote(f"{ISSUER}:{username}")
    return (
        f"otpauth://totp/{label}?secret={secret}&issuer={quote(ISSUER)}"
        f"&algorithm=SHA1&digits={DIGITS}&period={STEP_SECONDS}"
    )


def qr_data_uri(uri: str) -> str:
    return segno.make(uri, error="m").svg_data_uri(scale=5, border=2)


def _fernet(key: str) -> Fernet:
    return Fernet(
        base64.urlsafe_b64encode(hashlib.sha256(f"totp:{key}".encode()).digest())
    )


def seal(secret: str, key: str) -> str:
    """Encrypts the secret with a key derived from the app's SECRET_KEY."""
    return _fernet(key).encrypt(secret.encode()).decode()


def unseal(sealed: str, key: str) -> str:
    return _fernet(key).decrypt(sealed.encode()).decode()


def new_recovery_codes() -> tuple[list[str], list[str]]:
    """(codes to show once, hashes to store). Each code works a single time."""
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    codes = [
        "-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(2))
        for _ in range(RECOVERY_CODES)
    ]
    return codes, [generate_password_hash(c) for c in codes]


def use_recovery_code(hashes: list[str], code) -> list[str] | None:
    """The remaining hashes when the code is valid, else None."""
    code = str(code or "").strip().lower()
    for i, hashed in enumerate(hashes or []):
        if code and check_password_hash(hashed, code):
            return hashes[:i] + hashes[i + 1 :]
    return None
