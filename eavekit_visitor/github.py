"""和 GitHub 打交道：去授权、换令牌、读公开资料、取头像。不要任何权限，令牌读完资料就扔，不存。"""

import base64
import hashlib
import http.client
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlencode, urlsplit

WEB, API = "https://github.com", "https://api.github.com"
FACES = "avatars.githubusercontent.com"
KINDS = ((b"\x89PNG", "image/png"), (b"\xff\xd8\xff", "image/jpeg"), (b"GIF8", "image/gif"))
MOST = 200_000


class Failed(Exception):
    pass


@dataclass(frozen=True)
class User:
    id: int
    name: str
    face: str


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None  # 不跟着跳，免得把令牌带到别处


_open = urllib.request.build_opener(_Stay).open


def _get(url: str, form: dict | None = None, token: str = "", timeout: float = 10) -> bytes:
    head = {"Accept": "application/json", "User-Agent": "eavekit-visitor"} | ({"Authorization": f"Bearer {token}"} if token else {})
    try:
        with _open(urllib.request.Request(url, urlencode(form).encode() if form else None, head), timeout=timeout) as got:
            body = got.read(MOST + 1)
    except (OSError, http.client.HTTPException, ValueError) as e:  # 对方的原话可能带着凭据，只留错误的种类
        raise Failed(type(e).__name__) from None
    if len(body) > MOST:
        raise Failed("太大")  # i18n: 不显示
    return body


def challenge(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def door(client: str, state: str, verifier: str, done: str) -> str:
    ask = {"client_id": client, "redirect_uri": done, "state": state, "code_challenge": challenge(verifier), "code_challenge_method": "S256"}
    return f"{WEB}/login/oauth/authorize?{urlencode(ask)}"


def who(client: str, secret: str, code: str, verifier: str, done: str) -> User:
    form = {"client_id": client, "client_secret": secret, "code": code, "code_verifier": verifier, "redirect_uri": done}
    try:
        token = json.loads(_get(f"{WEB}/login/oauth/access_token", form))["access_token"]
        got = json.loads(_get(f"{API}/user", token=token))
        if type(got["id"]) is not int or got["id"] <= 0:
            raise Failed("编号不对")  # i18n: 不显示
        return User(got["id"], str(got["login"])[:60], str(got.get("avatar_url") or ""))
    except (KeyError, TypeError, ValueError) as e:
        raise Failed(type(e).__name__) from None


def face(url: str) -> tuple[str, bytes] | None:
    """取头像，只从 GitHub 放头像的地方取。取不到就算了，用昵称画的那个。"""
    try:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc != FACES:
            return None
        body = _get(f"https://{FACES}{parts.path}?{parts.query}&s=96" if parts.query else f"https://{FACES}{parts.path}?s=96", timeout=5)
    except (Failed, ValueError):
        return None
    if body[:4] == b"RIFF" and body[8:12] == b"WEBP":
        return "image/webp", body
    return next(((kind, body) for head, kind in KINDS if body.startswith(head)), None)
