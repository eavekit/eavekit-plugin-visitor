"""访客登录：留言前用邮箱验证码或 GitHub 登录。给别的插件提供能力 visitor。和后台登录没有共用的表、Cookie 和代码。声明和接线放这里。"""

from eavekit import Permission, Plugin, Setting, Task

from .api import build
from .service import People
from .store import Base


class Visitor(Plugin):
    name = "visitor"
    title = "访客登录"
    protocol = "0.1"
    version = "0.1.3"
    project = "eavekit/eavekit-plugin-visitor"
    tags = ("访客", "登录")
    depends = ("eavekit/eavekit-plugin-safety >=0.1,<0.2",)
    suggests = ("eavekit/eavekit-plugin-mail >=0.2.3,<0.3",)
    needs = ("vault", "safety")
    uses = ("mail",)
    provides = ("visitor",)
    metadata = Base.metadata
    sealed = (("visitor_people", "mail", "visitor.mail"), ("visitor_tries", "mail", "visitor.mail"), ("visitor_tries", "verifier", "visitor.pkce"))
    permissions = (Permission("visitor:manage", "看和管理访客的账号", "评论"),)
    settings = (
        Setting("visitor_on", "访客登录", False, "开了以后，要登录才能留言", careful=True),
        Setting("visitor_site", "网站的地址", "", "比如 https://www.example.com，后面不带斜杠。只收从这里来的请求，登录完也只回这里", careful=True),
        Setting("visitor_home", "访客接口的地址", "", "比如 https://talk.example.com，后面不带斜杠。要和网站在同一个主域名下", careful=True),
        Setting("visitor_days", "登录一次管几天", 30, "1 到 90", least=1, most=90, careful=True),
        Setting("visitor_ways", "开哪几种登录方式", "mail, github", "mail 是邮箱验证码，github 是 GitHub", choices=("mail", "github"), many=True, careful=True),
        Setting("visitor_github_id", "GitHub 应用的 Client ID", "", careful=True),
        Setting("visitor_github_secret", "GitHub 应用的密钥", "", "只留在服务器上", secret=True, careful=True),
        Setting("visitor_reserved", "访客不能用的名字", "站长, 管理员", "逗号隔开。把站长的名字、常用的网名和看着相近的字都写上，默认没有。名字里带着这些字的也不行"),
        Setting("visitor_mails_a_day", "全站一天最多发几封验证码", 200, "0 到 10000。邮箱有发信上限，给别的通知留一点", least=0, most=10_000),
    )
    tasks = (Task("清理访客登录", "sweep", 10),)
    slots = {"monitor.checks": "troubles"}
    emits = ("visitor.purged",)

    def setup(self, kit):
        self.kit, self.people = kit, People(kit)
        kit.provide("visitor", self.people)

    def routers(self):
        return [build(self.kit, self.people)]

    def troubles(self, db):
        return {"visitor setup": why} if (why := self.people.wrong()) else {}

    def sweep(self, db):
        self.people.sweep(db)
        db.commit()
