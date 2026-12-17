import hashlib
import hmac
import secrets

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${key.hex()}"

def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, key = stored.split("$")
        if scheme != "scrypt":
            return False
        calculated = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1, dklen=32)
        return hmac.compare_digest(calculated, bytes.fromhex(key))
    except (ValueError, AttributeError):
        return False
