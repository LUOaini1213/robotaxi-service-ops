"""把官方大表（每季约 1.5–2.9 GB）逐行数一遍，只留汇总。每个季度一个结果文件，断了能接着跑。

用法：python scripts/s02_aggregate_big.py
注意：只数公开的字段。表里被遮住（Redacted）的内容一律当作没有，不去反推。
"""
import csv
import io
import json
import pathlib
import zipfile
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data/raw", ROOT / "data/interim"
QUARTERS = {
    "2025Q1": "waymo-driverless-deployment-2025-q1.zip",
    "2025Q2": "waymo-deployment-2025q2.zip",
    "2025Q3": "waymo-deployment-2025q3.zip",
    "2025Q4": "waymo-deployment-2025q4.zip",
    "2026Q1": "waymo-deployment-2026q1.zip",
    "2026Q2": "waymo-deployment-2026q2.zip",
    "2026Q3": "waymo-deployment-2026q3.zip",
}
FLAGS = ["CollisionOccupant", "ComplaintSafety", "ComplaintPUDO", "ComplaintAccessibility", "ComplaintWAV",
         "ComplaintCustomerService", "ComplaintOther", "Citation"]


def logical_lines(f):
    """按行读；引号没闭合的行和下一行拼起来。"""
    buf = ""
    for line in f:
        buf += line
        if buf.count('"') % 2 == 0:
            yield buf.rstrip("\r\n")
            buf = ""
    if buf:
        yield buf.rstrip("\r\n")


def parse(line):
    return next(csv.reader(io.StringIO(line)))


def tally_trips(f, out):
    head = parse(next(f).lstrip("\ufeff").rstrip("\r\n"))
    a, p, w = head.index("TripFulfilled"), head.index("NumberPassengers"), head.index("WAVReq")
    for line in f:
        x = line.rstrip("\r\n").split(",")
        if '"' in line:
            x = parse(line.rstrip("\r\n"))
        if len(x) > w and x[0]:
            out[(x[a], x[a + 1].strip(), x[w])] += 1


def tally_incidents(f, out):
    it = logical_lines(f)
    head = parse(next(it).lstrip("\ufeff"))
    k = head.index("CollisionOccupant")
    tails = Counter()
    for line in it:
        parts = line.split(",", k)
        if len(parts) > k and parts[0].strip():
            tails[parts[k]] += 1
    names = head[k:]
    for tail, n in tails.items():
        v = dict(zip(names, (s.strip() for s in parse(tail))))
        kinds = [c for c in v if v[c] == "Y"]
        out["rows"] += n
        out["collision"] += n * any(c.startswith("Collision") for c in kinds)
        out["complaint_any"] += n * any(c.startswith("Complaint") for c in kinds)
        out["pudo_far_from_curb"] += n * (v.get("PUDOTravelLane") == "Y")
        out["pudo_far_from_curb_redacted"] += n * ("redact" in v.get("PUDOTravelLane", "").lower())
        out["blank"] += n * (not kinds)
        for c in FLAGS:
            out[c] += n * (v.get(c) == "Y")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for q, name in QUARTERS.items():
        dest = OUT / f"{q}.json"
        if dest.exists():
            continue
        trips, inc = Counter(), Counter()
        with zipfile.ZipFile(RAW / name) as zf:
            for i in zf.infolist():
                n = i.filename.split("/")[-1].lower()
                if not n.endswith(".csv") or "reference" in n:
                    continue
                kind = "t" if "_trips" in n else "i" if "compl" in n else None
                if kind:
                    with zf.open(i) as b:
                        f = io.TextIOWrapper(b, encoding="utf-8", errors="replace", newline="")
                        (tally_trips if kind == "t" else tally_incidents)(f, trips if kind == "t" else inc)
        dest.write_text(json.dumps({
            "trips": [dict(fulfilled=a, reason=b, wav=c, n=n) for (a, b, c), n in sorted(trips.items())],
            "incidents": dict(sorted(inc.items()))}, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        print(q, "ok", flush=True)


if __name__ == "__main__":
    main()
