"""从官方公开表算出运营指标，写进 results/public_stats.json。

运营商 A = Waymo（许可证 PSG0038152，正式收费运营）；运营商 B = Zoox（0038380-P，免费试运营、车上没有安全员）。
两家的业务阶段、车队和公开字段都不同，所以分开看，不做比较。
"""
import csv
import io
import json
import pathlib
import re
import zipfile

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
MIN_N = 100  # 少于 100 单的格子不公布
COUNTY = {"6075": "旧金山", "6081": "圣马特奥", "6085": "圣克拉拉", "6037": "洛杉矶", "6001": "阿拉米达"}


def num(s):
    return float(str(s).replace(",", "").strip())


def walk(zf, prefix=""):
    """连同压缩包里的压缩包一起读。"""
    for i in zf.infolist():
        if i.filename.lower().endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(zf.read(i))) as inner:
                yield from walk(inner, i.filename + "/")
        elif i.filename.lower().endswith(".csv"):
            yield prefix + i.filename, (lambda i=i: zf.read(i).decode("utf-8-sig", "replace"))


def month_and_tract():
    months, tract = {}, {}
    for z in sorted(RAW.glob("*.zip")):
        with zipfile.ZipFile(z) as zf:
            for name, read in walk(zf):
                base = name.split("/")[-1]
                if "0038152" not in base:
                    continue
                if re.search(r"month(ly)?[-_ ]*tract", base, re.I):
                    for r in csv.DictReader(io.StringIO(read())):
                        if (r.get("TripsStart") or "").replace(",", "").isdigit() and r["Year"] and r["Month"]:
                            key = (int(r["Year"]), int(r["Month"]))
                            t = r["Tract"].lstrip("0")
                            tract.setdefault(key, {})[t] = num(r["TripsStart"])
                elif re.search(r"month(y)?[-_ ]*(level|part0)", base, re.I):
                    for r in csv.DictReader(io.StringIO(read())):
                        if not (r.get("TotalTrips") or "").replace(",", "").strip().isdigit():
                            continue
                        key = (int(r["Year"]), int(r["Month"]))
                        row = {k: num(r[k]) for k in r if k and k.startswith("Total") and r[k]}
                        if row["TotalTrips"] > months.get(key, {}).get("TotalTrips", 0):
                            months[key] = row
    out = []
    for (y, m), r in sorted(months.items()):
        if (y, m) < (2023, 9):
            continue
        p1, p2, p3 = (r[f"TotalVMTPeriod{i}"] for i in (1, 2, 3))
        out.append(dict(month=f"{y}-{m:02d}", trips=int(r["TotalTrips"]),
                        empty_share=round((p1 + p2) / (p1 + p2 + p3), 4), idle_share=round(p1 / (p1 + p2 + p3), 4),
                        pickup_share=round(p2 / (p1 + p2 + p3), 4),
                        idle_hours_per_trip=round(r["TotalWaiting"] / r["TotalTrips"], 3),
                        wav_fleet=int(r.get("TotalWAVsAvail", 0)), wav_requested=int(r.get("TotalWAVsRequested", 0)),
                        vmt=[round(p1), round(p2), round(p3)]))
    last = max(k for k in tract if sum(tract[k].values()) > 0)
    s = pd.Series(tract[last]).sort_values(ascending=False)
    top = max(1, round((s > 0).sum() * .1))  # 只在有订单的小区里取前一成，没有订单的不拿来凑数
    area = dict(month=f"{last[0]}-{last[1]:02d}", tracts=len(s), tracts_with_trips=int((s > 0).sum()), trips=int(s.sum()),
                zero_tracts=int((s == 0).sum()), top10pct_share=round(s.iloc[:top].sum() / s.sum(), 4), top10pct_tracts=top,
                by_county={COUNTY.get(k, k): int(v) for k, v in s.groupby(s.index.str[:4]).sum().items()})
    return out, area


def operator_a_requests():
    rows = []
    for f in sorted((ROOT / "data/interim").glob("20*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        r = dict(quarter=f.stem, requests=0, done=0, passenger=0, no_show=0, company=0, not_accepted=0, other=0)
        for t in d["trips"]:
            why = t["reason"].lower()
            k = ("done" if t["fulfilled"] == "Y" else "passenger" if "by passenger" in why else "no_show" if "no-show" in why
                 else "company" if "by av" in why else "not_accepted" if "not accepted" in why else "other")
            r[k] += t["n"]
            r["requests"] += t["n"]
        inc = d["incidents"]
        r["unfulfilled_share"] = round(1 - r["done"] / r["requests"], 4)
        for k in ("ComplaintSafety", "ComplaintPUDO", "ComplaintAccessibility", "ComplaintWAV", "ComplaintCustomerService",
                  "ComplaintOther", "complaint_any", "Citation"):
            r[k] = inc.get(k, 0)
        r["complaints_per_100k_trips"] = round(inc.get("complaint_any", 0) / r["done"] * 1e5, 2)
        r["safety_complaints_per_100k_trips"] = round(inc.get("ComplaintSafety", 0) / r["done"] * 1e5, 2)
        rows.append(r)
    return rows


def q(s, *ps):
    return {f"p{p}": round(float(np.percentile(s, p)), 2) for p in ps}


def operator_b():
    with zipfile.ZipFile(RAW / "pilot/av-pilot-2026q3.zip") as zf:
        def rd(end):
            n = next(x for x in zf.namelist() if x.endswith(end))
            return pd.read_csv(io.BytesIO(zf.read(n)), dtype=str, keep_default_na=False)
        t, s = rd("Driverless_Trip-Level.csv"), rd("Driverless_Stoppage-Incident.csv")
        m = rd("Driverless_Month-Level.csv")
    f = "%Y%m%d %H:%M:%S"
    out = {"period": "2026-07-01 至 2026-09-30", "rows": len(t), "rows_redacted": int((t.TripFulfilled == "REDACTED").sum()),
           "month_table_trips": int(m.TotalTrips.astype(int).sum())}
    ok = t[t.TripFulfilled == "Y"].copy()
    for a, b in [("req", "TripStartDate"), ("acc", "TripAcceptDate"), ("pick", "TripPickupDate"), ("drop", "TripDropoffDate")]:
        ok[a] = pd.to_datetime(ok[b], format=f, errors="coerce")
    mins = lambda a, b: (ok[b] - ok[a]).dt.total_seconds() / 60
    ok["wait"], ok["queue"], ok["drive"] = mins("req", "pick"), mins("req", "acc"), mins("acc", "pick")
    ok = ok[ok.wait.notna()]
    out["completed"] = len(ok)
    out["wait_min"] = {"total": q(ok.wait, 10, 50, 90, 95), "before_assigned": q(ok.queue, 50, 90), "assigned_to_pickup": q(ok.drive, 50, 90),
                       "queue_share_of_wait": round(float(ok.queue.sum() / ok.wait.sum()), 4),
                       "over_30min_share": round(float((ok.wait > 30).mean()), 4)}
    v = {k: pd.to_numeric(ok[k], errors="coerce").sum() for k in ("VMTP1", "VMTP2", "VMTP3")}
    mv = {k: m[f"TotalVMTPeriod{i}"].map(num).sum() for i, k in enumerate(v, 1)}
    out["empty_share"] = round(float((mv["VMTP1"] + mv["VMTP2"]) / sum(mv.values())), 4)
    out["empty_share_from_trip_rows"] = round(float((v["VMTP1"] + v["VMTP2"]) / sum(v.values())), 4)
    st = s[s.DateTime != "REDACTED"].copy()
    st["t0"], st["t1"] = (pd.to_datetime(st[c], format=f) for c in ("DateTime", "TimeResolution"))
    st["dur"] = (st.t1 - st.t0).dt.total_seconds() / 60
    H = range(8, 23)
    out["by_hour"] = [dict(hour=h, rides=int((ok.req.dt.hour == h).sum()), wait_p50=round(float(ok.wait[ok.req.dt.hour == h].median()), 1),
                           wait_p90=round(float(ok.wait[ok.req.dt.hour == h].quantile(.9)), 1), stops=int((st.t0.dt.hour == h).sum())) for h in H]
    z = ok.groupby("PickUpZip").wait.agg(n="size", p50="median", p90=lambda x: x.quantile(.9)).query(f"n>={MIN_N}").sort_values("n", ascending=False)
    out["by_zip"] = [dict(zip=k, rides=int(r.n), wait_p50=round(r.p50, 1), wait_p90=round(r.p90, 1)) for k, r in z.iterrows()]
    # 车辆在线时长：每辆车每天从第一次接单到最后一次送完
    g = ok.assign(day=ok.acc.dt.date).groupby(["VIN", "day"]).agg(a=("acc", "min"), b=("drop", "max"))
    hrs = float(((g.b - g.a).dt.total_seconds() / 3600).clip(0, 24).sum())
    ev = sorted([(x, 1) for x in st.t0] + [(x, -1) for x in st.t1])
    others = [int(((st.t0 <= x) & (st.t1 > x)).sum()) - 1 for x in st.t0]
    per_h = st.groupby(st.t0.dt.hour).size()
    peak = st[st.t0.dt.hour == per_h.idxmax()]
    days = peak.groupby(peak.t0.dt.date).size()
    yes = lambda c: int((st[c] == "Y").sum())
    out["stops"] = {
        "reported": len(s), "visible": len(st), "vehicles": int(ok.VIN.nunique()), "vehicle_days": len(g), "vehicle_hours": round(hrs),
        "avg_vehicles_per_day": round(len(g) / g.index.get_level_values("day").nunique(), 1),
        "per_100_completed": round(len(s) / out["month_table_trips"] * 100, 2), "per_vehicle_hour": round(len(s) / hrs, 4),
        "minutes": {**q(st.dur, 50, 75, 90, 95, 99), "mean": round(float(st.dur.mean()), 2), "max": round(float(st.dur.max()), 1)},
        "over_5min": int((st.dur > 5).sum()), "over_10min": int((st.dur > 10).sum()),
        "started_while_another_stopped": sum(o > 0 for o in others), "max_at_once": max(others) + 1,
        "max_at_once_date": str(st.t0.iloc[others.index(max(others))].date()),
        "peak_hour": int(per_h.idxmax()), "peak_hour_days": len(days), "peak_hour_busiest_day": int(days.max()),
        "flags": {"占住行车道": yes("LocTravelLane"), "离路边超过 46 厘米": yes("LocCurb"), "停在路口": yes("LocIntersection"),
                  "占住人行横道": yes("LocCrosswalk"), "占住自行车道": yes("LocBikeLane"), "占住公交设施": yes("LocTransitInf"),
                  "离轨道不到 2.3 米": yes("LocRail"), "挡住消防站出入口": yes("LocDrivewayFD")},
        "passenger_on_board": yes("PassengerPresent"), "resumed_without_staff_on_site": int((st.Resolution == "Resume operations").sum())}
    crit = (st.LocRail == "Y") | (st.LocDrivewayFD == "Y") | (st.LocIntersection == "Y") | (st.LocCrosswalk == "Y") | (st.LocTransitInf == "Y")
    out["stops"]["critical_place"] = int(crit.sum())
    out["stops"]["critical_p50"] = round(float(st.dur[crit].median()), 2)
    out["stops"]["other_p50"] = round(float(st.dur[~crit].median()), 2)
    out["stops"]["critical_p90"] = round(float(st.dur[crit].quantile(.9)), 2)
    out["stops"]["other_p90"] = round(float(st.dur[~crit].quantile(.9)), 2)
    out["stops"]["durations_over_2min"] = [round(x, 2) for x in np.percentile(st.dur, range(0, 101, 2))]
    return out


def main():
    months, area = month_and_tract()
    res = dict(operator_a=dict(months=months, area=area, quarters=operator_a_requests()), operator_b=operator_b())
    (ROOT / "results/public_stats.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
