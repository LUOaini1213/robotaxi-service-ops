"""用提交进仓的数据重算，核对结果文件、说明和网页里的数。原始大表不在仓里，所以公开数据部分只核对内部能不能对上。"""
import csv
import io
import json
import pathlib
import re
from collections import Counter

from scripts import s02_aggregate_big as big
from scripts import s03_public_stats as pub
from scripts import s06_evaluate as ev
from scripts import s08_build as build

ROOT = pathlib.Path(__file__).resolve().parents[1]
R = lambda n: json.loads((ROOT / f"results/{n}.json").read_text(encoding="utf-8"))


def test_quarter_table_recomputes():
    assert pub.operator_a_requests() == R("public_stats")["operator_a"]["quarters"]


def test_quarter_trips_match_monthly_table():
    a = R("public_stats")["operator_a"]
    m = {x["month"]: x["trips"] for x in a["months"]}
    for q in a["quarters"]:
        y, k = q["quarter"].split("Q")
        total = sum(m[f"{y}-{i:02d}"] for i in range(int(k) * 3 - 2, int(k) * 3 + 1))
        assert abs(total - q["done"]) / total < .001, q["quarter"]


def test_operator_b_adds_up():
    b = R("public_stats")["operator_b"]
    assert abs(b["completed"] - b["month_table_trips"]) < 20
    assert sum(h["rides"] for h in b["by_hour"]) >= b["completed"] - 20
    assert sum(h["stops"] for h in b["by_hour"]) == b["stops"]["visible"]
    assert all(z["rides"] >= pub.MIN_N for z in b["by_zip"])


def test_big_table_counters():
    t = Counter()
    big.tally_trips(io.StringIO('a,TripFulfilled,ReasonUnfulfilled,NumberPassengers,WAVReq\nx,Y,,2,N\nx,N,"Passenger no-show",0,N\n,,,,\n'), t)
    assert t == {("Y", "", "N"): 1, ("N", "Passenger no-show", "N"): 1}
    c = Counter()
    head = "TCPID,TimeofIncident,CollisionOccupant,CitViolation,PUDOTravelLane,ComplaintSafety,ComplaintPUDO\n"
    big.tally_incidents(io.StringIO(head + 'x,Redacted,N,"a\nb, c",Redacted,Y,Y\nx,Redacted,Y,,N,N,N\nx,Redacted,N,,Redacted,N,N\n'), c)
    assert (c["rows"], c["complaint_any"], c["ComplaintSafety"], c["collision"], c["blank"], c["pudo_far_from_curb_redacted"]) == (3, 1, 1, 1, 1, 2)


def test_eval_recomputes():
    rows, _ = ev.load("test")
    for h in ("rules", "model_only", "rules_model"):
        assert ev.score(rows, h) == R("triage_eval")["test"][h]


def test_draft_review_ids_exist():
    d = R("triage_eval")["test"]
    assert d["draft_review_bad"] == len(list(csv.DictReader(open(ROOT / "config/draft_review.csv", encoding="utf-8"))))
    assert d["draft_review_bad"] < d["drafts"]["total"]


def test_wilson():
    assert ev.wilson(0, 10) == [0, 0.2775]


def test_every_test_message_is_scored_or_listed_as_dropped():
    msgs = {m["id"] for m in ev.lines(ROOT / "data/messages_test.jsonl")}
    drop = {r["id"] for r in csv.DictReader(open(ROOT / "config/dropped_messages.csv", encoding="utf-8"))}
    plan = {f"T{i:02d}-{s}" for i in range(1, 49) for s in ("short", "calm", "english")}
    assert msgs | drop == plan
    assert R("triage_eval")["test"]["messages"] == len(plan - drop)


def test_generated_files_are_current():
    for name, text in build.render().items():
        assert (ROOT / name).read_text(encoding="utf-8") == text, name


def test_sources_have_url_and_date():
    for s in json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8")):
        assert s["url"].startswith("https://") and re.fullmatch(r"2026-12-\d\d", s["seen"])
