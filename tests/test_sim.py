import json
import pathlib

import numpy as np
import pytest

from robotaxi_ops.queue_sim import erlang_c, run, simulate, theory_waits

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_erlang_c_known_values():
    assert erlang_c(1, 0.5) == pytest.approx(0.5)
    assert erlang_c(2, 1.0) == pytest.approx(1 / 3)


def test_by_hand_priority_and_no_interruption():
    w = simulate(1, np.array([0., 1, 2, 3]), np.array([5., 5, 5, 5]), np.array([1, 1, 1, 0]))
    assert list(w) == [0, 9, 13, 2]


def test_by_hand_two_people():
    assert list(simulate(2, np.array([0., 0, 1]), np.array([4., 6, 1]), np.array([1, 1, 1]))) == [0, 0, 3]


def test_late_recognition_waits_until_model_answers():
    a, h, p = np.array([0., 1, 2]), np.array([5., 5, 5]), np.array([1, 1, 0])
    assert list(simulate(1, a, h, p, np.array([0., 0, 1]))) == [0, 9, 3]
    assert list(simulate(1, a, h, p, np.array([0., 0, 9]))) == [0, 4, 8]


def test_matches_formula():
    r = 5 * .8 / 4
    f, u, o = theory_waits(5, r * .1, r * .9, 4)
    res = {m: [run(5, r, .1, 4, m, 0, 0, 0, s, 60000) for s in range(6)] for m in (None, 0)}
    mean = lambda m, urgent: np.mean([w[x == urgent].mean() for w, x in res[m]])
    assert mean(None, True) == pytest.approx(f, rel=.1)
    assert mean(0, True) == pytest.approx(u, rel=.1)
    assert mean(0, False) == pytest.approx(o, rel=.1)


def test_missing_urgent_requests_makes_them_wait_longer():
    p = lambda miss, false: np.mean([w[u].mean() for w, u in (run(5, 1, .1, 4, miss, false, 0, 0, s, 30000) for s in range(3))])
    assert p(0, 0) < p(.3, 0) < p(1, 0)
    assert p(0, 0) < p(0, .5)


def test_result_file_is_sane():
    d = json.loads((ROOT / "results/queue_sim.json").read_text(encoding="utf-8"))
    c = d["check"]
    for a in ("fifo", "urgent", "other"):
        assert c[a + "_sim"] == pytest.approx(c[a + "_formula"], rel=.1)
    for r in d["table"]:
        assert r["perfect"]["urgent_p95_sec"] <= r["first_come"]["urgent_p95_sec"]


def test_table_cell_recomputes():
    from scripts.s07_simulate import measure, methods
    d = json.loads((ROOT / "results/queue_sim.json").read_text(encoding="utf-8"))
    row, b = d["table"][0], d["base"]
    m, _ = methods(b["contacts_per_100_rides"], b["contact_urgent_share"])
    for k in ("first_come", "rules_model"):
        x = measure(d["agents"], row["vehicles"], b["handle_min"], b["contacts_per_100_rides"], b["contact_urgent_share"], b["busy_factor"], m[k], 10)
        assert x["urgent_p95_sec"] == pytest.approx(row[k]["urgent_p95_sec"], rel=.02)
        assert x["other_mean_sec"] == pytest.approx(row[k]["other_mean_sec"], rel=.02)


def test_miss_rate_is_weighted_by_where_urgent_requests_come_from():
    """没有乘客留言时，紧急求助全是车停在要害位置，规则一条都不会漏；全靠留言时，漏判率等于考试里听话那部分的。"""
    from scripts.s07_simulate import E, methods
    m, by_state = methods(0, .05)
    assert by_state == 1 and m["rules"]["miss"] == 0 and m["model_only"]["miss"] == pytest.approx(5 / 17)
    m, by_state = methods(1e9, 1)
    t = E["by_source"]["talk"]["rules"]
    assert by_state < 1e-6 and m["rules"]["miss"] == pytest.approx(t["missed"] / t["urgent"], rel=1e-4)
    base, _ = methods(5, .05)
    assert base["rules"]["miss"] < E["rules"]["miss_rate"]
