"""名字和地址的规矩：看起来一样的算同一个名字，跳转只去站内的页面。"""

import re
import unicodedata
from urllib.parse import quote, urlsplit

# 看起来一样的字换成同一个。先统一成小写再换
_LIKE = str.maketrans({
    **dict.fromkeys("1iıі|ιӏ", "l"), **dict.fromkeys("оοσ0ö○〇", "o"), **dict.fromkeys("аαɑ", "a"), **dict.fromkeys("еεё", "e"), **dict.fromkeys("рρ", "p"),
    **dict.fromkeys("сϲ", "c"), **dict.fromkeys("уγ", "y"), **dict.fromkeys("хχ", "x"), **dict.fromkeys("κк", "k"), **dict.fromkeys("νѵ", "v"), **dict.fromkeys("τт", "t"),
    **dict.fromkeys("ոηп", "n"), "ѕ": "s", "ј": "j", "ԁ": "d", "һ": "h", "м": "m", "в": "b", "β": "b", "ω": "w", "ԝ": "w", "ɡ": "g", "υ": "u", "5": "s",
    "已": "己", "巳": "己", "末": "未", "曰": "日", "士": "土", "人": "入", "干": "千", "沭": "沐", "陽": "阳", "長": "长", "員": "员",  # i18n: 认字形
    "贝": "见", "貝": "见", "見": "见",  # i18n: 认字形
    "ロ": "囗", "エ": "工", "カ": "力", "ニ": "二", "タ": "夕", "ハ": "八", "ト": "卜", "镸": "长", "兏": "长", "仧": "长",  # i18n: 认字形
    "口": "囗", "治": "冶", "汩": "汨", "戌": "戍", "天": "夭", "申": "由", "甲": "由", "ー": "一", "―": "一", "—": "一",  # i18n: 认字形
})
# 偏旁、笔画和拼字的符号，长得和字一样；还有一竖的“丨”，常拿来当分隔
_PARTS = re.compile("[\u2e80-\u2fff\u31c0-\u31ef\u4e28]")  # i18n: 认字形
_PATH = re.compile(r"/(?:[\w\-.%~]+/)*(?:[\w\-.%~]+)?")


def key(name: str) -> str:
    """判断重名用：全角变半角、不分大小写，去掉空格、标点、看不见的字和加在字上的符号，再换掉相似的字。"""
    flat = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", name).casefold())
    return "".join(c for c in flat.translate(_LIKE) if unicodedata.category(c)[0] in "LN" and c not in "ㅤﾠᅟᅠ")


def clean(name: str) -> str:
    """名字里连着的空格收成一个。有看不见的字、控制字符、偏旁和笔画符号就不收，返回空。"""
    if _PARTS.search(name):  # 要在统一写法之前查，有的一统一就变成了字
        return ""
    name = " ".join(unicodedata.normalize("NFC", name).split())
    fine = 1 <= len(name) <= 24 and 1 <= len(key(name)) <= 60 and not any(unicodedata.category(c)[0] == "C" or c in "ㅤﾠᅟᅠ" for c in name)
    return name if fine and sum(unicodedata.category(c)[0] == "M" for c in name) <= 4 else ""


def box(mail: str) -> str:
    """限频时用：多半是同一个信箱的，算成同一个。去掉加号后面的和点，两个 Gmail 域名也算一个。"""
    name, _, domain = mail.partition("@")
    return f"{name.split('+')[0].replace('.', '')}@{'gmail.com' if domain == 'googlemail.com' else domain}"


def reserved(name: str, words: str) -> bool:
    mine = key(name)
    return any(word and word in mine for word in map(key, re.split("[,，]", words)))


def back(path: str) -> str:
    """登录完回哪一页，只收站内的地址。不对就回首页。"""
    fine = len(path) <= 300 and _PATH.fullmatch(path) and not any(part in (".", "..") for part in path.split("/"))
    return quote(path, safe="/%-._~") if fine else "/"


def web(link: str) -> str:
    link = link.strip()
    try:
        parts = urlsplit(link)
        fine = parts.scheme in ("http", "https") and parts.hostname and "@" not in parts.netloc
    except ValueError:
        return ""
    return link if fine and len(link) <= 300 and not re.search(r"[\s\x00-\x1f\\\"<>]", link) else ""


def origin(address: str) -> bool:
    """完整的 https 来源，后面什么都不带。"""
    return bool(re.fullmatch(r"https://[a-z0-9.\-]+\.[a-z0-9\-]+(:\d+)?", address))


def same_family(a: str, b: str) -> bool:
    """两个地址最后至少两段一样。只用来提醒，浏览器自己会按公共后缀再判断。"""
    ends = [(urlsplit(x).hostname or "").split(".")[-2:] for x in (a, b)]
    return ends[0] == ends[1] and len(ends[0]) == 2
