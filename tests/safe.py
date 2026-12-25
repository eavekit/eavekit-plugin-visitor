"""站点给的两样能力，都是假的：vault 加密，safety 限频和封禁。单独放一个文件，检查规矩时才不会和登录混在一起。"""
import hashlib
from collections import Counter

from eavekit import Plugin


class Limiter:
    def __init__(self, most, seconds):
        self.most, self.seen = most, Counter()

    def hit(self, who):
        self.seen[who] += 1
        return self.seen[who] <= self.most


class Safe(Plugin):
    name, protocol, provides = "safe", "0.1", ("vault", "safety")

    def setup(self, kit):
        self.strikes, self.bans = Counter(), []
        kit.provide("vault", self)
        kit.provide("safety", self)

    def tag(self, use, value):
        return hashlib.sha256(f"{use}|{value}".encode()).hexdigest()[:32]

    def seal(self, use, text):
        return text and f"{use}|{text[::-1]}"

    def open(self, use, sealed):
        if sealed and not sealed.startswith(f"{use}|"):
            raise ValueError(use)
        return sealed.removeprefix(f"{use}|")[::-1]

    def limiter(self, most, seconds):
        return Limiter(most, seconds)

    def banned(self, db, who):
        return who in self.bans

    def strike(self, db, who, kind, limit=3):
        self.strikes[who] += 1
        if self.strikes[who] == limit:
            self.ban(db, who, kind)

    def ban(self, db, who, reason, user=None):
        self.bans.append(who)
        return {"id": "b1"}
