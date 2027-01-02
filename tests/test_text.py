"""设置选项的名称。"""
import json
import re

from eavekit import i18n

from eavekit_visitor import Visitor


def test_choices_have_names():
    """每个选项都有两种语言的名称，中英文不混在一起。"""
    some = [s for s in Visitor.settings if s.choices]
    assert some
    for s in some:
        assert list(s.labels) == list(s.choices)
        for said in map(i18n.told, s.labels.values()):
            assert said is None or not re.search("[一-鿿]", json.loads(said)["en"])
