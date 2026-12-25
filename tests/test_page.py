import json
import pathlib
import re
import shutil
import subprocess

import pytest

from robotaxi_ops.triage import RULES, check_reply, decide
from scripts.s06_evaluate import load

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_page_is_self_contained():
    t = (ROOT / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"<(script|link|img)[^>]+(src|href)=", t) and "fetch(" not in t


@pytest.mark.skipif(not shutil.which("node"), reason="需要 node")
def test_page_rules_match_python():
    rows = load("dev")[0] + load("test")[0]
    cases = [dict(text=r["text"], state=RULES["states"][r["state"]], facts=r["model"]["facts"], draft=r["model"].get("draft") or "") for r in rows]
    cases += [dict(text="", state=dict(place=p, stopped_sec=s, collision=False), facts=None, draft="大约3分钟" * k)
              for p in ("lane", "rail", "transit", "curb") for s in (0, 10, 59, 60, 120, 300) for k in (0, 1, 30)]
    js = ("const t=require('./web/triage.js'),R=require('./config/rules.json'),c=JSON.parse(require('fs').readFileSync(0));"
          "console.log(JSON.stringify(c.map(x=>[t.decide(x.text,x.state,x.facts,R).level,t.checkReply(x.draft,R)])))")
    out = json.loads(subprocess.run(["node", "-e", js], input=json.dumps(cases), capture_output=True, text=True, encoding="utf-8", cwd=ROOT, check=True).stdout)
    assert out == [[decide(c["text"], c["state"], c["facts"])["level"], check_reply(c["draft"])] for c in cases]


@pytest.mark.skipif(not shutil.which("node"), reason="需要 node")
def test_page_blocks_sending_before_human_takes_over():
    js = ("const t=require('./web/triage.js'),R=require('./config/rules.json');const m=R.templates;"
          "console.log(JSON.stringify([t.canSend({level:1},m[1],R),t.canSend({level:2},m[2],R),t.canSend({level:1,human:true},m[1],R),t.canSend({level:4},m[4],R),t.canSend({level:4},'我们已报警',R)].map(x=>x.length)))")
    assert json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, cwd=ROOT, check=True).stdout) == [1, 1, 0, 0, 1]


@pytest.mark.skipif(not shutil.which("node"), reason="需要 node")
def test_urgent_level_cannot_be_lowered_before_human_takes_over():
    js = "const t=require('./web/triage.js');console.log(JSON.stringify([{level:1},{level:2},{level:2,human:true},{level:3}].map(t.canChangeLevel)))"
    assert json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, cwd=ROOT, check=True).stdout) == [False, False, True, True]
    assert "canChangeLevel(q)" in (ROOT / "web/template.html").read_text(encoding="utf-8")
