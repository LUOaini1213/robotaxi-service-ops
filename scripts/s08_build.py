"""把 results/ 里的数写进网页和说明文字。说明里的数字都从这里来，不手抄。"""
import json
import pathlib
import sys

import jinja2

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from robotaxi_ops.triage import RULES  # noqa: E402
from scripts.s06_evaluate import load  # noqa: E402

DEMO = ["T07-short", "T48-calm", "T25-calm", "T03-calm", "T39-short", "T18-calm", "T26-short", "T37-calm", "T13-calm", "T41-short",
        "T08-short", "T30-calm", "T22-calm", "T45-calm", "T15-short", "T34-short", "T04-calm", "T43-short", "T36-calm", "T11-short"]


def data():
    r = lambda n: json.loads((ROOT / f"results/{n}.json").read_text(encoding="utf-8"))
    rows, _ = load("test")
    by = {x["id"]: x for x in rows}
    demo = [dict(text=by[i]["text"], state=RULES["states"][by[i]["state"]], facts={k: v for k, v in (by[i]["model"]["facts"] or {}).items() if v},
                 draft=by[i]["model"].get("draft")) for i in DEMO if i in by]
    errors = [dict(text=x["text"], desc=x["desc"], truth=x["truth"], got=x["levels"]["rules_model"]) for x in rows
              if (x["truth"] <= 2) != (x["levels"]["rules_model"] <= 2)]
    return dict(rules=RULES, stats=r("public_stats"), eval=r("triage_eval"), sim=r("queue_sim"), demo=demo, errors=errors)


def render():
    d = data()
    env = jinja2.Environment(undefined=jinja2.StrictUndefined, keep_trailing_newline=True)
    env.filters.update(pct=lambda x, k=1: f"{x * 100:.{k}f}%", n=lambda x: f"{x:,.0f}", f=lambda x, k=1: f"{x:.{k}f}")
    ctx = dict(d, A=d["stats"]["operator_a"], B=d["stats"]["operator_b"], E=d["eval"]["test"], S=d["sim"],
               src=json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8")),
               mut=json.loads((ROOT / "results/mutation.json").read_text(encoding="utf-8")) if (ROOT / "results/mutation.json").exists() else None)
    out = {}
    for t in sorted((ROOT / "templates").glob("*.md")):
        out[("README.md" if t.name == "README.md" else "docs/" + t.name)] = env.from_string(t.read_text(encoding="utf-8")).render(**ctx)
    js = (ROOT / "web/triage.js").read_text(encoding="utf-8")
    blob = json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    out["index.html"] = (ROOT / "web/template.html").read_text(encoding="utf-8").replace("/*DATA*/", blob).replace("/*TRIAGE*/", js)
    return out


if __name__ == "__main__":
    for name, text in render().items():
        (ROOT / name).write_text(text, encoding="utf-8", newline="\n")
