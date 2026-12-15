"""Signed tokens for the store reports (services/stores.py), with no extra packages: App Store Connect wants a JWT
signed with the team key (ES256, P-256), a Google service account a JWT signed with its RSA key (RS256). Only the
signing a client does: read a PEM private key and sign. The keys never leave the AdForge machine."""
import base64
import hashlib
import json
import secrets

# ---------- a minimal DER reader (enough for PKCS#8 / SEC1 / PKCS#1 private keys) ----------


def _tlv(buf: bytes, i: int) -> tuple[int, bytes, int]:
    """The element at i: (tag, contents, index after it)."""
    tag, n = buf[i], buf[i + 1]
    i += 2
    if n & 0x80:
        k = n & 0x7F
        n = int.from_bytes(buf[i:i + k], "big")
        i += k
    return tag, buf[i:i + n], i + n


def _items(buf: bytes) -> list[tuple[int, bytes]]:
    out, i = [], 0
    while i < len(buf):
        tag, body, i = _tlv(buf, i)
        out.append((tag, body))
    return out


def _seq(der: bytes) -> list[tuple[int, bytes]]:
    tag, body, _ = _tlv(der, 0)
    if tag != 0x30:
        raise ValueError("not a DER sequence")
    return _items(body)


def pem_der(pem: str) -> tuple[str, bytes]:
    """The PEM's label (e.g. 'PRIVATE KEY') and its DER bytes."""
    lines = [ln.strip() for ln in pem.strip().splitlines() if ln.strip()]
    if not lines or not lines[0].startswith("-----BEGIN "):
        raise ValueError("not a PEM key")
    label = lines[0][len("-----BEGIN "):].rstrip("-")
    return label, base64.b64decode("".join(ln for ln in lines if not ln.startswith("-----")))


_OID_EC = bytes.fromhex("2a8648ce3d0201")  # 1.2.840.10045.2.1 ecPublicKey
_OID_P256 = bytes.fromhex("2a8648ce3d030107")  # 1.2.840.10045.3.1.7 prime256v1
_OID_RSA = bytes.fromhex("2a864886f70d010101")  # 1.2.840.113549.1.1.1 rsaEncryption


def _pkcs8(der: bytes) -> tuple[bytes, bytes]:
    """(algorithm OID, inner key DER) of a PKCS#8 PrivateKeyInfo."""
    items = _seq(der)
    alg = _items(items[1][1])
    return alg[0][1], items[2][1]


def ec_private_key(pem: str) -> int:
    """The P-256 private number of an Apple .p8 (PKCS#8) or an 'EC PRIVATE KEY' (SEC1) PEM."""
    label, der = pem_der(pem)
    if label == "PRIVATE KEY":
        oid, der = _pkcs8(der)
        if oid != _OID_EC:
            raise ValueError("not an EC key")
    elif label != "EC PRIVATE KEY":
        raise ValueError(f"unexpected key type {label}")
    items = _seq(der)  # ECPrivateKey: version, privateKey, [0] parameters, [1] publicKey
    for tag, body in items[2:]:
        if tag == 0xA0 and _items(body)[0][1] != _OID_P256:
            raise ValueError("the EC key is not on P-256")
    return int.from_bytes(items[1][1], "big")


def rsa_private_key(pem: str) -> tuple[int, int]:
    """(n, d) of an RSA private key PEM (PKCS#8, as in a Google service account's JSON, or PKCS#1)."""
    label, der = pem_der(pem)
    if label == "PRIVATE KEY":
        oid, der = _pkcs8(der)
        if oid != _OID_RSA:
            raise ValueError("not an RSA key")
    elif label != "RSA PRIVATE KEY":
        raise ValueError(f"unexpected key type {label}")
    items = _seq(der)  # version, n, e, d, ...
    return int.from_bytes(items[1][1], "big"), int.from_bytes(items[3][1], "big")


# ---------- P-256 ----------
P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
A = P - 3
B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
     0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)


def _add(p1, p2):
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    (x1, y1), (x2, y2) = p1, p2
    if x1 == x2 and (y1 + y2) % P == 0:
        return None
    if p1 == p2:
        m = (3 * x1 * x1 + A) * pow(2 * y1, -1, P) % P
    else:
        m = (y2 - y1) * pow(x2 - x1, -1, P) % P
    x3 = (m * m - x1 - x2) % P
    return x3, (m * (x1 - x3) - y1) % P


def _mul(k: int, pt=G):
    out = None
    while k:
        if k & 1:
            out = _add(out, pt)
        pt = _add(pt, pt)
        k >>= 1
    return out


def public_point(d: int):
    return _mul(d)


def es256_sign(msg: bytes, d: int) -> bytes:
    """ECDSA P-256 / SHA-256, as JWS wants it: r and s, 32 bytes each."""
    z = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    while True:
        k = secrets.randbelow(N - 1) + 1
        r = _mul(k)[0] % N
        if not r:
            continue
        s = pow(k, -1, N) * (z + r * d) % N
        if s:
            return r.to_bytes(32, "big") + s.to_bytes(32, "big")


def es256_verify(msg: bytes, sig: bytes, pub) -> bool:
    r, s = int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big")
    if not (0 < r < N and 0 < s < N):
        return False
    z = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    w = pow(s, -1, N)
    pt = _add(_mul(z * w % N), _mul(r * w % N, pub))
    return pt is not None and pt[0] % N == r


_SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


def rs256_sign(msg: bytes, n: int, d: int) -> bytes:
    """RSASSA-PKCS1-v1_5 with SHA-256."""
    size = (n.bit_length() + 7) // 8
    t = _SHA256_PREFIX + hashlib.sha256(msg).digest()
    em = b"\x00\x01" + b"\xff" * (size - len(t) - 3) + b"\x00" + t
    return pow(int.from_bytes(em, "big"), d, n).to_bytes(size, "big")


# ---------- JWT ----------
def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def jwt(header: dict, claims: dict, sign) -> str:
    head = _b64(json.dumps(header, separators=(",", ":")).encode()) + "." + _b64(json.dumps(claims, separators=(",", ":")).encode())
    return head + "." + _b64(sign(head.encode()))


def es256_jwt(claims: dict, pem: str, kid: str) -> str:
    d = ec_private_key(pem)
    return jwt({"alg": "ES256", "kid": kid, "typ": "JWT"}, claims, lambda m: es256_sign(m, d))


def rs256_jwt(claims: dict, pem: str, kid: str | None = None) -> str:
    n, d = rsa_private_key(pem)
    header = {"alg": "RS256", "typ": "JWT"} | ({"kid": kid} if kid else {})
    return jwt(header, claims, lambda m: rs256_sign(m, n, d))
