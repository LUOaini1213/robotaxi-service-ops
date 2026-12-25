"""一条命令重算全部。

python run_all.py               下载官方表、重新汇总、打分、仿真、生成网页和说明（不重新调用大模型）
python run_all.py --from-saved  不碰原始大表，只从仓里保存的数据重算打分、仿真、网页和说明
"""
import pathlib
import subprocess
import sys

STEPS = ["s01_download", "s02_aggregate_big", "s03_public_stats", "s06_evaluate", "s07_simulate", "s08_build"]
if "--from-saved" in sys.argv:
    STEPS = STEPS[3:]
else:
    for f in pathlib.Path("data/interim").glob("*.json"):
        f.unlink()  # 重新数一遍，不用旧的
for s in STEPS:
    print("==", s, flush=True)
    subprocess.run([sys.executable, "-X", "utf8", "-m", f"scripts.{s}"], check=True)
