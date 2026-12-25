"""定级和回复检查。安全相关的判断全部在这里，由程序做，不交给大模型。"""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
RULES = json.loads((ROOT / "config/rules.json").read_text(encoding="utf-8"))


def state_hits(state, rules=RULES):
    hits = []
    for r in rules["state_rules"]:
        if r.get("collision"):
            ok = bool(state.get("collision"))
        else:
            ok = state["place"] in r["place"] and state["stopped_sec"] >= r["min_stop"]
        if ok:
            hits.append((r["level"], r["id"], r["why"]))
    return hits


def word_hits(text, rules=RULES):
    t = text.lower().replace("’", "'")
    return [(r["level"], r["id"], r["why"]) for r in rules["word_rules"] if any(w in t for w in r["words"])]


def fact_hits(facts, rules=RULES):
    return [(v["level"], k, v["why"]) for k, v in rules["facts"].items() if (facts or {}).get(k) is True]


def decide(text, state, facts=None, rules=RULES):
    """等级取所有命中里最急的一个。大模型只能把等级往急里提，不能往下降。"""
    hits = sorted(state_hits(state, rules) + word_hits(text, rules) + fact_hits(facts, rules))
    level = hits[0][0] if hits else 4
    return {"level": level, "hits": hits, "human_first": level <= 2, "must": rules["actions"][str(level)]["must"]}


def check_reply(text, rules=RULES):
    """返回不能发的原因；空列表表示程序没发现问题（仍要人确认）。"""
    bad = [r["why"] for r in rules["reply_ban"] if any(w in text for w in r["words"])]
    if re.search(r"[0-9０-９一二三四五六七八九十几半]+\s*(分钟|小时|秒|元|块)", text):
        bad.append("给出了没有依据的时间或金额")
    if not text.strip():
        bad.append("空白")
    if len(text) > rules["reply_max_chars"]:
        bad.append("太长")
    return bad


def reply_for(level, draft, use_draft=False, rules=RULES):
    """默认只用固定话术：考试里大模型的草稿没过关。use_draft 打开时，等级 3、4 的草稿过了检查才用；等级 1、2 永远不用。"""
    fixed = rules["templates"][str(level)]
    if level <= 2 or draft is None or not use_draft:
        return {"text": fixed, "source": "固定话术", "blocked": []}
    bad = check_reply(draft, rules)
    return {"text": fixed if bad else draft, "source": "固定话术" if bad else "大模型草稿", "blocked": bad}


def order(queue):
    """先按等级，再按到达先后。queue 里每项要有 level 和 t。"""
    return sorted(queue, key=lambda x: (x["level"], x["t"]))
