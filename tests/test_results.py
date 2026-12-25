"""用提交进仓的数据重算，核对结果文件、说明和网页里的数。原始大表不在仓里，所以公开数据部分只核对内部能不能对上。"""
import csv
import io
import json
import pathlib
import re
import zipfile
from collections import Counter

import pytest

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


def test_operator_b_by_hand(tmp_path, monkeypatch):
    """手写四单、两次停车，答案能心算，用来核对等车、派车占比和停车重叠的算法。"""
    d = "20260701 "
    trip = lambda ok, a, b, c, e: ["Y" if ok else "REDACTED", *(d + x if ok else "REDACTED" for x in (a, b, c, e)), "V1", "1", "1", "2", "94110"]
    trips = [trip(1, "09:00:00", "09:06:00", "09:10:00", "09:20:00"), trip(1, "10:00:00", "10:10:00", "10:40:00", "10:50:00"),
             trip(1, "11:00:00", "11:04:00", "11:30:00", "11:40:00"), trip(0, "", "", "", "")]
    locs = ["LocCurb", "LocTravelLane", "LocIntersection", "LocCrosswalk", "LocBikeLane", "LocTransitInf", "LocRail", "LocDrivewayFD"]
    stops = [[d + "09:00:00", d + "09:06:00", *"YYYNNNNN", "Y", "Resume operations"], [d + "09:05:00", d + "09:08:00", *"NYNNNNNN", "N", "Resume operations"],
             ["REDACTED"] * 12]
    table = lambda head, rows: "\n".join(",".join(r) for r in [head, *rows])
    (tmp_path / "pilot").mkdir()
    with zipfile.ZipFile(tmp_path / "pilot/av-pilot-2026q3.zip", "w") as z:
        z.writestr("a_Driverless_Trip-Level.csv", table(["TripFulfilled", "TripStartDate", "TripAcceptDate", "TripPickupDate", "TripDropoffDate", "VIN",
                                                         "VMTP1", "VMTP2", "VMTP3", "PickUpZip"], trips))
        z.writestr("a_Driverless_Stoppage-Incident.csv", table(["DateTime", "TimeResolution", *locs, "PassengerPresent", "Resolution"], stops))
        z.writestr("a_Driverless_Month-Level.csv", "TotalTrips,TotalVMTPeriod1,TotalVMTPeriod2,TotalVMTPeriod3\n3,1,1,2\n")
    monkeypatch.setattr(pub, "RAW", tmp_path)
    b = pub.operator_b()
    assert (b["completed"], b["rows_redacted"], b["wait_min"]["total"]["p50"]) == (3, 1, 30)
    assert b["wait_min"]["queue_share_of_wait"] == pytest.approx(20 / 80)
    assert b["wait_min"]["over_30min_share"] == pytest.approx(1 / 3, abs=1e-4)
    s = b["stops"]
    assert (s["reported"], s["visible"], s["per_100_completed"], s["max_at_once"], s["started_while_another_stopped"], s["over_5min"], s["critical_place"]) == (3, 2, 100, 2, 1, 1, 1)
    assert (s["flags"]["占住行车道"], s["flags"]["离路边超过 46 厘米"], s["passenger_on_board"]) == (2, 1, 1)
    assert b["empty_share"] == .5


def test_scores_split_by_source_add_up():
    t = R("triage_eval")["test"]
    for h in ("rules", "model_only", "rules_model"):
        a, b = t["by_source"]["state"][h], t["by_source"]["talk"][h]
        for k in ("urgent", "missed", "calm", "false_urgent"):
            assert a[k] + b[k] == t[h][k]
    assert ev.score(ev.load("test")[0], "no_words")["missed"] == t["no_words_after_the_fact"]["missed"]
    every, _ = ev.load("test", keep_dropped=True)
    for h, want in t["with_dropped"].items():
        got = ev.score(every, h)
        assert {k: got[k] for k in want} == want and want["urgent"] + want["calm"] > t["messages"]
