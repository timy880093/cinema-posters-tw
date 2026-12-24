"""依序取得前版、核對寫入版本、組合靜態站，最後驗證公開資料"""

import argparse
import base64
import gzip
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import time

from posters.__main__ import read_snapshot, read_verified, unique_object
from posters.pipeline import utc_now
from posters.registry import SOURCES
from posters.validation import MAX_BYTES, require, validate_snapshot


ASSETS = ("index.html", "styles.css", "ticket.svg", "app.js")
DATA = Path("incoming/data.json")


def github(path, payload=None):
    conn = http.client.HTTPSConnection("api.github.com", timeout=20)
    try:
        headers = {
            "Authorization": "Bearer " + os.environ["GH_TOKEN"],
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "cinema-posters-tw-release",
        }
        conn.request(
            "PUT" if payload else "GET", f"/repos/{os.environ['GITHUB_REPOSITORY']}/{path}",
            json.dumps(payload).encode() if payload else None, headers,
        )
        with conn.getresponse() as res:
            require(res.status == 200, f"GitHub 回應 {res.status}，此次發布停止")
            return json.load(res)
    finally:
        conn.close()


def check_main():
    require(os.environ["GITHUB_REF"] == "refs/heads/main", "只允許從主線發布")
    current = github("git/ref/heads/main")["object"]["sha"]
    require(os.environ["GITHUB_SHA"] == current, "主線已更新，不發布舊版")


def current_file():
    obj = github("contents/data.json?ref=snapshots")
    require(obj["type"] == "file" and obj["encoding"] == "base64", "資料分支內容不符")
    require(re.fullmatch("[0-9a-f]{40}", obj["sha"]), "檔案版本不符")
    data = base64.b64decode(obj["content"].replace("\n", ""), validate=True)
    require(len(data) <= MAX_BYTES, "前版過大")
    return obj["sha"], data


def output(**values):
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as stream:
        for key, value in values.items():
            require(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value), "輸出版本格式錯誤")
            print(f"{key}={value}", file=stream)


def published_this_hour(data: bytes) -> bool:
    require(len(data) <= MAX_BYTES, "前版過大")
    snapshot = json.loads(data.decode("utf-8"), object_pairs_hook=unique_object)
    validate_snapshot(snapshot, allow_original=True)
    generated = snapshot["generatedAt"]
    now = utc_now()
    require(generated <= now, "快照時間晚於現在")
    # 台灣和 UTC 的整點相同，使用已驗證的 UTC 年月日時即可分辨跨日與跨小時
    if generated[:13] != now[:13] or len(snapshot["sources"]) != len(SOURCES):
        return False
    _, removed = read_verified()
    if any(e["id"] in removed for e in snapshot["events"]):
        return False
    try:
        published = public_data(hashlib.sha256(data).hexdigest())
    except (OSError, http.client.HTTPException):
        return False
    return published == data and generated[:13] == utc_now()[:13]


def previous():
    only_if_due = os.environ.get("GITHUB_EVENT_NAME") == "schedule" or os.environ.get("ONLY_IF_DUE") == "true"
    require(not (only_if_due and os.environ.get("REPUBLISH") == "true"), "不可同時指定只重發與按時更新")
    check_main()
    blob, data = current_file()
    path = Path("previous/data.json")
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)
    if only_if_due:
        if published_this_hour(data):
            print("本小時資料已上線，略過擷取、寫入與部署")
            with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as stream:
                print("skip=true", file=stream)
            return
    else:
        read_snapshot(path, allow_original=True)
    output(blob=blob)


def stage(data):
    target = Path("dist")
    target.mkdir(exist_ok=True)
    require(not target.is_symlink(), "拒絕連結目錄")
    require({p.name for p in target.iterdir()} <= set(ASSETS) | {"data.json"}, "發布目錄有額外檔案")
    for name in ASSETS:
        src = Path("site", name)
        require(src.is_file() and not src.is_symlink(), "網站檔案不存在或是連結")
        require(not (target / name).is_symlink(), "拒絕輸出至連結")
        shutil.copyfile(src, target / name)
    require(not (target / "data.json").is_symlink(), "拒絕輸出至連結")
    (target / "data.json").write_bytes(data)
    index = target / "index.html"
    html = index.read_text(encoding="utf-8")
    for name in ("app.js", "styles.css", "ticket.svg"):
        version = hashlib.sha256((target / name).read_bytes()).hexdigest()[:12]
        html = html.replace(f'"./{name}"', f'"./{name}?v={version}"')
    index.write_text(html, encoding="utf-8")
    size = sum(len(gzip.compress(p.read_bytes(), compresslevel=6)) for p in target.iterdir())
    print(f"發布核心檔案 gzip 合計 {size} bytes")
    require(size <= 100 * 1024, "超過核心流量預算，請縮小歷史資料或拆分載入")


def write():
    check_main()
    blob, before = current_file()
    old = json.loads(before.decode("utf-8"), object_pairs_hook=unique_object)
    validate_snapshot(old, allow_original=True)
    require(DATA.is_file() and not DATA.is_symlink(), "不接受非一般檔案")
    republish = os.environ.get("REPUBLISH") == "true"
    latest = read_snapshot(DATA, allow_original=republish)
    manual, removed = read_verified()
    require(not any(e["id"] in removed for e in latest["events"]), "新快照含下架項目")
    content = DATA.read_bytes()
    if republish or blob != os.environ["PREVIOUS_BLOB"]:
        # 寫入後若上傳或部署失敗，只有與已存版本完全相同的成品可以重送
        require(content == before, "前版已變動或重發內容不符，不覆蓋其他更新")
        stage(content)
        check_main()
        output(blob=blob, digest=hashlib.sha256(content).hexdigest())
        return
    require(latest["generatedAt"] > old["generatedAt"], "快照時間未前進")
    if all(row["status"] in ("error", "stopped") for row in latest["sources"]):
        retained = [e for e in old["events"] if e["id"] not in removed]
        require(len(retained) < len(old["events"]) and latest["events"] == retained, "全敗僅允許下架")
    else:
        require(all(e in manual for e in latest["events"] if e["origin"] == "verified"), "未核對的人工項目")
    stage(content)
    check_main()
    saved = github("contents/data.json", {
        "branch": "snapshots", "sha": blob,
        "message": "更新影城資訊 " + latest["generatedAt"],
        "content": base64.b64encode(content).decode("ascii"),
    })
    output(blob=saved["content"]["sha"], digest=hashlib.sha256(content).hexdigest())


def guard():
    check_main()
    blob, _ = current_file()
    require(blob == os.environ["PUBLISHED_BLOB"], "快照已被後續更新取代")


def public_data(digest=None):
    owner, name = os.environ["GITHUB_REPOSITORY"].split("/")
    conn = http.client.HTTPSConnection(owner.lower() + ".github.io", timeout=10)
    try:
        conn.request("GET", f"/{name}/data.json?rev={digest or os.environ['DIGEST']}")
        with conn.getresponse() as res:
            if res.status != 200:
                raise OSError(f"公開資料尚未就緒，HTTP {res.status}")
            return res.read(MAX_BYTES + 1)
    finally:
        conn.close()


def online(attempts=15):
    for index in range(attempts):
        try:
            actual = hashlib.sha256(public_data()).hexdigest()
            if actual == os.environ["DIGEST"]:
                print(f"線上資料與寫入版本相符 {actual}")
                return
        except (OSError, http.client.HTTPException):
            pass
        if index + 1 < attempts:
            time.sleep(8)
    raise ValueError("公開站未在期限內提供本次快照")


if __name__ == "__main__":
    operations = {"previous": previous, "write": write, "guard": guard, "online": online}
    parser = argparse.ArgumentParser(description="海報場發布驗證")
    parser.add_argument("step", choices=operations)
    operations[parser.parse_args().step]()
