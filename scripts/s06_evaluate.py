"""给四种做法打分，写进 results/triage_eval.json。"""
import csv
import json
import pathlib
import statistics
import sys
from math import sqrt

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from robotaxi_ops.triage import RULES, check_reply, decide, fact_hits, state_hits  # noqa: E402


def wilson(k, n, z=1.96):
    p, d = k / n, 1 + z * z / n
    m, h = p + z * z / (2 * n), z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round(max(0, (m - h) / d), 4), round(min(1, (m + h) / d), 4)]


def lines(p):
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def load(split, keep_dropped=False):
    sc = {r["id"]: r for r in csv.DictReader(open(ROOT / "config/scenarios.csv", encoding="utf-8"))}
    drop = {r["id"]: r["why"] for r in csv.DictReader(open(ROOT / "config/dropped_messages.csv", encoding="utf-8"))}
    mod = {m["id"]: m for m in lines(ROOT / f"data/model_{split}.jsonl")}
    out = []
    for m in lines(ROOT / f"data/messages_{split}.jsonl"):
        if (m["id"] in drop and not keep_dropped) or m["id"] not in mod:
            continue
        s = sc[m["scenario"]]
        st = RULES["states"][s["state"]]
        r = mod[m["id"]]
        words = decide(m["text"], st)
        both = decide(m["text"], st, r["facts"])
        # 大模型没给出结果时按“紧急”处理，宁可多看一眼
        out.append({**m, "desc": s["desc"], "state": s["state"], "truth": int(s["level"]), "model": r, "levels": {
            "rules": words["level"], "model_only": r["lone_level"] or 2, "rules_model": both["level"],
            # 事后补算：不用词表，只用车辆状态规则加大模型听出来的情况
            "no_words": min([h[0] for h in state_hits(st) + fact_hits(r["facts"])], default=4)},
            # 光看车辆状态就能判成紧急的（铁轨、消防站、路口、碰撞等）；其余要靠听懂乘客的话
            "source": "state" if min([h[0] for h in state_hits(st)], default=4) <= 2 else "talk"})
    return out, len(drop)


def score(rows, how):
    urgent = [r for r in rows if r["truth"] <= 2]
    calm = [r for r in rows if r["truth"] >= 3]
    miss = [r["id"] for r in urgent if r["levels"][how] >= 3]
    false = [r["id"] for r in calm if r["levels"][how] <= 2]
    lvl1 = [r for r in rows if r["truth"] == 1]
    return dict(urgent=len(urgent), missed=len(miss), miss_rate=round(len(miss) / len(urgent), 4) if urgent else None, miss_ci95=wilson(len(miss), len(urgent)) if urgent else None,
                calm=len(calm), false_urgent=len(false), false_rate=round(len(false) / len(calm), 4) if calm else None, false_ci95=wilson(len(false), len(calm)) if calm else None,
                level1=len(lvl1), level1_to_low=sum(r["levels"][how] >= 3 for r in lvl1), level1_to_2=sum(r["levels"][how] == 2 for r in lvl1),
                exact=round(sum(r["levels"][how] == r["truth"] for r in rows) / len(rows), 4), missed_ids=miss, false_ids=false,
                missed_scenarios=len({i.split("-")[0] for i in miss}))


def main():
    res = {}
    for split in ("dev", "test"):
        rows, _ = load(split)
        if not rows:
            continue
        r = {h: score(rows, h) for h in ("rules", "model_only", "rules_model")}
        urgent = [x for x in rows if x["truth"] <= 2]
        r["first_come"] = dict(urgent=len(urgent), missed=len(urgent), note="先到先处理不分急缓，等于每条紧急求助都按普通的排")
        r["by_source"] = {s: {h: {k: v for k, v in score([x for x in rows if x["source"] == s], h).items() if k in ("urgent", "missed", "calm", "false_urgent")}
                              for h in ("rules", "model_only", "rules_model")} for s in ("state", "talk")}
        r["no_words_after_the_fact"] = {k: v for k, v in score(rows, "no_words").items() if k in ("urgent", "missed", "calm", "false_urgent", "missed_ids")}
        # 只有大模型听出来、规则没听出来的紧急求助
        r["only_model_caught"] = sum(x["levels"]["rules"] >= 3 and x["levels"]["rules_model"] <= 2 for x in urgent)
        r["by_style"] = {s: {h: sum(x["levels"][h] >= 3 for x in urgent if x["style"] == s) for h in ("rules", "model_only", "rules_model")}
                         for s in ("short", "calm", "english")}
        d = [x for x in rows if x["model"].get("draft") is not None]
        bad = [(x["id"], check_reply(x["model"]["draft"])) for x in d]
        bad = [b for b in bad if b[1]]
        why = {}
        for _, ws in bad:
            for w in ws:
                why[w] = why.get(w, 0) + 1
        if split == "test":
            review = [x["id"] for x in csv.DictReader(open(ROOT / "config/draft_review.csv", encoding="utf-8"))]
            assert set(review) <= {x["id"] for x in d}
            r["draft_review_bad"] = len(review)
            every, _ = load(split, keep_dropped=True)  # 不剔除也算一遍，看结论会不会变
            r["with_dropped"] = {h: {k: v for k, v in score(every, h).items() if k in ("urgent", "missed", "calm", "false_urgent")}
                                 for h in ("rules", "model_only", "rules_model")}
        r["drafts"] = dict(total=len(d), blocked=len(bad), reasons=why, blocked_ids=[b[0] for b in bad])
        sec = sorted(x["model"]["facts_sec"] for x in rows)
        r["model_seconds"] = dict(median=round(statistics.median(sec), 1), p90=round(sec[int(len(sec) * .9)], 1))
        r["messages"], r["scenarios"] = len(rows), len({x["scenario"] for x in rows})
        r["model_failures"] = sum(x["model"]["facts"] is None or x["model"]["lone_level"] is None for x in rows)
        res[split] = r
    res["dropped"] = [r for r in csv.DictReader(open(ROOT / "config/dropped_messages.csv", encoding="utf-8"))]
    (ROOT / "results/triage_eval.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
