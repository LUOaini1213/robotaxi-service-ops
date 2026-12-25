"""故意改坏关键代码，看测试会不会变红。在临时副本里改，不碰工作区。结果写进 results/mutation.json。"""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
M = [
    ("robotaxi_ops/triage.py", 'state["stopped_sec"] >= r["min_stop"]', 'state["stopped_sec"] > r["min_stop"]', "停车时限差一秒"),
    ("robotaxi_ops/triage.py", 'bool(state.get("collision"))', "False", "忽略碰撞信号"),
    ("robotaxi_ops/triage.py", "text.lower()", "text", "英文大小写不处理"),
    ("robotaxi_ops/triage.py", "hits[0][0] if hits", "hits[-1][0] if hits", "取最不急的一条"),
    ("robotaxi_ops/triage.py", "+ fact_hits(facts, rules)", "", "不用大模型听出来的情况"),
    ("robotaxi_ops/triage.py", "level <= 2, \"must\"", "level <= 1, \"must\"", "等级 2 不再要求真人"),
    ("robotaxi_ops/triage.py", "if level <= 2 or draft is None or", "if draft is None or", "紧急求助也用大模型草稿"),
    ("robotaxi_ops/triage.py", " or not use_draft", "", "没过关的草稿默认打开"),
    ("robotaxi_ops/triage.py", 'any(w in text for w in r["words"])]\n    if', 'False]\n    if', "不拦禁用说法"),
    ("robotaxi_ops/triage.py", 'if len(text) > rules["reply_max_chars"]', "if False", "不管回复长度"),
    ("robotaxi_ops/triage.py", '(x["level"], x["t"])', '(x["t"], x["level"])', "排队顺序写反"),
    ("robotaxi_ops/triage.py", ".get(k) is True", ".get(k)", "大模型乱填也当真"),
    ("robotaxi_ops/queue_sim.py", "for q in (high, low)", "for q in (low, high)", "仿真里先处理不急的"),
    ("robotaxi_ops/queue_sim.py", "wait[j] = t - arrive[j]", "wait[j] = t + handle[j] - arrive[j]", "等待里混进处理时间"),
    ("robotaxi_ops/queue_sim.py", "arrive[i] + delay[i]", "arrive[i]", "忽略大模型的反应时间"),
    ("robotaxi_ops/queue_sim.py", "u >= miss, v < false", "u >= 0, v < false", "假装没有漏判"),
    ("robotaxi_ops/queue_sim.py", "c / (c - load)", "1 / (c - load)", "排队公式写错"),
    ("scripts/s06_evaluate.py", 'r["truth"] <= 2]\n    calm', 'r["truth"] <= 1]\n    calm', "漏判的分母算错"),
    ("scripts/s03_public_stats.py", '1 - r["done"] / r["requests"]', 'r["done"] / r["requests"]', "没成的比例写反"),
    ("scripts/s02_aggregate_big.py", "buf.count('\"') % 2 == 0", "True", "跨行的引号拆错"),
    ("web/triage.js", "a[0] - b[0]", "b[0] - a[0]", "网页取最不急的一条"),
    ("web/triage.js", "item.level <= 2 && !item.human", "false", "网页不等真人接手就能发"),
    ("scripts/s07_simulate.py", "+ talk * contact_urgent\n", "+ talk\n", "仿真里把所有留言都当紧急"),
    ("scripts/s07_simulate.py", 'miss=by_state * a["missed"] / a["urgent"] + (1 - by_state)', 'miss=(1 - by_state) * a["missed"] / a["urgent"] + by_state', "两类紧急求助的比例用反"),
    ("scripts/s03_public_stats.py", 'mins("req", "acc")', 'mins("acc", "pick")', "派车前的等待算成派车后的"),
    ("scripts/s03_public_stats.py", "(ok.wait > 30)", "(ok.wait >= 30)", "30 分钟以上多算了正好 30 分钟的"),
    ("scripts/s06_evaluate.py", '(m["id"] in drop and not keep_dropped)', 'm["id"] in drop', "说是算进剔除的，其实没算"),
    ("web/triage.js", "item.level > 2 || !!item.human", "true", "网页不接手也能把等级改低"),
    ("robotaxi_ops/triage.py", "一二三四五六七八九十几半", "", "回复里的中文时间拦不住"),
    ("config/rules.json", '"min_stop": 10, "why": "车停在铁轨上"', '"min_stop": 60, "why": "车停在铁轨上"', "铁轨时限放宽"),
]


def main():
    out = []
    for path, a, b, what in M:
        with tempfile.TemporaryDirectory() as tmp:
            w = pathlib.Path(tmp) / "r"
            shutil.copytree(ROOT, w, ignore=shutil.ignore_patterns(".git", "raw", "__pycache__", ".pytest_cache"))
            f = w / path
            s = f.read_text(encoding="utf-8")
            assert s.count(a) == 1, (path, a, s.count(a))
            f.write_text(s.replace(a, b), encoding="utf-8", newline="\n")
            # 不算“说明是不是最新”的那条：它对任何改动都会红，不能当证据
            r = subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", "-q", "-x", "--tb=no", "-p", "no:cacheprovider",
                                "--deselect", "tests/test_results.py::test_generated_files_are_current"], cwd=w, capture_output=True, text=True, encoding="utf-8")
            hit = [x.split(" ")[1] for x in r.stdout.splitlines() if x.startswith("FAILED")]
            out.append(dict(file=path, change=what, caught=r.returncode == 1 and bool(hit), by=hit[0].split("::")[-1] if hit else ""))
            print(out[-1], flush=True)
    res = dict(total=len(out), caught=sum(x["caught"] for x in out), items=out)
    (ROOT / "results/mutation.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
