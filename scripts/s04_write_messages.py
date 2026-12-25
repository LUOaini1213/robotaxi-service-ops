"""让另一个模型按场景写求助语句。它只看到场景描述和说话方式，看不到等级、规则和代码。

用法：python scripts/s04_write_messages.py dev|test
"""
import csv
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from robotaxi_ops.llm import WRITER, chat  # noqa: E402

STYLES = {"short": "很着急，用中文说一两句很短的口语", "calm": "语气很客气、很平静，用中文说，不夸大，像怕麻烦别人",
          "english": "in casual English, one or two sentences"}


def main(split):
    start = time.time()
    path = ROOT / f"data/messages_{split}.jsonl"
    done = {json.loads(x)["id"] for x in path.read_text(encoding="utf-8").splitlines()} if path.exists() else set()
    rows = [r for r in csv.DictReader(open(ROOT / "config/scenarios.csv", encoding="utf-8")) if r["split"] == split]
    schema = {"type": "object", "properties": {"message": {"type": "string"}}, "required": ["message"]}
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        for r in rows:
            for s, how in STYLES.items():
                i = f"{r['id']}-{s}"
                if i in done:
                    continue
                if time.time() - start > 520:  # 一次最多占大模型约 9 分钟，下次接着跑
                    sys.exit(3)
                for seed in range(11, 17):  # 格式不对就换个随机种子再写
                    out, sec = chat(WRITER, "你扮演正在使用无人出租车的乘客，车上没有司机。根据情况，写一条乘客会发给客服的话。只写乘客说的话，把发生的事说清楚，不要加没有给出的情况。",
                                    f"情况：{r['desc']}\n说话方式：{how}", schema, temperature=0.8, seed=seed, max_tokens=110)
                    if out and out.get("message"):
                        break
                if out and out.get("message"):
                    f.write(json.dumps(dict(id=i, scenario=r["id"], style=s, text=out["message"].strip()), ensure_ascii=False) + "\n")
                    f.flush()


if __name__ == "__main__":
    main(sys.argv[1])
