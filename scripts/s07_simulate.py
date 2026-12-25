"""排队仿真：同样的人手，四种排法下紧急求助等多久、一班人能照看多少辆车。写进 results/queue_sim.json。"""
import json
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from robotaxi_ops.queue_sim import run, theory_waits  # noqa: E402

A = json.loads((ROOT / "config/assumptions.json").read_text(encoding="utf-8"))
P = json.loads((ROOT / "results/public_stats.json").read_text(encoding="utf-8"))["operator_b"]
E = json.loads((ROOT / "results/triage_eval.json").read_text(encoding="utf-8"))["test"]


def rates(contacts, contact_urgent, busy=1.0):
    """每辆车每小时的求助数和其中紧急的占比。"""
    s = P["stops"]
    stops = s["per_vehicle_hour"]
    talk = P["month_table_trips"] / s["vehicle_hours"] * contacts / 100
    urgent = stops * s["critical_place"] / s["visible"] + talk * contact_urgent
    return (stops + talk) * busy, urgent / (stops + talk)


def methods(contacts, contact_urgent):
    """每种排法的漏判、误报和延迟。紧急求助分两类：光看车辆状态就知道的（停在要害位置），和要听懂乘客的话才知道的。
    两类的漏判率差很多，按仿真里各占多少来合，不能拿考试的总漏判率直接套。"""
    s = P["stops"]
    stops = s["per_vehicle_hour"]
    talk = P["month_table_trips"] / s["vehicle_hours"] * contacts / 100
    crit = stops * s["critical_place"] / s["visible"]
    by_state = crit / (crit + talk * contact_urgent)  # 紧急求助里，看状态就知道的占多少
    calm_talk = talk * (1 - contact_urgent)
    calm_talk /= calm_talk + stops - crit  # 不急的里，乘客留言占多少；只有留言会被误报
    m = {"first_come": dict(miss=None, false=0, late_share=0, late_min=0)}
    for k in ("rules", "model_only", "rules_model"):
        a, b = E["by_source"]["state"][k], E["by_source"]["talk"][k]
        m[k] = dict(miss=by_state * a["missed"] / a["urgent"] + (1 - by_state) * b["missed"] / b["urgent"],
                    false=calm_talk * b["false_urgent"] / b["calm"], late_share=0, late_min=0)
    sec = E["model_seconds"]["median"] / 60
    m["rules_model"].update(late_share=(1 - by_state) * E["only_model_caught"] / E["by_source"]["talk"]["rules"]["urgent"], late_min=sec)
    m["model_only"].update(late_share=1 - m["model_only"]["miss"], late_min=sec)
    m["perfect"] = dict(miss=0, false=0, late_share=0, late_min=0)
    return m, by_state


def measure(c, vehicles, handle, contacts, cu, busy, m, seeds):
    r, share = rates(contacts, cu, busy)
    per_min = r * vehicles / 60
    load = per_min * handle / c
    if load >= 0.98:
        return None
    w, u = zip(*(run(c, per_min, share, handle, seed=s, n=A["requests_per_run"], **m) for s in range(seeds)))
    wu = [x[y] for x, y in zip(w, u)]
    p95 = [float(np.percentile(x, 95)) * 60 for x in wu]
    allu, allo = np.concatenate(wu), np.concatenate([x[~y] for x, y in zip(w, u)])
    return dict(load=round(load, 3), urgent_mean_sec=round(float(allu.mean()) * 60, 1), urgent_p95_sec=round(float(np.percentile(allu, 95)) * 60, 1),
                urgent_p95_range=[round(min(p95), 1), round(max(p95), 1)],
                over_goal=round(float((allu * 60 > A["goal_sec"]).mean()), 4),
                other_mean_sec=round(float(allo.mean()) * 60, 1), other_p95_sec=round(float(np.percentile(allo, 95)) * 60, 1))


def capacity(c, goal, base, m):
    """满足目标的最多车数（二分，每次用同样的随机数）。"""
    lo, hi = 0, 4000
    while hi - lo > 5:
        v = (lo + hi) // 2
        x = measure(c, v, base["handle_min"], base["contacts_per_100_rides"], base["contact_urgent_share"], base["busy_factor"], m, 3)
        lo, hi = (v, hi) if x and x["urgent_p95_sec"] <= goal else (lo, v)
    return lo


def main():
    c = A["agents"]
    base = {k: A[k]["base"] for k in ("contacts_per_100_rides", "contact_urgent_share", "handle_min", "busy_factor")}
    ms, by_state = methods(base["contacts_per_100_rides"], base["contact_urgent_share"])
    r, share = rates(base["contacts_per_100_rides"], base["contact_urgent_share"])
    out = dict(agents=c, goal_sec=A["goal_sec"], base=base, requests_per_vehicle_hour=round(r, 4), urgent_share=round(share, 4), urgent_known_from_state=round(by_state, 4), inputs=ms)
    args = (base["handle_min"], base["contacts_per_100_rides"], base["contact_urgent_share"], base["busy_factor"])
    fleet = [int(round(x * c * 60 / base["handle_min"] / r / 10) * 10) for x in (.5, .7, .8, .9)]
    out["table"] = [dict(vehicles=v, per_agent=round(v / c), **{k: measure(c, v, *args, m, A["seeds"]) for k, m in ms.items()}) for v in fleet]
    out["capacity"] = {str(g): {k: capacity(c, g, base, m) for k, m in ms.items()} for g in (30, 60, 120)}
    # 假设换到高低两头，车数固定在基准的 80% 忙碌度
    out["sensitivity"] = []
    v = fleet[2]
    for key in ("contacts_per_100_rides", "contact_urgent_share", "handle_min", "busy_factor"):
        for end in ("low", "high"):
            b = {**base, key: A[key][end]}
            if b == base:
                continue
            ms, _ = methods(b["contacts_per_100_rides"], b["contact_urgent_share"])
            row = {k: measure(c, v, b["handle_min"], b["contacts_per_100_rides"], b["contact_urgent_share"], b["busy_factor"], ms[k], 3)
                   for k in ("first_come", "rules", "rules_model")}
            cap = {k: capacity(c, 120, b, ms[k]) for k in ("first_come", "rules", "rules_model")}
            out["sensitivity"].append(dict(change=key, value=A[key][end], vehicles=v, **row, capacity_120=cap))
    # 和公式解对一遍
    u, o = r * share * v / 60, r * (1 - share) * v / 60
    f, h, l = theory_waits(c, u, o, base["handle_min"])
    ms, _ = methods(base["contacts_per_100_rides"], base["contact_urgent_share"])
    x, y = measure(c, v, *args, ms["first_come"], 10), measure(c, v, *args, ms["perfect"], 10)
    out["check"] = dict(vehicles=v, fifo_formula=round(f * 60, 1), fifo_sim=x["urgent_mean_sec"], urgent_formula=round(h * 60, 1),
                        urgent_sim=y["urgent_mean_sec"], other_formula=round(l * 60, 1), other_sim=y["other_mean_sec"])
    (ROOT / "results/queue_sim.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
