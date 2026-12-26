"""访客的账号和登录状态。这里的函数都不提交，由调用的一方提交。"""

import hmac
import secrets
import threading
from dataclasses import dataclass

from eavekit import Refuse
from sqlalchemy import delete, func, or_, select, update

from . import github, names
from .store import Face, Gone, Name, Person, Session, Try, digest, new_key, now_ms

COOKIE, HALF = "__Host-visitor", "__Host-visitor-try"
MINUTE = 60_000
WAIT = 10 * MINUTE  # 登录到一半，最多等多久
FRESH = 10 * MINUTE  # 注销、换邮箱，要刚登录不久
TRIES = 5
NAMES = 10  # 一个账号一共能用过几个名字
MAIL = "visitor.mail"  # 加密的用途，定了不能改


@dataclass(frozen=True)
class Who:
    """给别的插件看的访客。"""
    id: str
    name: str
    link: str
    way: str
    trusted: bool


class People:
    """能力 visitor。"""

    def __init__(self, kit):
        self.kit, self.limits, self.lock = kit, {}, threading.Lock()

    # ---------- 设置 ----------
    def set(self, key: str):
        return self.kit.host.setting(f"visitor_{key}")

    @property
    def on(self) -> bool:
        """开着没有。开着但一种登录方式都没配好时也是真：那时谁都不能写，不会退回成不登录就能写。"""
        return bool(self.set("on"))

    @property
    def vault(self):
        return self.kit.service("vault")

    @property
    def ways(self) -> list[str]:
        """现在真能用的登录方式。"""
        mail, want = self.kit.service("mail"), self.set("ways")
        ready = {"mail": mail and mail.on, "github": self.set("github_id") and self.set("github_secret")}
        return [w for w in ("mail", "github") if w in want and ready[w]] if self.on and not self.misplaced() else []

    def misplaced(self) -> str:
        site, home = self.set("site"), self.set("home")
        if not (names.origin(site) and names.origin(home)):
            return "网站地址和访客接口地址格式错误，应为 https://www.example.com，末尾不带斜杠"
        return "" if names.same_family(site, home) else "网站和访客接口不在同一主域名下，访客无法保持登录"

    def wrong(self) -> str:
        """开着却用不了的原因，给告警用。"""
        return self.on and (self.misplaced() or not self.ways and "访客登录已启用，但邮箱和 GitHub 均未配置，目前所有人都无法评论") or ""

    def hit(self, what: str, who: str, most: int, seconds: int) -> bool:
        """限频。次数改了就换一个新的计数器。"""
        with self.lock:
            if self.limits.get(what, (None,))[0] != (most, seconds):
                self.limits[what] = (most, seconds), self.kit.service("safety").limiter(most, seconds)
            return self.limits[what][1].hit(who)

    # ---------- 给别的插件用的 ----------
    def who(self, db, request) -> Who | None:
        """这个请求是哪位访客，没登录是空。停用的抛 403。"""
        person = self.person(db, request)
        if person and person.blocked:
            raise Refuse("此账号已停用，无法评论", 403)
        return self.card(person) if person else None

    def must(self, db, request) -> Who:
        """没登录抛 401。"""
        if not (who := self.who(db, request)):
            raise Refuse("请先登录", 401)
        return who

    def hold(self, db, pid: str) -> bool:
        """写东西前占住这个账号，到提交为止他注销不了；已经注销了是假。"""
        same = update(Person).where(Person.id == pid).values(seen=Person.seen)  # 改成一样的，只为上锁，两种数据库都行
        return db.execute(same, execution_options={"synchronize_session": False}).rowcount == 1

    def gone(self, db, ids) -> dict[str, str]:
        """这些编号里谁注销了，留言怎么办：keep 或 delete。没听到事件的插件，靠它补上。"""
        ids, out = list(ids), {}
        for i in range(0, len(ids), 500):
            out |= {g.person: g.comments for g in db.scalars(select(Gone).where(Gone.person.in_(ids[i:i + 500])))}
        return out

    def mail_of(self, db, pid: str) -> str:
        """回复通知发到哪里。没有邮箱、关了通知或停用了，都是空。"""
        person = db.get(Person, pid) if self.on else None
        return self.open_mail(person) if person and person.notify and not person.blocked else ""

    def mute(self, db, pid: str) -> None:
        """不再给他发回复通知，邮件里的退订链接用。"""
        db.execute(update(Person).where(Person.id == pid).values(notify=False))

    def faces(self, db, ids) -> dict[str, str]:
        """有头像的给地址。"""
        return {pid: f"/v1/visitor/face/{pid}" for pid in db.scalars(select(Face.person).where(Face.person.in_(set(ids))))}

    def cards(self, db, ids) -> dict[str, dict]:
        """给审核的人看的。"""
        return {p.id: self.full(p) for p in db.scalars(select(Person).where(Person.id.in_(set(ids))))}

    # ---------- 账号 ----------
    def card(self, p: Person) -> Who:
        return Who(p.id, p.name, p.link, p.way, p.trusted)

    def open_mail(self, p: Person) -> str:
        try:
            return self.vault.open(MAIL, p.mail) if p.mail else ""
        except ValueError:  # 换过钥匙，解不开的当没留
            return ""

    def full(self, p: Person) -> dict:
        return {"id": p.id, "name": p.name, "link": p.link, "way": p.way, "mail": self.open_mail(p), "github": p.github_name,
                "trusted": p.trusted, "blocked": p.blocked, "created": p.created, "seen": p.seen}

    def mine(self, db, p: Person) -> dict:
        """给他自己看的，不说有没有免审。"""
        return {"id": p.id, "name": p.name, "link": p.link, "way": p.way, "mail": self.open_mail(p), "github": p.github_name,
                "notify": p.notify, "blocked": p.blocked, "face": self.faces(db, [p.id]).get(p.id, "")}

    def claim(self, db, name: str, pid: str) -> str:
        """占下一个名字，返回整理过的。用过的名字一直归他，不让给别人。"""
        name = names.clean(name)
        if not name:
            raise Refuse("昵称须为 1 到 24 个字，且不能包含不可见字符", 422)
        if names.reserved(name, f"{self.set('reserved')},已注销"):
            raise Refuse("此昵称不可用，请换一个", 422)
        key = names.key(name)
        taken = db.get(Name, key)
        if taken and taken.person != pid:
            raise Refuse("此昵称已被使用或与已有昵称过于相似，请换一个", 409)
        if not taken:
            if db.scalar(select(func.count()).select_from(Name).where(Name.person == pid)) >= NAMES:
                raise Refuse("更改昵称次数过多，请选择曾用过的昵称", 409)
            db.add(Name(key=key, person=pid))
        return name

    def purge(self, db, p: Person, comments: str) -> None:
        """注销。留言怎么处理由评论插件听着事件做。"""
        if not self.hold(db, p.id):  # 等他正在写的那条先存好，才不会漏下
            raise Refuse("账号已注销", 404)
        db.add(Gone(person=p.id, comments=comments))
        db.flush()
        self.kit.emit("visitor.purged", db, p.id, comments)
        for table, column in ((Session, Session.person), (Face, Face.person), (Name, Name.person), (Try, Try.person)):
            db.execute(delete(table).where(column == p.id))
        db.delete(p)

    # ---------- 登录状态 ----------
    def session(self, db, request) -> Session | None:
        key = request.cookies.get(COOKIE, "") if self.on else ""
        row = db.get(Session, digest(key)) if key else None
        return row if row and row.until > now_ms() else None

    def person(self, db, request) -> Person | None:
        row = self.session(db, request)
        return db.get(Person, row.person) if row else None

    def enter(self, db, p: Person) -> str:
        """开一个登录状态，返回放进 Cookie 的那串。"""
        key = new_key()
        db.add(Session(hash=digest(key), person=p.id, until=now_ms() + self.set("days") * 1440 * MINUTE))
        p.seen = now_ms()
        return key

    # ---------- 登录到一半 ----------
    def halfway(self, db, request, step: str) -> Try | None:
        key = request.cookies.get(HALF, "")
        row = db.get(Try, digest(key)) if key else None
        return row if row and row.step == step and row.until > now_ms() else None

    def drop(self, db, request) -> None:
        """同一个浏览器重新来，上一次的作废。"""
        if key := request.cookies.get(HALF, ""):
            self.forget(db, digest(key))

    def forget(self, db, *hashes: str) -> None:
        if (mail := self.kit.service("mail")):
            for h in hashes:
                mail.cancel(db, self.letter(h))
        db.execute(delete(Try).where(Try.hash.in_(hashes)))

    def letter(self, h: str) -> str:
        return f"visitor {h}"

    def begin(self, db, request, **row) -> str:
        self.drop(db, request)
        key = new_key()
        db.add(Try(hash=digest(key), until=now_ms() + WAIT, **row))
        return key

    def post_code(self, db, request, mail: str, person: str = "") -> tuple[str, str]:
        """排一封验证码。返回（Cookie 里那串，信的名字）。有没有注册过都走这一条路，不查也不说。"""
        code = f"{secrets.randbelow(1_000_000):06d}"
        key = self.begin(db, request, step="code", mail=self.vault.seal(MAIL, mail), left=TRIES, person=person)
        db.flush()
        h, site = digest(key), self.set("site").removeprefix("https://")
        db.execute(update(Try).where(Try.hash == h).values(code=self.vault.tag("visitor.code", f"{h}|{code}")))
        text = f"验证码：{code}\n\n10 分钟内有效，用于登录 {site}。\n\n如非本人操作，请忽略此邮件，不要将验证码告诉他人。"
        self.kit.service("mail").later(db, self.letter(h), mail, f"{site} 的验证码", text)
        return key, self.letter(h)

    def spend(self, db, h: str) -> bool:
        """先扣一次机会再核对，同时来很多个也多试不了。"""
        less = update(Try).where(Try.hash == h, Try.step == "code", Try.left > 0).values(left=Try.left - 1)
        return db.execute(less, execution_options={"synchronize_session": False}).rowcount == 1

    def right(self, row: Try, code: str) -> bool:
        return hmac.compare_digest(row.code.encode(), self.vault.tag("visitor.code", f"{row.hash}|{code}").encode())

    def by_mail(self, db, mail: str) -> Person | None:
        return db.scalar(select(Person).where(Person.mail_tag == self.mail_tag(mail)))

    def mail_tag(self, mail: str) -> str:
        return self.vault.tag(MAIL, mail)

    def to_github(self, db, request, back: str) -> tuple[str, str]:
        """返回（Cookie 里那串，去 GitHub 的地址）。"""
        state, verifier = new_key(), new_key() + new_key()
        key = self.begin(db, request, step="github", state=digest(state), verifier=self.vault.seal("visitor.pkce", verifier), back=back)
        return key, github.door(self.set("github_id"), state, verifier, self.done)

    @property
    def done(self) -> str:
        return f"{self.set('home')}/v1/visitor/github/done"

    # ---------- 站长 ----------
    def listing(self, db, words: str, before: int | None, size: int = 50) -> dict:
        query = select(Person)
        if before:
            query = query.where(Person.created < before)
        if "@" in words:
            query = query.where(Person.mail_tag == self.mail_tag(words.lower()))
        elif words:
            query = query.where(or_(Person.name.icontains(words, autoescape=True), Person.github_name.icontains(words, autoescape=True)))
        rows = db.scalars(query.order_by(Person.created.desc(), Person.id).limit(size + 1)).all()
        total = db.scalar(select(func.count()).select_from(Person))
        return {"items": [self.full(p) for p in rows[:size]], "next": rows[size - 1].created if len(rows) > size else None, "total": total}

    def sweep(self, db) -> None:
        old = list(db.scalars(select(Try.hash).where(Try.until < now_ms()).limit(500)))
        if old:
            self.forget(db, *old)
        db.execute(delete(Session).where(Session.until < now_ms()))
