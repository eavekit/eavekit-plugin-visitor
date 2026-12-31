"""访客登录：留言前用邮箱验证码或 GitHub 登录。给别的插件提供能力 visitor。和后台登录没有共用的表、Cookie 和代码。声明和接线放这里。"""

from eavekit import Permission, Plugin, Setting, Task

from .api import build
from .service import People
from .store import Base


class Visitor(Plugin):
    name = "visitor"
    title = "访客登录"
    protocol = "0.1"
    version = "0.1.5"
    project = "eavekit/eavekit-plugin-visitor"
    tags = ("访客", "登录")
    depends = ("eavekit/eavekit-plugin-safety >=0.1,<0.2",)
    suggests = ("eavekit/eavekit-plugin-mail >=0.2.3,<0.3",)
    needs = ("vault", "safety")
    uses = ("mail",)
    provides = ("visitor",)
    metadata = Base.metadata
    sealed = (("visitor_people", "mail", "visitor.mail"), ("visitor_tries", "mail", "visitor.mail"), ("visitor_tries", "verifier", "visitor.pkce"))
    permissions = (Permission("visitor:manage", "管理访客账号", "评论"),)
    settings = (
        Setting("visitor_on", "访客登录", False, "启用后，登录才能评论", careful=True),
        Setting("visitor_site", "网站地址", "", "例如 https://www.example.com，末尾不带斜杠。只接受来自此网站的请求，登录后也只返回此网站", careful=True),
        Setting("visitor_home", "访客接口地址", "", "例如 https://talk.example.com，末尾不带斜杠。须与网站在同一主域名下", careful=True),
        Setting("visitor_days", "登录有效期", 30, "1 到 90", unit="天", least=1, most=90, careful=True),
        Setting("visitor_ways", "启用的登录方式", "mail, github", "mail 是邮箱验证码，github 是 GitHub", choices=("mail", "github"), many=True, careful=True),
        Setting("visitor_github_id", "GitHub 应用 Client ID", "", careful=True),
        Setting("visitor_github_secret", "GitHub 应用密钥", "", "加密保存", secret=True, careful=True),
        Setting("visitor_reserved", "保留昵称", "站长, 管理员", "多个用逗号分隔。建议填写站长的名字、常用网名和字形相近的写法，默认不含。包含这些文字的昵称也不能使用"),
        Setting("visitor_mails_a_day", "每日验证码邮件上限", 200, "0 到 10000。邮箱服务商有发信上限，请为其他通知预留额度", least=0, most=10_000),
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
