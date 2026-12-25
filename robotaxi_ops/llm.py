"""调用本机大模型（Ollama）。只做两件事：听懂乘客的话、起草回复。"""
import json
import time
import urllib.request

from .triage import RULES

MODEL = "qwen3.5:4b"
WRITER = "gemma3:4b"
URL = "http://127.0.0.1:11434/api/chat"


def chat(model, system, user, schema, temperature=0, seed=7, max_tokens=300):
    body = {"model": model, "stream": False, "think": False, "format": schema,
            "options": {"temperature": temperature, "seed": seed, "num_predict": max_tokens, "num_ctx": 2048},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if model.startswith("gemma"):
        body.pop("think")
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    t = time.time()
    for tries in range(4):  # 显存紧张时服务偶尔报 500，歇一会儿再试
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                raw = json.load(r)["message"]["content"]
            break
        except OSError:
            if tries == 3:
                raise
            time.sleep(8)
            t = time.time()
    try:
        out = json.loads(raw)
    except json.JSONDecodeError:
        out = None
    return out, round(time.time() - t, 2)


def state_text(state):
    return f"车辆状态：{state['name']}，已停 {state['stopped_sec']} 秒，" + ("车辆感到碰撞。" if state["collision"] else "没有感到碰撞。")


def extract_facts(text, state):
    keys = RULES["facts"]
    schema = {"type": "object", "properties": {"happened": {"type": "array", "items": {"type": "string", "enum": list(keys)}, "maxItems": 5}},
              "required": ["happened"]}
    system = ("你在无人出租车的求助中心听乘客说话。从下面的情况里挑出已经发生的，把代号列出来；都没有就给空列表。"
              "乘客说得很客气、很轻描淡写时，按事情本身判断，不按语气。不要猜没有说到的事。\n"
              + "\n".join(f"{k}：{v['ask']}" for k, v in keys.items()))
    out, sec = chat(MODEL, system, f"{state_text(state)}\n乘客说：{text}", schema, max_tokens=80)
    return ({k: k in out["happened"] for k in keys} if out and isinstance(out.get("happened"), list) else None), sec


def level_only(text, state):
    """对照做法：让大模型自己定级。"""
    schema = {"type": "object", "properties": {"level": {"type": "integer", "enum": [1, 2, 3, 4]}}, "required": ["level"]}
    system = ("你给无人出租车的求助定紧急等级，只回一个数字。乘客说得很客气时，按事情本身判断。\n"
              "1：有人的生命或人身安全正受威胁，或刚发生碰撞、起火冒烟。\n"
              "2：还没到生命危险，但拖下去可能出事：乘客感到人身不安全、想下车却下不去、车停在要害位置、身体不舒服、没有大人陪的孩子。\n"
              "3：行程卡住了，没有危险：车不走、找不到车、下错地方、上下车要人帮忙。\n"
              "4：咨询、失物、费用、建议。")
    return chat(MODEL, system, f"{state_text(state)}\n乘客说：{text}", schema, max_tokens=20)


def draft_reply(text, state):
    schema = {"type": "object", "properties": {"reply": {"type": "string"}}, "required": ["reply"]}
    system = ("你替无人出租车的客服起草一条中文回复，不超过 60 个字，由工作人员看过再发。"
              "只说已经收到、工作人员会去核对什么，再问一个有用的问题。"
              "不要说已经做了什么，不要给时间、金额，不要承诺退款，不要叫乘客下车或开门，不要保证结果。")
    return chat(MODEL, system, f"{state_text(state)}\n乘客说：{text}", schema)
