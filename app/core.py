"""宝箱カウンターの中身：数の保存、リプレイ読み取り、ショートカットキー、OBS表示"""
import ctypes
import datetime
import json
import os
import queue
import struct
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import i18n

IS_WINDOWS = sys.platform == "win32"
PORT = 8765
DATA_DIR = Path(os.environ.get("APPDATA", Path.home())) / "MyChestCounter"
DATA_FILE = DATA_DIR / "data.json"
# 配布版（exe）では exe のある場所、開発中はこのファイルのある場所
APP_DIR = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
DEMOS_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "FortniteGame" / "Saved" / "Demos"

ACTIONS = [
    ("self_plus", "自分 +1"),
    ("self_minus", "自分 -1"),
    ("team_plus", "味方 +1"),
    ("team_minus", "味方 -1"),
]

DEFAULTS = {
    # total = 確定した数 / pending = キーで足した仮の数（後でリプレイの数に置き換える）
    "self_total": 0, "team_total": 0, "self_pending": 0, "team_pending": 0,
    "include_team": True,
    "include_broken": True,
    "self_broken": 0, "team_broken": 0,  # リプレイで数えた「壊した分」
    "files": None,    # リプレイの状態 {ファイル名: "done"=集計済み "old"=過去分 "queued"=取り込み待ち "skip"=読めない形式}
    "sessions": [],   # 加算済みの試合（二重に数えないため）
    "keys": {  # vk = Windowsのキー番号, mod = Alt:1 Ctrl:2 Shift:4
        "self_plus": {"vk": 0x77, "mod": 0, "name": "F8"},
        "self_minus": {"vk": 0x76, "mod": 0, "name": "F7"},
        "team_plus": None,
        "team_minus": None,
    },
    "x": 40, "y": 40, "size": 32,
    "style": "plate",
    "theme": "light",
    "lang": None,  # None ならWindowsの表示言語に合わせる
    "today": {"date": "", "opened": 0, "broken": 0, "pending": 0},
}


class Store:
    def __init__(self, path):
        self.path = path
        self.data = json.loads(json.dumps(DEFAULTS))
        if path.exists():
            try:
                saved = json.loads(path.read_text(encoding="utf-8"))
                self.data["keys"].update(saved.pop("keys", {}))
                self.data.update(saved)
            except (ValueError, OSError):
                # 壊れたファイルは上書きせず、別名で残す
                path.replace(path.with_suffix(".broken.json"))

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def value(self, who):
        broken = self.data[who + "_broken"] if self.data["include_broken"] else 0
        return max(0, self.data[who + "_total"] + broken + self.data[who + "_pending"])

    def today_data(self):
        date = datetime.date.today().isoformat()
        if self.data["today"]["date"] != date:
            self.data["today"] = {"date": date, "opened": 0, "broken": 0, "pending": 0}
        return self.data["today"]

    def today(self):
        t = self.today_data()
        broken = t["broken"] if self.data["include_broken"] else 0
        return max(0, t["opened"] + broken + t["pending"])

    def shown(self):
        return self.value("self") + (self.value("team") if self.data["include_team"] else 0)

    def add(self, action):
        who, direction = action.split("_")
        if direction == "plus":
            step = 1
        elif self.value(who) > 0:
            step = -1
        else:
            return
        self.data[who + "_pending"] += step
        if who == "self":
            self.today_data()["pending"] += step
        self.save()

    def set_value(self, who, number):
        broken = self.data[who + "_broken"] if self.data["include_broken"] else 0
        if number < broken:
            self.data[who + "_broken"] = broken = number
        self.data[who + "_total"] = number - broken
        self.data[who + "_pending"] = 0
        self.save()

    def apply_match(self, name, result, replace_pending):
        """リプレイの結果を加算する。新しく終わった試合なら、キーで足した仮の数は捨てる"""
        self.data["files"][name] = "done"
        added = result["counts"] and result["session"] not in self.data["sessions"]
        if added:
            self.data["sessions"].append(result["session"])
            if replace_pending:  # 過去分の取り込みは「今日」に入れない
                today = self.today_data()
                today["opened"] += result["selfOpened"]
                today["broken"] += result["selfBroken"]
                today["pending"] = 0
            for who in ("self", "team"):
                self.data[who + "_total"] += result[who + "Opened"]
                self.data[who + "_broken"] += result[who + "Broken"]
                if replace_pending:
                    self.data[who + "_pending"] = 0
        self.save()
        return added


def replay_finished(path):
    """試合が終わって書き込みが完了したリプレイか（先頭の情報だけを見る）"""
    try:
        with open(path, "rb") as f:
            head = f.read(65536)
        magic, version = struct.unpack_from("<II", head, 0)
        if magic != 0x1CA2E27F:
            return False
        pos = 8
        if version >= 7:
            pos += 4 + 20 * struct.unpack_from("<I", head, pos)[0]
        pos += 12  # 長さ、バージョン番号
        length = struct.unpack_from("<i", head, pos)[0]
        pos += 4 + (length if length >= 0 else -2 * length)  # 名前
        live = struct.unpack_from("<I", head, pos)[0]
        pos += 4 + 8 + 4  # 記録中か、日時、圧縮の有無
        encrypted, size = struct.unpack_from("<II", head, pos)
        key = head[pos + 8:pos + 8 + size]
        return not live and (not encrypted or any(key))
    except (OSError, struct.error):
        return False


def helper_command():
    exe = APP_DIR / "helper" / "chestread.exe"
    if exe.exists():
        return [str(exe)]
    dll = APP_DIR / "helper" / "chestread.dll"
    return ["dotnet", str(dll)] if dll.exists() else None


class UnsupportedReplay(RuntimeError):
    """読み取り部品が対応していない圧縮方式。何度試しても読めない"""


def log_failure(name, error):
    """失敗の記録を追記する。大きくなりすぎたら古い方を捨てる"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    log = DATA_DIR / "error.log"
    old = log.read_text(encoding="utf-8", errors="replace")[-100_000:] if log.exists() else ""
    now = datetime.datetime.now().isoformat(sep=" ", timespec="seconds")
    log.write_text(f"{old}\n[{now}] {name}\n{str(error)[:2000]}\n", encoding="utf-8")


def read_replay(path):
    done = subprocess.run(helper_command() + [str(path)], capture_output=True, timeout=300,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode != 0:
        message = done.stderr.decode("utf-8", "replace")
        unsupported = "DecoderException" in message and "not supported" in message
        raise (UnsupportedReplay if unsupported else RuntimeError)(message[:2000])
    return json.loads(done.stdout.decode("utf-8-sig"))


class Watcher:
    """リプレイのフォルダを数秒ごとに見て、終わった試合を読み取る"""

    def __init__(self, store, folder, events):
        self.store, self.folder, self.events = store, folder, events
        self.busy = set()
        self.failed = {}
        self.wake = threading.Event()
        if store.data["files"] is None and folder.is_dir():
            # 初回：すでにある分は勝手に足さない
            store.data["files"] = {p.name: "old" for p in folder.glob("*.replay") if replay_finished(p)}
            store.save()

    def scan(self):
        if not self.folder.is_dir():
            self.events.put(("status", "リプレイのフォルダが見つからない"))
            return
        if self.store.data["files"] is None:
            self.store.data["files"] = {}
        if not helper_command():
            self.events.put(("status", "読み取り部品がない（インストールし直してね）"))
            return
        for path in sorted(self.folder.glob("*.replay")):
            known = self.store.data["files"].get(path.name)
            if known in ("done", "old", "skip") or path.name in self.busy or not replay_finished(path):
                continue
            stamp = path.stat().st_mtime
            if self.failed.get(path.name) == stamp:
                continue
            self.events.put(("status", "リプレイを読み取り中…"))
            try:
                result = read_replay(path)
            except UnsupportedReplay as error:
                log_failure(path.name, error)
                self.busy.add(path.name)
                self.events.put(("unsupported", path.name))
                continue
            except Exception as error:
                self.failed[path.name] = stamp
                log_failure(path.name, error)
                self.events.put(("failed", path.name))
                continue
            self.busy.add(path.name)
            self.events.put(("match", path.name, result, known != "queued"))

    def start(self):
        def loop():
            while True:
                try:
                    self.scan()
                except OSError as error:
                    self.events.put(("status", "フォルダを読めない：{error}", {"error": error}))
                self.wake.wait(5)
                self.wake.clear()
        threading.Thread(target=loop, daemon=True).start()


PAGE = """<!doctype html><meta charset="utf-8">
<style>
@font-face{font-family:num;src:url(/font/Anton-Regular.ttf)}
@font-face{font-family:jp;src:url(/font/DelaGothicOne-Regular.ttf)}
body{margin:0;background:transparent;color:#fff;font-family:jp,"Yu Gothic UI",Meiryo,sans-serif;font-weight:900}
#box{display:inline-flex;align-items:center;gap:14px;padding:6px 22px;margin:4px}
.o{text-shadow:-2px -2px 0 #111,2px -2px 0 #111,-2px 2px 0 #111,2px 2px 0 #111,0 5px 0 #111;transform:skewX(-7deg)}
#n{font:46px/1.25 num,Impact,sans-serif}
#label{font-size:17px}#sub{font-size:12px;display:none}
.plate{background:#171717;border-left:5px solid #e8b23a}
.text #n{font-size:68px}.text #label{font-size:22px}
#box.split{flex-direction:column;align-items:flex-start;gap:2px;background:#171717}
.split #label{display:none}.split #n{color:#ffd75e;order:-1}.split #sub{display:block}
</style>
<div id="box" class="plate"><span id="label" class="o"></span><span id="n" class="o">-</span><span id="sub" class="o"></span></div>
<script>
const $=id=>document.getElementById(id)
async function update(){
  try{const d=await(await fetch('/count',{cache:'no-store'})).json()
    $('box').className=d.style;$('n').textContent=d.count;$('label').textContent=d.label;$('sub').textContent=d.sub}
  catch(e){}
  setTimeout(update,300)
}
update()
</script>"""


def start_server(store, port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            fonts = {f"/font/{n}": APP_DIR / "fonts" / n for n in ("Anton-Regular.ttf", "DelaGothicOne-Regular.ttf")}
            if self.path in fonts and fonts[self.path].is_file():
                body, kind = fonts[self.path].read_bytes(), "font/ttf"
            elif self.path == "/count":
                mine, team = store.value("self"), store.value("team")
                body, kind = json.dumps({"count": store.shown(), "self": mine, "team": team, "style": store.data["style"],
                                         "label": i18n.t("宝箱"), "sub": i18n.t("自分 {a} ／ 味方 {b}", a=mine, b=team)}), "application/json"
            elif self.path == "/":
                body, kind = PAGE, "text/html; charset=utf-8"
            else:
                self.send_error(404)
                return
            raw = body if isinstance(body, bytes) else body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *args):
            pass

    class Server(ThreadingHTTPServer):
        allow_reuse_address = not IS_WINDOWS  # Windowsでは二重起動を検出したい

    server = Server(("127.0.0.1", port), Handler)  # このPC内からしか見えない
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class Hotkeys:
    """Windows標準のホットキー登録（RegisterHotKey）を別の流れで待ち受ける"""

    def __init__(self, events):
        self.events = events
        self.thread = None
        self.thread_id = None

    def start(self, keys):
        self.stop()
        if not IS_WINDOWS:
            return []
        ready, failed = threading.Event(), []

        def run():
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            msg = wintypes.MSG()
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
            self.thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
            ids = {}
            for number, (action, label) in enumerate(ACTIONS, 1):
                key = keys.get(action)
                if not key:
                    continue
                # 0x4000 = 押しっぱなしで連続加算しない
                if user32.RegisterHotKey(None, number, key["mod"] | 0x4000, key["vk"]):
                    ids[number] = action
                else:
                    failed.append(f"{i18n.t(label)}（{key['name']}）")
            ready.set()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312 and msg.wParam in ids:  # WM_HOTKEY
                    self.events.put(ids[msg.wParam])
            for number in ids:
                user32.UnregisterHotKey(None, number)

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        ready.wait(2)
        return failed

    def stop(self):
        if self.thread and self.thread.is_alive():
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)  # WM_QUIT
            self.thread.join(2)
        self.thread = None
