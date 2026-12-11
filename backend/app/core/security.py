from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain_password: str) -> str:
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    return pwd_context.verify(plain_password, password_hash)


def hash_token(raw_token: str) -> str:
    """对 Refresh Token 计算 SHA-256 不可逆摘要用于数据库持久化"""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(
    subject: str | int,
    extra_claims: dict[str, Any] | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    payload: dict[str, Any] = {
        "sub": str(subject),
        "type": "access",
        "jti": uuid4().hex,
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": now,
        "exp": expire,
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token_with_meta(
    subject: str | int,
    expires_delta: timedelta | None = None,
    jti: str | None = None,
) -> tuple[str, str, datetime]:
    """签发 Refresh Token 并返回 (token, jti, expires_at)"""
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS))
    token_jti = jti or uuid4().hex
    payload: dict[str, Any] = {
        "sub": str(subject),
        "type": "refresh",
        "jti": token_jti,
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": now,
        "exp": expire,
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, token_jti, expire


def create_refresh_token(
    subject: str | int,
    expires_delta: timedelta | None = None,
) -> str:
    token, _, _ = create_refresh_token_with_meta(subject=subject, expires_delta=expires_delta)
    return token


def decode_token(token: str) -> dict[str, Any]:
    """解码并严格验证 JWT 签名、有效期、签发者 (iss) 与受众 (aud)，失败抛出 JWTError"""
    return jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        issuer=settings.JWT_ISSUER,
        audience=settings.JWT_AUDIENCE,
        options={
            "verify_iss": True,
            "verify_aud": True,
            "require_exp": True,
            "require_iat": True,
            "require_sub": True,
        },
    )


class CredentialCipher:
    """使用 Fernet (AES-128-CBC + HMAC-SHA256) 保护网络设备登录凭据"""

    def __init__(self, key: str) -> None:
        self._fernet = Fernet(key.encode("utf-8"))

    def encrypt(self, plaintext: str | None) -> str | None:
        if plaintext is None or plaintext == "":
            return None
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str | None) -> str | None:
        if ciphertext is None or ciphertext == "":
            return None
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError("凭据解密失败：密钥不匹配或密文已损坏") from exc


credential_cipher = CredentialCipher(settings.CREDENTIAL_ENCRYPTION_KEY)

__all__ = [
    "JWTError",
    "hash_password",
    "verify_password",
    "hash_token",
    "create_access_token",
    "create_refresh_token",
    "create_refresh_token_with_meta",
    "decode_token",
    "credential_cipher",
]
