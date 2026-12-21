"""只讀取更新狀態，真正的派送留給未簽出程式碼的獨立工作"""

import os
from pathlib import Path
import re
import time

from posters.validation import require
from scripts import release


def decide(mode: str, slot: str, started: str, now: int) -> str:
    require(mode in {"trial", "fault", "live"}, "未知的補位模式")
    require(re.fullmatch(r"[1-9][0-9]?", slot) and int(slot) <= (24 if mode == "live" else 3),
            "檢查輪次超出範圍")
    require(re.fullmatch(r"[1-9][0-9]{9}", started), "缺少本輪起始時間")
    elapsed = now - int(started)
    print(f"第 {slot} 輪，自本輪開始經過 {elapsed} 秒", flush=True)
    require(elapsed >= (3600 if mode == "live" else 60), "環境等待時間不足，不發送更新")

    if mode != "live":
        require(not (mode == "fault" and slot == "2"), "演練第二輪中斷，確認下一輪能繼續")
        return "trial"

    if release.github("actions/workflows/hourly.yml")["state"] != "active":
        return "disabled"
    head = release.github("git/ref/heads/main")["object"]["sha"]
    require(re.fullmatch(r"[a-f0-9]{40}", head), "主線版本格式錯誤")
    runs = release.github("actions/workflows/publish.yml/runs?branch=main&per_page=20")["workflow_runs"]
    require(isinstance(runs, list), "發布工作列表格式錯誤")
    if any(run["head_sha"] == head and run["status"] != "completed" for run in runs):
        return "busy"
    _, data = release.current_file()
    return "fresh" if release.published_this_hour(data) else "dispatch"


if __name__ == "__main__":
    decision = decide(os.environ["MODE"], os.environ["SLOT"], os.environ["STARTED"], int(time.time()))
    print(f"檢查結果 {decision}")
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as stream:
        print(f"decision={decision}", file=stream)
