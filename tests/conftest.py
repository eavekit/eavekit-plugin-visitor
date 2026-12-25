"""一个假的站点。默认用 SQLite，EAVEKIT_TEST_DB 指到 PostgreSQL 的空库就换成它，会清空那个库的 public。"""

import os
import re

import pytest
from eavekit import Host, Kit, Plugin
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from safe import Safe
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import QueuePool

from eavekit_visitor import Visitor

PG = os.environ.get("EAVEKIT_TEST_DB")
# 能力由假的站点自己给，和真站点在 site.toml 里写 [replace] 一样
OURS = {"eavekit/eavekit-plugin-safety": "site"}
SITE, HOME = "https://www.example.com", "https://talk.example.com"


class Me:
    id = 1

    def __init__(self, perms=()):
        self.perms = set(perms)


class Site(Host):
    """请求头 x-can 写着有哪些权限，不带就是没登录。"""

    def __init__(self, folder):
        # 只有一个连接：一个请求占了两个就会卡住，测试里马上能发现
        self.eng = create_engine(PG or f"sqlite:///{folder}/t.db", poolclass=QueuePool, pool_size=1, max_overflow=0, pool_timeout=3)
        self.log = []
        self.stored = {"visitor_on": True, "visitor_site": SITE, "visitor_home": HOME, "visitor_github_id": "app", "visitor_github_secret": "hush",
                       "visitor_reserved": "站长, 沐阳"}
        if PG:
            with self.eng.begin() as c:
                c.execute(text("DROP SCHEMA public CASCADE"))
                c.execute(text("CREATE SCHEMA public"))

    def engine(self):
        return self.eng

    def session(self):
        return Session(self.eng)

    def db(self):
        def get():
            with self.session() as db:
                yield db

        return Depends(get)

    def user(self, *perms):
        def who(x_can: str | None = Header(None)):
            if x_can is None:
                raise HTTPException(401)
            if set(perms) - set(x_can.split()):
                raise HTTPException(403)
            return Me(x_can.split())

        return Depends(who)

    def can(self, user, perm):
        return perm in user.perms

    def setting(self, key, default=None):
        return self.stored.get(key, default)

    def client_ip(self, request):
        return request.headers.get("x-ip", "1.1.1.1")

    def audit(self, db, user, action, target="", detail="", request=None):
        self.log.append((user and user.id, action, detail))


class Box:
    """假的能力 mail：排着的放 waiting，叫到了才进 box。"""

    on = True

    def __init__(self):
        self.waiting, self.box = {}, []

    def later(self, db, key, to, subject, text, *, minutes=0, stop=""):
        self.waiting[key] = to, subject, text

    def cancel(self, db, key):
        return self.waiting.pop(key, None) is not None

    def now(self, key):
        if key in self.waiting:
            self.box.append(self.waiting.pop(key))

    @property
    def code(self):
        return re.search(r"\d{6}", self.box[-1][2]).group()


class MailPlugin(Plugin):
    name, protocol, provides = "mail", "0.1", ("mail",)

    def setup(self, kit):
        kit.provide("mail", Box())


class Listener(Plugin):
    """假的评论插件，只听注销。"""

    name, protocol = "comments", "0.1"

    def __init__(self):
        self.heard = []
        self.on = {"visitor.purged": lambda db, pid, how: self.heard.append((pid, how))}


@pytest.fixture
def site(tmp_path):
    it = Site(tmp_path)
    yield it
    it.eng.dispose()


@pytest.fixture
def kit(site):
    it = Kit(site, [Safe(), MailPlugin(), Listener(), Visitor()], replace=OURS)
    it.prepare()
    it.start()
    yield it
    it.stop()


@pytest.fixture
def post(kit):
    return kit.service("mail")


@pytest.fixture
def app(kit):
    it = FastAPI()
    it.include_router(kit.router())
    return it


@pytest.fixture
def browser(app):
    """每调一次是一个新浏览器。"""
    return lambda ip="1.1.1.1": TestClient(app, base_url=HOME, headers={"origin": SITE, "x-ip": ip}, follow_redirects=False)


@pytest.fixture
def join(browser, post):
    """用邮箱注册好的浏览器。"""
    def new(mail="a@example.com", name="小乙", ip="1.1.1.1"):
        it = browser(ip)
        assert it.post("/v1/visitor/mail", json={"mail": mail}).status_code == 200
        assert it.post("/v1/visitor/mail/code", json={"code": post.code}).json()["step"] == "name"
        got = it.post("/v1/visitor/name", json={"name": name})
        assert got.status_code == 200, got.text
        it.me = got.json()["me"]
        return it
    return new


@pytest.fixture
def owner(app):
    return TestClient(app, base_url=HOME, headers={"x-can": "visitor:manage"})
