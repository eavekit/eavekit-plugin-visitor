"""访客登录：留言前用邮箱验证码或 GitHub 登录。给别的插件提供能力 visitor。和后台登录没有共用的表、Cookie 和代码。声明和接线放这里。"""

from eavekit import Permission, Plugin, Setting, Task

from .api import build
from .service import People
from .store import Base
from .text import T


class Visitor(Plugin):
    name = "visitor"
    title = "访客登录"
    protocol = "0.1"
    version = "0.1.7"
    project = "eavekit/eavekit-plugin-visitor"
    tags = ("访客", "登录")
    depends = ("eavekit/eavekit-plugin-safety >=0.1,<0.2",)
    suggests = ("eavekit/eavekit-plugin-mail >=0.2.3,<0.3",)
    needs = ("vault", "safety")
    uses = ("mail",)
    provides = ("visitor",)
    metadata = Base.metadata
    sealed = (("visitor_people", "mail", "visitor.mail"), ("visitor_tries", "mail", "visitor.mail"), ("visitor_tries", "verifier", "visitor.pkce"))
    permissions = (Permission("visitor:manage", T("perm.manage"), T("perm.group")),)
    settings = (
        Setting("visitor_on", T("set.on"), False, T("set.on.help"), careful=True),
        Setting("visitor_site", T("set.site"), "", T("set.site.help"), careful=True),
        Setting("visitor_home", T("set.home"), "", T("set.home.help"), careful=True),
        Setting("visitor_days", T("set.days"), 30, T("set.days.help"), unit=T("unit.days"), least=1, most=90, careful=True),
        Setting("visitor_ways", T("set.ways"), "mail, github", T("set.ways.help"), choices=("mail", "github"), many=True, careful=True,
                labels={"mail": T("way.mail"), "github": "GitHub"}),
        Setting("visitor_github_id", T("set.id"), "", careful=True),
        Setting("visitor_github_secret", T("set.secret"), "", T("set.secret.help"), secret=True, careful=True),
        Setting("visitor_reserved", T("set.reserved"), "站长, 管理员", T("set.reserved.help")),  # i18n: 存下来的值
        Setting("visitor_mails_a_day", T("set.mails"), 200, T("set.mails.help"), least=0, most=10_000),
    )
    tasks = (Task("清理访客登录", "sweep", 10, title=T("task.sweep")),)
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
