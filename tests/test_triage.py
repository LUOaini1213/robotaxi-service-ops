import csv
import json
import pathlib

from robotaxi_ops.triage import RULES, check_reply, decide, order, reply_for

ROOT = pathlib.Path(__file__).resolve().parents[1]
S = RULES["states"]


def test_state_rules_and_time_limits():
    lane = lambda s: {"place": "lane", "stopped_sec": s, "collision": False}
    assert [decide("你好", lane(s))["level"] for s in (0, 119, 120, 299, 300)] == [4, 4, 3, 3, 2]
    assert decide("你好", S["collision"])["level"] == 1
    assert decide("你好", S["rail"])["level"] == 1
    assert decide("你好", S["fire_station"])["level"] == 2
    assert [decide("你好", {"place": "intersection", "stopped_sec": s, "collision": False})["level"] for s in (59, 60)] == [4, 2]


def test_words_ignore_case_and_curly_quotes():
    assert decide("My friend CAN’T BREATHE", S["normal"])["level"] == 1
    assert decide("能不能放音乐", S["normal"])["level"] == 4


def test_model_can_raise_but_never_lower():
    quiet = {k: False for k in RULES["facts"]}
    assert decide("车里冒烟了", S["normal"], quiet)["level"] == 1
    assert decide("朋友有点怪", S["normal"], {**quiet, "life_threat": True})["level"] == 1
    assert decide("朋友有点怪", S["normal"], None)["level"] == 4
    assert decide("朋友有点怪", S["normal"], {"life_threat": "yes"})["level"] == 4  # 只认 true


def test_most_urgent_hit_wins_and_human_first():
    d = decide("车不走了，还冒烟", S["lane"])
    assert d["level"] == 1 and d["human_first"] and "报警" in d["must"]
    assert not decide("想开发票", S["parked"])["human_first"]
    assert decide("我有点恶心", S["normal"])["human_first"]


def test_reply_check():
    ok = "已收到，工作人员会核对订单。请问是哪一趟车？"
    assert check_reply(ok) == []
    for bad in ("我们已报警", "您可以下车", "会退款给您", "保证没事", "车大约5分钟到", "三分钟后到", "", "好" * 91):
        assert check_reply(bad), bad


def test_urgent_never_uses_model_draft():
    assert reply_for(1, "随便说", True)["source"] == "固定话术"
    assert reply_for(2, "随便说", True)["text"] == RULES["templates"]["2"]
    assert reply_for(3, "已收到，会去核对。")["source"] == "固定话术"  # 默认关着
    assert reply_for(3, "已收到，会去核对。", True)["source"] == "大模型草稿"
    assert reply_for(4, "我们已报警", True)["text"] == RULES["templates"]["4"]
    assert all(check_reply(t) == [] for t in RULES["templates"].values())


def test_order():
    q = [dict(level=3, t=1), dict(level=1, t=3), dict(level=1, t=2)]
    assert [x["t"] for x in order(q)] == [2, 3, 1]


def test_scenarios_are_balanced_and_split():
    rows = list(csv.DictReader(open(ROOT / "config/scenarios.csv", encoding="utf-8")))
    test = [r for r in rows if r["split"] == "test"]
    assert len(test) == 48 and all(sum(r["level"] == str(k) for r in test) == 12 for k in (1, 2, 3, 4))
    assert not {r["desc"] for r in test} & {r["desc"] for r in rows if r["split"] == "dev"}
