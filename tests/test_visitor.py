import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest
from conftest import HOME, PG, SITE
from sqlalchemy import create_engine, select, text, update

from eavekit_visitor import github, names
from eavekit_visitor.store import Name, Person, Session, Try, digest, now_ms

V = "/v1/visitor"


def again(kit):
    """限频从头数。"""
    kit.service("visitor").limits.clear()


def dump(site):
    with site.session() as db:
        return str([db.execute(text(f"SELECT * FROM {t}")).all() for t in ("visitor_people", "visitor_sessions", "visitor_tries", "visitor_names")])


# ---------- 邮箱 ----------
def test_mail_from_start_to_end(join, browser, post, kit, site):
    me = join("A@Example.com ", "小乙")
    assert me.me["mail"] == "a@example.com" and me.me["way"] == "mail" and "trusted" not in me.me
    assert me.get(f"{V}/me").json()["me"]["name"] == "小乙"
    again(kit)
    other = browser()  # 换个浏览器再来，不用再起名字
    other.post(f"{V}/mail", json={"mail": "a@example.com"})
    assert other.post(f"{V}/mail/code", json={"code": post.code}).json()["me"]["id"] == me.me["id"]
    assert "a@example.com" not in dump(site) and post.code not in dump(site)


def test_cookies_are_locked_down(browser, post):
    it = browser()
    got = it.post(f"{V}/mail", json={"mail": "a@example.com"}).headers["set-cookie"]
    assert got.startswith("__Host-visitor-try=") and all(x in got for x in ("Secure", "HttpOnly", "SameSite=lax", "Path=/")) and "Domain" not in got
    it.post(f"{V}/mail/code", json={"code": post.code})
    got = next(x for x in it.post(f"{V}/name", json={"name": "小乙"}).headers.get_list("set-cookie") if x.startswith("__Host-visitor="))
    assert all(x in got for x in ("Secure", "HttpOnly", "SameSite=strict", "Path=/", "Max-Age=2592000")) and "Domain" not in got


def test_answer_does_not_tell_who_is_here(join, browser, post, kit):
    join("old@example.com")
    again(kit)
    a, b = browser(), browser()
    old, new = a.post(f"{V}/mail", json={"mail": "old@example.com"}), b.post(f"{V}/mail", json={"mail": "new@example.com"})
    assert (old.status_code, old.json()) == (new.status_code, new.json()) == (200, {"wait": 60})
    assert post.box[-1][1:2] == post.box[-2][1:2] and len(post.box[-1][2]) == len(post.box[-2][2])
    assert a.post(f"{V}/mail/code", json={"code": "0" * 6 if post.code != "0" * 6 else "1" * 6}).json() == {"detail": "验证码错误或已过期"}


def wrong(post):
    return f"{(int(post.code) + 1) % 1_000_000:06d}"


def test_five_guesses_then_the_code_is_dead(browser, post):
    it = browser()
    it.post(f"{V}/mail", json={"mail": "a@example.com"})
    assert {it.post(f"{V}/mail/code", json={"code": wrong(post)}).status_code for _ in range(5)} == {422}
    assert it.post(f"{V}/mail/code", json={"code": post.code}).status_code == 422


def test_guesses_at_the_same_time_do_not_add_up(browser, post, kit, site):
    it = browser()
    it.post(f"{V}/mail", json={"mail": "a@example.com"})
    people, h, won = kit.service("visitor"), digest(it.cookies["__Host-visitor-try"]), []

    def go():
        with site.session() as db:
            won.append(people.spend(db, h))
            db.commit()
    crew = [threading.Thread(target=go) for _ in range(12)]
    [t.start() for t in crew]
    [t.join() for t in crew]
    assert sum(won) == 5


def test_code_only_works_where_it_was_asked(browser, post):
    a, b = browser(), browser("2.2.2.2")
    a.post(f"{V}/mail", json={"mail": "a@example.com"})
    code = post.code
    assert b.post(f"{V}/mail/code", json={"code": code}).status_code == 422
    b.post(f"{V}/mail", json={"mail": "b@example.com"})
    if code != post.code:
        assert b.post(f"{V}/mail/code", json={"code": code}).status_code == 422


def test_code_expires_and_is_used_once(browser, post, site):
    it = browser()
    it.post(f"{V}/mail", json={"mail": "a@example.com"})
    with site.session() as db:
        db.execute(update(Try).values(until=now_ms() - 1))
        db.commit()
    assert it.post(f"{V}/mail/code", json={"code": post.code}).status_code == 422
    it = browser()
    it.post(f"{V}/mail", json={"mail": "b@example.com"})
    assert it.post(f"{V}/mail/code", json={"code": post.code}).status_code == 200
    assert it.post(f"{V}/mail/code", json={"code": post.code}).status_code == 422


def test_name_step_cannot_be_skipped(browser):
    it = browser()
    assert it.post(f"{V}/name", json={"name": "小乙"}).status_code == 401
    it.post(f"{V}/mail", json={"mail": "a@example.com"})  # 码还没交
    assert it.post(f"{V}/name", json={"name": "小乙"}).status_code == 401


def test_nobody_can_be_flooded(browser, post, site, kit):
    ask = lambda mail, ip="1.1.1.1": browser(ip).post(f"{V}/mail", json={"mail": mail}).status_code
    # 按信箱算，换来源、加尾巴、加点都不行
    assert [ask(m, f"{i}.2.2.2") for i, m in enumerate(("ab@gmail.com", "ab@gmail.com", "ab+9@gmail.com", "A.b@googlemail.com"))] == [200, 429, 429, 429]
    again(kit)
    assert [ask(f"n{i}@example.com") for i in range(11)] == [200] * 10 + [429]  # 按来源算
    again(kit)
    site.stored["visitor_mails_a_day"] = 2
    assert [ask(f"m{i}@example.com", f"9.9.9.{i}") for i in range(3)] == [200, 200, 429]  # 全站
    kit.service("safety").bans.append(kit.service("vault").tag("ip", "5.5.5.5"))
    assert ask("z@example.com", "5.5.5.5") == 403


@pytest.mark.parametrize("mail", ["", "a", "a@b", "a@b.com\nBcc: x@y.com", "a b@c.com", "<a@b.com>", "a@b.com,c@d.com", "a" * 200 + "@b.com"])
def test_bad_addresses(browser, mail, post):
    assert browser().post(f"{V}/mail", json={"mail": mail}).status_code == 422 and not post.waiting


# ---------- 别的网站 ----------
def test_only_from_the_site(join, app, kit):
    me = join()
    writes = [r.path for r in app.routes if getattr(r, "methods", None) == {"POST"} and r.path.startswith(V)]
    if not writes:  # 新版 FastAPI 把接口包了一层
        writes = [f"{V}{x}" for x in ("/mail", "/mail/code", "/name", "/me", "/me/mail", "/me/mail/code", "/out", "/gone")]
    assert len(writes) == 8
    for origin in ("https://evil.example.net", "null", f"{SITE}.evil.net", HOME, SITE.replace("https", "http")):
        assert {me.post(p, json={}, headers={"origin": origin}).status_code for p in writes} == {403}
    del me.headers["origin"]
    assert me.post(f"{V}/gone", json={"comments": "delete"}).status_code == 403
    assert me.get(f"{V}/me").json()["me"]


@pytest.mark.parametrize("path,safe", [
    ("/posts/a/", "/posts/a/"), ("/posts/甲/", "/posts/%E7%94%B2/"), ("/", "/"), ("//evil.com", "/"), ("/\\evil.com", "/"), ("https://evil.com", "/"),
    ("/a//evil.com", "/"), ("evil.com", "/"), ("", "/"), ("/a?x=1", "/"), ("/a#b", "/"), ("/../x", "/"), ("/a/./b", "/"),
    ("/a\r\nSet-Cookie: x=1", "/"), ("/@evil.com", "/"), ("/" + "a" * 400, "/"),
])
def test_only_back_to_our_own_pages(path, safe):
    assert names.back(path) == safe


# ---------- GitHub ----------
class FakeGitHub(BaseHTTPRequestHandler):
    def do_POST(self):
        form = parse_qs(self.rfile.read(int(self.headers["content-length"])).decode())
        self.server.asked.append({k: v[0] for k, v in form.items()})
        self.say({"access_token": "token-x"} if form["code"] == ["good"] else {"error": "bad_verification_code"})

    def do_GET(self):
        self.say(self.server.user if self.headers["authorization"] == "Bearer token-x" else {})

    def say(self, data):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def log_message(self, *_):
        pass


@pytest.fixture
def hub(monkeypatch):
    with ThreadingHTTPServer(("127.0.0.1", 0), FakeGitHub) as server:
        server.asked, server.user = [], {"id": 7, "login": "octo", "avatar_url": "https://avatars.githubusercontent.com/u/7?v=4", "email": "secret@example.com"}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        monkeypatch.setattr(github, "API", base)
        real = github._get
        monkeypatch.setattr(github, "_get", lambda url, *a, **k: b"\x89PNG face" if "avatars" in url else real(url.replace(github.WEB, base), *a, **k))
        yield server
        server.shutdown()


def go(it, back="/posts/a/", code="good", state=None):
    to = it.get(f"{V}/github", params={"back": back})
    ask = {k: v[0] for k, v in parse_qs(urlsplit(to.headers["location"]).query).items()}
    return ask, it.get(f"{V}/github/done", params={"code": code, "state": state or ask["state"]})


def test_github_from_start_to_end(browser, hub, site):
    it = browser()
    ask, got = go(it)
    assert "scope" not in ask and ask["redirect_uri"] == f"{HOME}{V}/github/done" and ask["code_challenge_method"] == "S256"
    assert github.challenge(hub.asked[0]["code_verifier"]) == ask["code_challenge"] and hub.asked[0]["client_secret"] == "hush"
    assert got.status_code == 303 and got.headers["location"] == f"{SITE}/posts/a/#comments"
    now = it.get(f"{V}/me").json()
    assert now["me"] is None and now["step"] == "name" and now["hint"] == "octo"
    me = it.post(f"{V}/name", json={"name": "章鱼"}).json()["me"]
    assert me["way"] == "github" and me["mail"] == "" and me["github"] == "octo"
    face = it.get(me["face"])
    assert face.content == b"\x89PNG face" and face.headers["content-type"] == "image/png" and face.headers["x-content-type-options"] == "nosniff"
    hub.user |= {"login": "renamed"}  # 改了用户名还是同一个人
    other = browser()
    go(other)
    assert other.get(f"{V}/me").json()["me"]["id"] == me["id"]
    hub.user |= {"id": 8, "login": "octo"}  # 别人捡了旧用户名，不是同一个人
    third = browser()
    go(third)
    assert third.get(f"{V}/me").json()["me"] is None
    assert not any(x in dump(site) for x in ("token-x", "secret@example.com", ask["state"]))


def test_github_only_for_the_browser_that_asked(browser, hub):
    a, b = browser(), browser()
    ask, _ = go(a, code="")
    failed = f"{SITE}/?login=failed#comments"
    assert b.get(f"{V}/github/done", params={"code": "good", "state": ask["state"]}).headers["location"] == failed  # 骗别人点自己的链接
    assert go(a, state="x")[1].headers["location"] == failed
    ask, got = go(a)
    assert got.headers["location"].endswith("/posts/a/#comments")
    assert a.get(f"{V}/github/done", params={"code": "good", "state": ask["state"]}).headers["location"] == failed  # 只能用一次
    assert len(hub.asked) == 1


def test_github_says_no(browser, hub):
    it = browser()
    for code in ("", "bad"):  # 点了取消，或者码不对
        assert go(it, code=code)[1].headers["location"] == f"{SITE}/posts/a/?login=failed#comments"
    hub.user = {"login": "no id"}
    assert go(it)[1].headers["location"].endswith("?login=failed#comments") and it.get(f"{V}/me").json()["me"] is None
    assert it.get(f"{V}/github", headers={"sec-fetch-site": "cross-site"}).headers["location"].startswith(SITE)


def test_same_mail_is_not_joined(join, browser, hub, kit):
    """GitHub 资料里写着别人的邮箱，也进不了那个人的账号。"""
    join("secret@example.com", "小乙")
    it = browser()
    go(it)
    me = it.post(f"{V}/name", json={"name": "章鱼"}).json()["me"]
    assert me["mail"] == ""


def test_face_only_from_github(monkeypatch):
    seen = []
    monkeypatch.setattr(github, "_get", lambda url, **_: seen.append(url) or b"<svg onload=x>")
    assert github.face("https://avatars.githubusercontent.com/u/1?v=4") is None  # 不是图片
    host = "avatars.githubusercontent.com"
    for url in (f"http://{host}/u/1", "https://evil.com/a", f"https://{host}@evil.com/", f"https://{host}:22/", "file:///etc/passwd", ""):
        assert github.face(url) is None
    assert len(seen) == 1


# ---------- 名字 ----------
@pytest.mark.parametrize("other", ["小 乙", "小乙!", "小．乙", "小乙 "])
def test_same_looking_names(join, browser, post, other, kit):
    join("a@example.com", "小乙")
    it = browser()
    it.post(f"{V}/mail", json={"mail": "b@example.com"})
    it.post(f"{V}/mail/code", json={"code": post.code})
    assert it.post(f"{V}/name", json={"name": other}).status_code == 409
    assert it.post(f"{V}/name", json={"name": "小丙"}).status_code == 200  # 换一个接着来，不用重新登录


def test_what_looks_the_same():
    same = lambda *xs: len({names.key(x) for x in xs}) == 1
    assert same("Alice", "ALICE", "Ａｌｉｃｅ", "Аliсе", "AIice", "a l i c e", "Al1ce", "Àlice")
    assert same("沐阳", "沭阳", "沐陽", "沐·阳") and same("0ok", "Ook") and not same("小乙", "小丙")


@pytest.mark.parametrize("name", ["", "   ", "!!!", "站长", "老站 长", "沭阳先生", "沐陽", "站⻓", "站⾧", "站镸", "站丨长", "㇐乙",
                                  "a" * 25, "小\u200b乙", "小\u202e乙", "ㅤ", "\ufdfa" * 20])
def test_names_nobody_gets(browser, post, name):
    it = browser()
    it.post(f"{V}/mail", json={"mail": "b@example.com"})
    it.post(f"{V}/mail/code", json={"code": post.code})
    assert it.post(f"{V}/name", json={"name": name}).status_code == 422


def test_old_name_stays_mine(join, kit):
    """改名以后，别人不能捡旧名字，顶着旧留言冒用。"""
    a, b = join("a@example.com", "小乙"), join("b@example.com", "小丙")
    assert a.post(f"{V}/me", json={"name": "大乙", "link": "https://example.com/a", "notify": False}).json()["me"]["name"] == "大乙"
    assert b.post(f"{V}/me", json={"name": "小乙"}).status_code == 409
    assert a.post(f"{V}/me", json={"name": "小乙"}).status_code == 200
    assert a.post(f"{V}/me", json={"link": "javascript:alert(1)"}).status_code == 422
    a.post(f"{V}/me", json={"name": "三乙"})
    assert a.post(f"{V}/me", json={"name": "四乙"}).status_code == 429


# ---------- 登录状态 ----------
def test_thirty_days_and_no_more(join, site, kit):
    me = join()
    with site.session() as db:
        row = db.scalars(select(Session)).one()
        assert abs(row.until - now_ms() - 30 * 86_400_000) < 60_000
        row.until = now_ms() - 1
        db.commit()
    assert me.get(f"{V}/me").json()["me"] is None and me.post(f"{V}/me", json={}).status_code == 401
    with site.session() as db:
        kit.plugins[-1].sweep(db)
        assert not db.scalars(select(Session)).all()


def test_leave_here_or_everywhere(join, browser, post, kit):
    a = join()
    again(kit)
    b = browser()
    b.post(f"{V}/mail", json={"mail": "a@example.com"})
    b.post(f"{V}/mail/code", json={"code": post.code})
    old = dict(a.cookies)
    a.post(f"{V}/out", json={})
    assert a.get(f"{V}/me", cookies=old).json()["me"] is None and b.get(f"{V}/me").json()["me"]
    b.post(f"{V}/out", json={"all": True})
    assert b.get(f"{V}/me").json()["me"] is None and a.post(f"{V}/out", json={}).json() == {"ok": True}


def test_expired_code_is_not_sent_late(browser, post, kit, site, monkeypatch):
    monkeypatch.setattr(post, "now", lambda key: None)  # 邮箱一直连不上
    browser().post(f"{V}/mail", json={"mail": "a@example.com"})
    assert post.waiting
    with site.session() as db:
        db.execute(update(Try).values(until=now_ms() - 1))
        db.commit()
        kit.plugins[-1].sweep(db)
    assert not post.waiting


# ---------- 邮箱换和补 ----------
def test_github_person_adds_a_mail(join, browser, hub, post, kit, site):
    join("taken@example.com", "小乙")
    it = browser()
    go(it)
    me = it.post(f"{V}/name", json={"name": "章鱼"}).json()["me"]
    people = kit.service("visitor")
    with site.session() as db:
        assert people.mail_of(db, me["id"]) == ""
    again(kit)
    it.post(f"{V}/me/mail", json={"mail": "taken@example.com"})
    assert it.post(f"{V}/me/mail/code", json={"code": post.code}).status_code == 409
    it.post(f"{V}/me/mail", json={"mail": "octo@example.com"})
    assert it.post(f"{V}/mail/code", json={"code": post.code}).status_code == 422  # 补邮箱的码不能拿去登录
    assert it.post(f"{V}/me/mail/code", json={"code": post.code}).json()["me"]["mail"] == "octo@example.com"
    with site.session() as db:
        assert people.mail_of(db, me["id"]) == "octo@example.com"
        people.mute(db, me["id"])
        db.commit()
        assert people.mail_of(db, me["id"]) == ""


def test_big_changes_need_a_fresh_login(join, site, post):
    me = join()
    with site.session() as db:
        db.execute(update(Session).values(created=now_ms() - 11 * 60_000))
        db.commit()
    big = ("/gone", {"comments": "keep"}), ("/me/mail", {"mail": "c@example.com"}), ("/me/mail/code", {"code": "123456"})
    assert {me.post(f"{V}{p}", json=b).status_code for p, b in big} == {403}
    assert me.post(f"{V}/me", json={"notify": False}).status_code == 200


def test_old_mail_is_told(join, browser, post, kit):
    me = join()
    again(kit)
    other = browser("2.2.2.2")  # 同一个人的另一台设备
    other.post(f"{V}/mail", json={"mail": "a@example.com"})
    assert other.post(f"{V}/mail/code", json={"code": post.code}).json()["me"]
    again(kit)
    me.post(f"{V}/me/mail", json={"mail": "new@example.com"})
    assert me.post(f"{V}/me/mail/code", json={"code": post.code}).status_code == 200
    assert me.get(f"{V}/me").json()["me"] and other.get(f"{V}/me").json()["me"] is None
    assert [x[0] for x in post.waiting.values()] == ["a@example.com"]


# ---------- 注销和站长 ----------
@pytest.mark.parametrize("how", ["keep", "delete"])
def test_gone_means_gone(join, kit, site, how):
    me = join()
    assert me.post(f"{V}/gone", json={"comments": how}).json() == {"ok": True}
    assert kit.plugins[2].heard == [(me.me["id"], how)] and dump(site) == "[[], [], [], []]"
    with site.session() as db:
        assert kit.service("visitor").gone(db, [me.me["id"], "x"]) == {me.me["id"]: how}
        assert not kit.service("visitor").hold(db, me.me["id"])
    assert me.get(f"{V}/me").json()["me"] is None
    join("z@example.com", "小乙")  # 名字放出来了


def test_leaving_waits_for_the_words(join, kit, site):
    """正在写的先存好，再注销；占不住的就是已经注销了。"""
    if not PG:
        pytest.skip("SQLite 一次只有一个在写，用 PostgreSQL 看先后")
    me, people, done = join(), kit.service("visitor"), []
    site.eng = create_engine(PG)
    with site.session() as db:
        assert people.hold(db, me.me["id"])
        leaving = threading.Thread(target=lambda: done.append(me.post(f"{V}/gone", json={"comments": "keep"}).status_code))
        leaving.start()
        time.sleep(.5)
        assert not done
        db.commit()
    leaving.join(10)
    assert done == [200]
    with site.session() as db:
        assert not people.hold(db, me.me["id"])


def test_owner_can_stop_someone(join, owner, kit, site):
    me = join()
    pid = me.me["id"]
    (row,) = owner.get("/admin/visitors", params={"q": "A@example.com"}).json()["items"]
    assert row["id"] == pid and row["mail"] == "a@example.com" and owner.get("/admin/visitors", params={"q": "没有"}).json()["items"] == []
    assert owner.post(f"/admin/visitors/{pid}/state", json={"trusted": True}).json()["trusted"]
    owner.post(f"/admin/visitors/{pid}/state", json={"blocked": True})
    assert me.get(f"{V}/me").json()["me"]["blocked"]
    assert {me.post(f"{V}{p}", json=b).status_code for p, b in (("/me", {"name": "x"}), ("/gone", {"comments": "keep"}), ("/me/mail", {"mail": "c@example.com"}))} == {403}
    assert owner.post(f"/admin/visitors/{pid}/delete", json={"comments": "delete"}).json() == {"ok": True}
    assert owner.post(f"/admin/visitors/{pid}/delete", json={"comments": "delete"}).status_code == 404
    assert (1, "visitor.state", "blocked on") in site.log and "a@example.com" not in str(site.log)


@pytest.mark.parametrize("can,status", [(None, 401), ("", 403), ("comments:manage", 403)])
def test_visitors_are_never_admins(join, can, status):
    me = join()  # 登录着的访客也一样
    head = {} if can is None else {"x-can": can}
    assert me.get("/admin/visitors", headers=head).status_code == status
    assert {me.post(f"/admin/visitors/a/{x}", json={}, headers=head).status_code for x in ("state", "delete")} == {status}


# ---------- 开关 ----------
def test_off_means_nothing_there(join, site, browser, kit):
    me = join()
    site.stored["visitor_on"] = False
    assert me.get(f"{V}/me").json() == {"on": False, "ways": [], "me": None, "step": ""}
    assert browser().post(f"{V}/mail", json={"mail": "a@example.com"}).status_code == 404 and not kit.service("visitor").on


def test_half_set_up_stays_shut(site, browser, kit, post):
    """开着但均未配置，能力仍说开着，留言的一方会要求登录，不会退回成谁都能写。"""
    people = kit.service("visitor")
    post.on = False
    site.stored |= {"visitor_github_id": ""}
    assert people.on and people.ways == [] and "均未配置" in kit.plugins[-1].troubles(None)["visitor setup"]
    assert browser().post(f"{V}/mail", json={"mail": "a@example.com"}).status_code == 404
    post.on = True
    assert people.ways == ["mail"] and not kit.plugins[-1].troubles(None)
    for bad in ({"visitor_home": "https://talk.other.net"}, {"visitor_home": "http://talk.example.com"}, {"visitor_site": "https://www.example.com/"}):
        old = dict(site.stored)
        site.stored |= bad
        assert people.on and people.ways == [] and kit.plugins[-1].troubles(None)
        site.stored = old


def test_for_other_plugins(join, app, kit, site, owner):
    me, people = join(), kit.service("visitor")

    class Ask:
        cookies = dict(me.cookies)
    with site.session() as db:
        who = people.must(db, Ask)
        assert (who.name, who.way, who.trusted) == ("小乙", "mail", False) and people.cards(db, [who.id])[who.id]["mail"] == "a@example.com"
        Ask.cookies = {}
        assert people.who(db, Ask) is None
        with pytest.raises(Exception, match="请先登录"):
            people.must(db, Ask)
        Ask.cookies = dict(me.cookies)
        db.execute(update(Person).values(blocked=True))
        with pytest.raises(Exception, match="停用"):
            people.who(db, Ask)
        assert people.mail_of(db, who.id) == "" and db.scalars(select(Name)).one().person == who.id


def test_in_english(browser, post, site):
    """验证码邮件和报错都用访客当时的语言。"""
    site.languages = ("zh-CN", "en")
    it, en = browser(), {"accept-language": "en"}
    it.post(f"{V}/mail", json={"mail": "a@example.com"}, headers=en)
    _, subject, body = post.box[-1]
    assert subject == "Your code for www.example.com" and body.startswith(f"Your code: {post.code}\n\nUse it to sign in to www.example.com within 10 minutes.")
    assert it.post(f"{V}/mail/code", json={"code": wrong(post)}, headers=en).json() == {"detail": "The code is wrong or has expired"}
    it.post(f"{V}/mail/code", json={"code": post.code}, headers=en)
    assert it.post(f"{V}/name", json={"name": "deleted USER"}, headers=en).json() == {"detail": "This name isn't available. Choose another"}
    assert it.post(f"{V}/name", json={"name": "站长"}).json() == {"detail": "此昵称不可用，请换一个"}
