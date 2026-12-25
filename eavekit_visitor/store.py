import hashlib
import secrets
import time

from sqlalchemy import BigInteger, LargeBinary, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now_ms() -> int:
    return int(time.time() * 1000)


def new_id() -> str:
    return secrets.token_hex(16)


def new_key() -> str:
    return secrets.token_urlsafe(32)


def digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


class Base(DeclarativeBase):
    type_annotation_map = {int: BigInteger}


class Person(Base):
    """访客的账号"""
    __tablename__ = "visitor_people"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(24))
    link: Mapped[str] = mapped_column(String(300), default="")
    mail: Mapped[str] = mapped_column(Text, default="")  # 加密
    mail_tag: Mapped[str | None] = mapped_column(String(64), unique=True)  # 查重用的指纹
    github: Mapped[int | None] = mapped_column(unique=True)  # 数字编号，改了用户名也不变
    github_name: Mapped[str] = mapped_column(String(60), default="")
    notify: Mapped[bool] = mapped_column(default=True)  # 有人回复时发信
    trusted: Mapped[bool] = mapped_column(default=False)  # 站长点过“以后免审”
    blocked: Mapped[bool] = mapped_column(default=False)
    created: Mapped[int] = mapped_column(default=now_ms)
    seen: Mapped[int] = mapped_column(default=now_ms)  # 最近一次登录

    @property
    def way(self) -> str:
        return "github" if self.github is not None else "mail"


class Name(Base):
    """用过的名字。改了名，旧的也不让给别人，不然能顶着旧留言冒用"""
    __tablename__ = "visitor_names"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)  # 去掉空格、换掉相似字以后的样子
    person: Mapped[str] = mapped_column(String(32), index=True)


class Gone(Base):
    """注销了的账号，只剩编号和留言怎么办。当时没开着的插件，以后照它补上"""
    __tablename__ = "visitor_gone"
    person: Mapped[str] = mapped_column(String(32), primary_key=True)
    comments: Mapped[str] = mapped_column(String(10))  # keep 或 delete


class Face(Base):
    """GitHub 的头像，取一次存下，访客看留言时不用连 GitHub"""
    __tablename__ = "visitor_faces"
    person: Mapped[str] = mapped_column(String(32), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    body: Mapped[bytes] = mapped_column(LargeBinary)


class Session(Base):
    """登录状态，Cookie 只存指纹"""
    __tablename__ = "visitor_sessions"
    hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    person: Mapped[str] = mapped_column(String(32), index=True)
    created: Mapped[int] = mapped_column(default=now_ms)
    until: Mapped[int]


class Try(Base):
    """登录到一半的，绑着发起的那个浏览器。用完就删"""
    __tablename__ = "visitor_tries"
    hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    step: Mapped[str] = mapped_column(String(10))  # code 等验证码，github 等 GitHub 回来，name 验过了等起名字
    person: Mapped[str] = mapped_column(String(32), default="")  # 登录着的人在补邮箱
    mail: Mapped[str] = mapped_column(Text, default="")  # 加密
    code: Mapped[str] = mapped_column(String(64), default="")  # 验证码的指纹
    left: Mapped[int] = mapped_column(default=0)  # 还能试几次
    state: Mapped[str] = mapped_column(String(64), default="")
    verifier: Mapped[str] = mapped_column(Text, default="")  # PKCE 的原文，加密
    back: Mapped[str] = mapped_column(String(300), default="")
    github: Mapped[int | None]
    github_name: Mapped[str] = mapped_column(String(60), default="")
    face: Mapped[str] = mapped_column(String(300), default="")  # 头像在 GitHub 的地址，建好账号再去取
    until: Mapped[int]
