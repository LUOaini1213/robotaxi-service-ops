"""把求助语句交给本机大模型：听懂情况、直接定级（对照）、起草回复。每条立刻存盘，断了能续。

用法：python scripts/s05_run_models.py dev|test
"""
import csv
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from robotaxi_ops import llm  # noqa: E402
from robotaxi_ops.triage import RULES, decide  # noqa: E402


def main(split):
    start = time.time()
    sc = {r["id"]: r for r in csv.DictReader(open(ROOT / "config/scenarios.csv", encoding="utf-8"))}
    path = ROOT / f"data/model_{split}.jsonl"
    done = {json.loads(x)["id"] for x in path.read_text(encoding="utf-8").splitlines()} if path.exists() else set()
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        for line in (ROOT / f"data/messages_{split}.jsonl").read_text(encoding="utf-8").splitlines():
            m = json.loads(line)
            if m["id"] in done:
                continue
            if time.time() - start > 520:  # 一次最多占大模型约 9 分钟，下次接着跑
                sys.exit(3)
            st = RULES["states"][sc[m["scenario"]]["state"]]
            facts, s1 = llm.extract_facts(m["text"], st)
            lone, s2 = llm.level_only(m["text"], st)
            row = dict(id=m["id"], facts=facts, facts_sec=s1, lone_level=(lone or {}).get("level"), lone_sec=s2)
            if decide(m["text"], st, facts)["level"] >= 3:
                d, s3 = llm.draft_reply(m["text"], st)
                row.update(draft=(d or {}).get("reply"), draft_sec=s3)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()


if __name__ == "__main__":
    main(sys.argv[1])
