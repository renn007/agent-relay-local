"""Run a synthetic handoff in fresh processes. No model, key or real workspace."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile

RELAY = Path(__file__).resolve().with_name("relay.py")


def call(root, *args, body=None, expected=0):
    p = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(RELAY),
                        "--root", str(root), *args], capture_output=True,
                       input=json.dumps(body, ensure_ascii=False).encode() if body else b"")
    if p.returncode != expected:
        raise RuntimeError("Unexpected result: " + p.stderr.decode("utf-8", "replace"))
    return json.loads(p.stdout) if p.returncode == 0 else p.stderr.decode()


def demo(root, zh):
    def say(en, cn):
        print(cn if zh else en, flush=True)

    def require(ok):
        if not ok:
            raise RuntimeError("Demo assertion failed.")

    print("\n  AGENT RELAY   /   01 → 02\n")
    say("  Lantern exhibition · scripted, offline, temporary files",
        "  灯塔展接待单  ·  本机脚本演示，临时文件，不调用模型\n")
    source = root / "S7.csv"
    work = root / "sheet.md"
    source.write_text("hall,seats,bookings,open\nNorth,36,43,1\nEast,52,39,1\nWest,20,19,0\n", encoding="utf-8")
    start = "# Lantern exhibition\nNorth: 36\n"
    work.write_text(start, encoding="utf-8")
    (root / "S3.csv").write_text("hall,seats,bookings,open\nNorth,90,90,1\n", encoding="utf-8")
    a = call(root, "init", body={
        "goal": "Complete the guest list", "source": "S7.csv", "work": "sheet.md",
        "done": "North checked: 36", "next": "Count open halls. Keep the lower of bookings and seats.",
        "limits": "No sending or publishing.", "options": ["棉布袋", "青瓷风铃", "藤编篮"]})
    require(a["verified"])
    say("  01  A saved North: 36. Three souvenir options.", "  01  A 写完北厅 36 人，留下三款纪念品备选。")
    b = call(root, "resume", "--json")
    item = call(root, "resume", "--item", "2")
    require(a["revision"] == b["revision"] == item["revision"])
    require(b["source"] == "S7.csv" and item["value"] == "青瓷风铃")
    say("  02  B matched S7, not S3. Option 2: celadon wind chime.",
        "  02  B 读到 S7，没用旧表 S3。第二个备选是青瓷风铃。")
    with (root / b["source"]).open(encoding="utf-8") as f:
        counts = {r["hall"]: min(int(r["seats"]), int(r["bookings"]))
                  for r in csv.DictReader(f) if r["open"] == "1"}
    total = sum(counts.values())
    require(counts == {"North": 36, "East": 39} and total == 75)
    with (root / b["work"]).open("a", encoding="utf-8") as f:
        f.write(f"East: {counts['East']}\nTotal: {total}\n")
    done = call(root, "save", "--expect", b["revision"],
                body={"done": f"North and East: {total}. West closed.", "next": "Review locally."})
    require(done["verified"] and done["generation"] == 2)
    say("  03  B appended East: 39. West closed. Total: 75.",
        "  03  B 补上东厅 39 人，西厅关闭不计入。合计 75 人。")
    rejected = call(root, "save", "--expect", a["revision"],
                    body={"done": "Stale total", "next": "Review"}, expected=3)
    current = call(root, "resume", "--json")
    require("Stale revision" in rejected and current["revision"] == done["revision"])
    require(work.read_text(encoding="utf-8") == start + "East: 39\nTotal: 75\n")
    say("  04  A tried to overwrite #2 with #1. Blocked. B's result survived.",
        "  04  A 试图用第 1 版覆盖第 2 版，写入被拒。回读仍是 75 人。")
    source.write_text("Changed outside Relay\n", encoding="utf-8")
    require("source_sha256" in call(root, "resume", expected=3))
    say("  05  Source edited externally. Resume stopped for review.\n\n  PASS",
        "  05  原始表格被改动，再次接手时工具要求先核对。\n\n  全部通过  ·  原稿保留，旧进度未覆盖新进度。")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--zh", action="store_true")
    args = cli.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        demo(Path(temp).resolve(), args.zh)
