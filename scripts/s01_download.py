"""下载官方原始表（约 0.4 GB），按 SHA-256 核对。原始表不进仓。

用法：python scripts/s01_download.py        下载缺的并核对
"""
import hashlib
import json
import pathlib
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
LIST = ROOT / "config/raw_files.json"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def main():
    c = json.loads(LIST.read_text(encoding="utf-8"))
    for f in c["files"]:
        p = RAW / f["save_as"]
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            req = urllib.request.Request(c["base"] + urllib.parse.quote(f["remote"], safe="()/-._"), headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=300) as r, open(p, "wb") as o:
                while b := r.read(1 << 20):
                    o.write(b)
        got = sha(p)
        print("ok " if got == f["sha256"] else "变了，请核对 ", f["save_as"])
        if got != f["sha256"]:
            raise SystemExit("官网文件和写说明时不一样，数字可能会变")


if __name__ == "__main__":
    main()
