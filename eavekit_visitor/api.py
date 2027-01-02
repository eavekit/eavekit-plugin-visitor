import hmac
from typing import Annotated, Any, Literal

from eavekit import Refuse, i18n, public
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from fastapi import Path as InPath
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as Db_

from . import github, names
from .service import COOKIE, FRESH, HALF, People
from .store import Face, Person, Session, digest, now_ms
from .text import T

Pid = Annotated[str, InPath(max_length=32, pattern="^[0-9a-f]+$")]
HOUR, DAY = 3600, 86_400


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def fits(cls, value):
        """数据库存不下的字符，在这里就拦住。"""
        if isinstance(value, str) and ("\0" in value or any("\ud800" <= c <= "\udfff" for c in value)):
            raise HTTPException(422, i18n.local(T("bad.text")))
        return value


class Mail(Strict):
    mail: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=200, pattern=r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9\-]+(\.[a-zA-Z0-9\-]+)+$")]


class Code(Strict):
    code: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{6}$")]


class NewName(Strict):
    name: str = Field(max_length=100)


class Profile(Strict):
    name: str | None = Field(None, max_length=100)
    link: str | None = Field(None, max_length=300)
    notify: bool | None = None


class Out(Strict):
    all: bool = False


class Gone(Strict):
    comments: Literal["keep", "delete"]


class State(Strict):
    trusted: bool | None = None
    blocked: bool | None = None


def build(kit, people: People) -> APIRouter:
    host, api = kit.host, APIRouter()
    Db = Annotated[Db_, host.db()]
    Me = Annotated[Any, host.user("visitor:manage")]

    # ---------- 进门先查 ----------
    def opened(response: Response) -> None:
        response.headers["Cache-Control"] = "no-store"
        if not people.on:
            raise HTTPException(404, i18n.local(T("off")))

    def from_site(request: Request) -> None:
        """改东西的都只收网站自己发来的，别的网站借不了访客的登录状态。"""
        if not people.set("site") or request.headers.get("origin") != people.set("site"):
            raise HTTPException(403, i18n.local(T("outside")))

    def source(request: Request) -> str:
        return kit.service("vault").tag("ip", host.client_ip(request))

    def now_in(request: Request, db: Db) -> Person:
        if not (person := people.person(db, request)):
            raise HTTPException(401, i18n.local(T("sign.in")))
        return person

    def just_in(request: Request, db: Db) -> Person:
        """注销和换邮箱，要刚登录不久，免得别人借用没锁的电脑。"""
        person, row = now_in(request, db), people.session(db, request)
        if row.created < now_ms() - FRESH:
            raise HTTPException(403, i18n.local(T("sign.again")))
        return person

    Tag, Here, Fresh = Annotated[str, Depends(source)], Annotated[Person, Depends(now_in)], Annotated[Person, Depends(just_in)]
    reading, writing = [Depends(opened)], [Depends(opened), Depends(from_site)]

    def only(way: str) -> None:
        if way not in people.ways:
            raise HTTPException(404, i18n.local(T("off.way")))

    def allowed(db: Db_, tag: str) -> None:
        if kit.service("safety").banned(db, tag):
            raise HTTPException(403, i18n.local(T("banned")))

    # ---------- Cookie ----------
    def put(response: Response, name: str, value: str, seconds: int, same: str) -> None:
        response.set_cookie(name, value, max_age=seconds, secure=True, httponly=True, samesite=same, path="/")

    def half(response: Response, key: str) -> None:
        put(response, HALF, key, 600 if key else 0, "lax")  # 从 GitHub 跳回来要带着它，所以是 lax

    def let_in(db: Db_, response: Response, person: Person, how: str) -> None:
        put(response, COOKIE, people.enter(db, person), people.set("days") * DAY, "strict")
        half(response, "")
        host.audit(db, None, f"visitor.{how}", person.id)

    # ---------- 登录 ----------
    @api.get("/v1/visitor/me", dependencies=[public("留言框要知道现在是谁，没登录时只说有哪几种登录方式")])
    def me(request: Request, response: Response, db: Db):
        """现在是谁，开着哪几种登录方式"""
        response.headers["Cache-Control"] = "no-store"
        if not people.on:
            return {"on": False, "ways": [], "me": None, "step": ""}
        person = people.person(db, request)
        waiting = None if person else people.halfway(db, request, "name")
        mine = people.mine(db, person) if person else None
        return {"on": True, "ways": people.ways, "me": mine, "step": "name" if waiting else "", "hint": waiting.github_name if waiting else ""}

    def send_code(db: Db_, request: Request, response: Response, later: BackgroundTasks, tag: str, mail: str, person: str = "") -> dict:
        only("mail")
        allowed(db, tag)
        box = kit.service("vault").tag("visitor.box", names.box(mail))
        if not people.hit("source", tag, 10, HOUR):
            raise HTTPException(429, i18n.local(T("often")))
        if not people.hit("minute", box, 1, 60):
            raise HTTPException(429, i18n.local(T("minute")))
        if not (people.hit("hour", box, 5, HOUR) and people.hit("day", box, 10, DAY)):
            raise HTTPException(429, i18n.local(T("many")))
        if not people.hit("all", "all", people.set("mails_a_day"), DAY):
            raise HTTPException(429, i18n.local(T("full")))
        key, letter = people.post_code(db, request, mail, person)
        db.commit()
        half(response, key)
        later.add_task(kit.service("mail").now, letter)
        return {"wait": 60}

    def check_code(db: Db_, request: Request, tag: str, code: str, person: str = "") -> tuple[str, str]:
        """对了返回（这一次的编号，邮箱）。错了和过期了说的话一样。"""
        row = people.halfway(db, request, "code")
        good = row and row.person == person and people.spend(db, row.hash) and people.right(row, code)
        db.commit()  # 错的也要记下来
        if not good:
            if row and not people.hit("wrong", tag, 30, HOUR):
                kit.service("safety").strike(db, tag, T("strike.code"))
                db.commit()
            raise HTTPException(422, i18n.local(T("bad.code")))
        return row.hash, kit.service("vault").open("visitor.mail", row.mail)

    @api.post("/v1/visitor/mail", dependencies=[public("还没登录才要用它。靠限频挡住拿它乱发信的"), *writing])
    def mail_start(body: Mail, request: Request, response: Response, later: BackgroundTasks, db: Db, tag: Tag):
        """发验证码。邮箱注册过没有，回答都一样"""
        return send_code(db, request, response, later, tag, body.mail)

    @api.post("/v1/visitor/mail/code", dependencies=[public("还没登录才要用它。凭发到邮箱的验证码"), *writing])
    def mail_code(body: Code, request: Request, response: Response, db: Db, tag: Tag):
        """交验证码。第一次来的，接着起名字"""
        h, mail = check_code(db, request, tag, body.code)
        person = people.by_mail(db, mail)
        if person:
            people.forget(db, h)
            let_in(db, response, person, "login")
            db.commit()
            return {"me": people.mine(db, person), "step": ""}
        half(response, people.begin(db, request, step="name", mail=people.vault.seal("visitor.mail", mail)))
        db.commit()
        return {"me": None, "step": "name"}

    def home(back: str, why: str = "") -> RedirectResponse:
        """跳回网站的留言框。整页跳转时出了错，也回去说，不给访客看一行代码。"""
        ask = f"?login={why}" if why else ""
        return RedirectResponse(f"{people.set('site')}{back}{ask}#comments", 303, {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    @api.get("/v1/visitor/github", dependencies=[public("跳到 GitHub 授权，不要任何权限"), *reading])
    def github_start(request: Request, db: Db, tag: Tag, back: str = Query("/", max_length=300)):
        """去 GitHub"""
        back = names.back(back)
        if "github" not in people.ways or request.headers.get("sec-fetch-site") == "cross-site":  # 别的网站不能替访客点登录
            return home(back, "failed")
        if kit.service("safety").banned(db, tag) or not people.hit("github", tag, 20, HOUR):
            return home(back, "slow")
        key, url = people.to_github(db, request, back)
        db.commit()
        out = RedirectResponse(url, 303, {"Cache-Control": "no-store"})
        half(out, key)
        return out

    @api.get("/v1/visitor/github/done", dependencies=[public("GitHub 授权完回到这里，凭一次性的 state 和 PKCE，只认发起的浏览器"), *reading])
    def github_done(request: Request, db: Db, code: str = Query("", max_length=200), state: str = Query("", max_length=200)):
        """GitHub 回来，记下登录，跳回原来那一页"""
        row = people.halfway(db, request, "github")
        good = row and hmac.compare_digest(row.state.encode(), digest(state).encode())
        back = row.back if good else "/"
        failed = home(back, "failed")
        if not good:
            return failed
        try:
            verifier = people.vault.open("visitor.pkce", row.verifier)
        except ValueError:
            return failed
        people.forget(db, row.hash)  # 只能用一次
        db.commit()
        half(failed, "")
        if not code or "github" not in people.ways:  # 访客点了取消
            return failed
        try:
            user = github.who(people.set("github_id"), people.set("github_secret"), code, verifier, people.done)
        except github.Failed:
            return failed
        out = home(back)
        person = db.query(Person).filter(Person.github == user.id).one_or_none()
        if person:
            person.github_name = user.name
            let_in(db, out, person, "login")
        else:
            half(out, people.begin(db, request, step="name", github=user.id, github_name=user.name, face=user.face[:300]))
        db.commit()
        return out

    @api.post("/v1/visitor/name", dependencies=[public("验过邮箱或 GitHub、还没有账号的人起名字"), *writing])
    def new_name(body: NewName, request: Request, response: Response, db: Db, tag: Tag):
        """起名字，建账号"""
        allowed(db, tag)
        row = people.halfway(db, request, "name")
        if not row:
            raise HTTPException(401, i18n.local(T("late")))
        if not people.hit("name", tag, 30, HOUR):
            raise HTTPException(429, i18n.local(T("tries")))
        mail = people.vault.open("visitor.mail", row.mail) if row.mail else ""
        h, gid, gname, face = row.hash, row.github, row.github_name, row.face
        person = Person(name="", mail=row.mail, mail_tag=people.mail_tag(mail) if mail else None, github=gid, github_name=gname)
        try:
            db.add(person)
            db.flush()
            person.name = people.claim(db, body.name, person.id)
            db.flush()
        except IntegrityError:  # 同一刻有人占了这个名字，或者同一个人在两处一起注册
            db.rollback()
            raise HTTPException(409, i18n.local(T("name.race"))) from None
        people.forget(db, h)
        let_in(db, response, person, "new")
        db.commit()
        if gid and (got := github.face(face)):  # 账号先建好，头像取不到也不要紧
            db.add(Face(person=person.id, kind=got[0], body=got[1]))
            db.commit()
        return {"me": people.mine(db, person)}

    @api.get("/v1/visitor/face/{pid}", dependencies=[public("留言旁边的头像")])
    def face(pid: Pid, db: Db):
        """GitHub 头像，存在自己这里的"""
        if not people.on or not (row := db.get(Face, pid)):
            raise HTTPException(404, i18n.local(T("no.face")))
        safe = {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox", "Cache-Control": "public, max-age=86400",
                "Cross-Origin-Resource-Policy": "same-site"}
        return Response(row.body, media_type=row.kind, headers=safe)

    # ---------- 自己的账号 ----------
    @api.post("/v1/visitor/me", dependencies=[public("改自己的资料，凭访客的登录状态"), *writing])
    def change(body: Profile, person: Here, db: Db):
        """改名字、网址，开关回复通知"""
        if person.blocked:
            raise HTTPException(403, i18n.local(T("stopped")))
        if body.name is not None and names.clean(body.name) != person.name:
            if not people.hit("rename", person.id, 3, DAY):
                raise HTTPException(429, i18n.local(T("name.daily")))
            try:
                person.name = people.claim(db, body.name, person.id)
                db.flush()
            except IntegrityError:
                db.rollback()
                raise HTTPException(409, i18n.local(T("name.used"))) from None
        if body.link is not None:
            person.link = names.web(body.link)
            if body.link.strip() and not person.link:
                raise HTTPException(422, i18n.local(T("bad.link")))
        if body.notify is not None:
            person.notify = body.notify
        db.commit()
        return {"me": people.mine(db, person)}

    @api.post("/v1/visitor/me/mail", dependencies=[public("补邮箱或换邮箱，要刚登录不久"), *writing])
    def my_mail(body: Mail, request: Request, response: Response, later: BackgroundTasks, person: Fresh, db: Db, tag: Tag):
        """给新邮箱发验证码"""
        if person.blocked:
            raise HTTPException(403, i18n.local(T("stopped")))
        return send_code(db, request, response, later, tag, body.mail, person.id)

    @api.post("/v1/visitor/me/mail/code", dependencies=[public("补邮箱或换邮箱的第二步，凭发到新邮箱的验证码"), *writing])
    def my_mail_code(body: Code, request: Request, response: Response, person: Fresh, db: Db, tag: Tag):
        """交验证码，换上新邮箱"""
        h, mail = check_code(db, request, tag, body.code, person.id)
        other = people.by_mail(db, mail)
        if other and other.id != person.id:
            raise HTTPException(409, i18n.local(T("mail.used")))
        old = people.open_mail(person)
        person.mail, person.mail_tag = people.vault.seal("visitor.mail", mail), people.mail_tag(mail)
        people.forget(db, h)
        db.query(Session).filter(Session.person == person.id, Session.hash != people.session(db, request).hash).delete()  # 别的设备都退出
        host.audit(db, None, "visitor.mail", person.id)
        if old and old != mail and (box := kit.service("mail")):
            box.later(db, f"visitor moved {h[:32]}", old, i18n.local(T("moved.title")), i18n.local(T("moved.text", site=people.set("site"))))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, i18n.local(T("mail.used"))) from None
        half(response, "")
        return {"me": people.mine(db, person)}

    @api.post("/v1/visitor/out", dependencies=[public("退出，没登录也不报错"), *writing])
    def out(body: Out, request: Request, response: Response, db: Db):
        """退出，可以连别的设备一起"""
        if row := people.session(db, request):
            db.query(Session).filter(Session.person == row.person if body.all else Session.hash == row.hash).delete()
            db.commit()
        put(response, COOKIE, "", 0, "strict")
        return {"ok": True}

    @api.post("/v1/visitor/gone", dependencies=[public("注销自己的账号，要刚登录不久"), *writing])
    def gone(body: Gone, response: Response, person: Fresh, db: Db):
        """注销，马上生效"""
        if person.blocked:  # 不然停用的人注销了再来就行
            raise HTTPException(403, i18n.local(T("stopped.gone")))
        host.audit(db, None, "visitor.gone", person.id, body.comments)
        people.purge(db, person, body.comments)
        db.commit()
        put(response, COOKIE, "", 0, "strict")
        return {"ok": True}

    # ---------- 站长 ----------
    def pick(db: Db_, pid: str) -> Person:
        if not (person := db.get(Person, pid)):
            raise Refuse(T("no.person"), 404)
        return person

    @api.get("/admin/visitors")
    def listing(user: Me, db: Db, q: str = Query("", max_length=200), before: int | None = None):
        """访客的账号，新来的在前。能搜名字、GitHub 用户名和完整的邮箱"""
        return people.listing(db, q.replace("\0", "").strip(), before)

    @api.post("/admin/visitors/{pid}/state")
    def state(pid: Pid, body: State, user: Me, db: Db):
        """停用或恢复，以后免审或照常审"""
        person = pick(db, pid)
        for key, value in body.model_dump(exclude_none=True).items():
            setattr(person, key, value)
            host.audit(db, user, "visitor.state", pid, f"{key} {'on' if value else 'off'}")
        db.commit()
        return people.full(person)

    @api.post("/admin/visitors/{pid}/delete")
    def remove(pid: Pid, body: Gone, user: Me, db: Db):
        """替他注销"""
        person = pick(db, pid)
        host.audit(db, user, "visitor.delete", pid, body.comments)
        people.purge(db, person, body.comments)
        db.commit()
        return {"ok": True}

    return api
