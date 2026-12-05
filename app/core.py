"""宝箱カウンターの中身：数の保存、リプレイ読み取り、ショートカットキー、OBS表示"""
import copy
import datetime
import json
import os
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

DEFAULTS = {
    "self_total": 0, "team_total": 0,  # 開けた数（手で直した分を含む）
    "include_team": True,
    "include_broken": True,
    "self_broken": 0, "team_broken": 0,  # リプレイで数えた「壊した分」
    "files": None,    # リプレイの状態 {ファイル名: "done"=集計済み "old"=過去分 "queued"=取り込み待ち "skip"=読めない形式}
    "sessions": [],   # 加算済みの試合（二重に数えないため）
    "x": 40, "y": 40, "size": 32,
    "overlay": True,  # 小窓を出すか。オフでも集計とOBS用の表示は動く
    "locked": True,   # 小窓を固定して、クリックを下の画面に通す
    "corner": None,   # 四隅に寄せたとき "tl" "tr" "bl" "br"。掴んで動かすと None
    "style": "plate",
    "goal": 0,        # 目標の数（0 は未設定）
    "pace": 60, "minutes": 60, "boost": 1.0,  # 抽選の試算に入れた値
    "theme": "light",
    "lang": None,  # None ならWindowsの表示言語に合わせる
    "today": {"date": "", "opened": 0, "broken": 0},
    "matches": [],  # 試合ごとの記録（新しい順とは限らない）
    "seen_version": None,  # 更新のお知らせを最後に見た版。None は記録がない古い版から
}
HISTORY_LIMIT = 500
# バックアップに入れて、読み込むときに戻す項目。小窓の位置のようにPCごとに違うものは入れない
BACKUP_KEYS = ("self_total", "team_total", "self_broken", "team_broken", "include_team", "include_broken",
               "files", "sessions", "today", "matches", "size", "style", "goal", "theme", "lang")
MATCH_KEYS = ("self_opened", "self_broken", "team_opened", "team_broken")


class Store:
    def __init__(self, path):
        self.path = path
        self.fresh = not path.exists()  # 初めて起動した（更新ではない）
        self.data = json.loads(json.dumps(DEFAULTS))
        if path.exists():
            try:
                saved = json.loads(path.read_text(encoding="utf-8"))
                self.data.update(saved)
            except (ValueError, OSError):
                # 壊れたファイルは上書きせず、別名で残す
                path.replace(path.with_suffix(".broken.json"))
        self.drop_manual_data()

    def drop_manual_data(self):
        """手動カウントがあった版の記録を引き継ぐ。足してあった分は、消えない数にする"""
        self.data.pop("keys", None)
        for who in ("self", "team"):
            self.data[who + "_total"] += self.data.pop(who + "_pending", 0)
        today = self.data["today"]
        today["opened"] += today.pop("pending", 0)

    def goal_progress(self):
        """(目標, 達成率%, 小窓に出す説明, 達成率の表示)。目標がなければ達成率は0"""
        goal, count = self.data["goal"], self.shown()
        if goal <= 0:
            return 0, 0, i18n.t("目標が未設定"), ""
        percent = count * 100 // goal  # 切り捨て。届く前に100%と出さない
        note = i18n.t("目標達成") if count >= goal else i18n.t("あと {n}", n=goal - count)
        return goal, min(100, percent), note, f"{percent}%"

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def value(self, who):
        broken = self.data[who + "_broken"] if self.data["include_broken"] else 0
        return max(0, self.data[who + "_total"] + broken)

    def today_data(self):
        date = datetime.date.today().isoformat()
        if self.data["today"]["date"] != date:
            self.data["today"] = {"date": date, "opened": 0, "broken": 0}
        return self.data["today"]

    def today(self):
        t = self.today_data()
        broken = t["broken"] if self.data["include_broken"] else 0
        return max(0, t["opened"] + broken)

    def shown(self):
        return self.value("self") + (self.value("team") if self.data["include_team"] else 0)

    def set_value(self, who, number):
        broken = self.data[who + "_broken"] if self.data["include_broken"] else 0
        if number < broken:
            self.data[who + "_broken"] = broken = number
        self.data[who + "_total"] = number - broken
        self.save()

    def match_added(self, match):
        """その試合で累計がいくつ増えるか（いまの「数え方」の設定で）"""
        who = ("self", "team") if self.data["include_team"] else ("self",)
        kinds = ("opened", "broken") if self.data["include_broken"] else ("opened",)
        return sum(match[f"{w}_{k}"] for w in who for k in kinds)

    def recent_matches(self, count):
        return sorted(self.data["matches"], key=lambda m: m["at"], reverse=True)[:count]

    def shown_with(self, data):
        """data を読み込んだら累計がいくつになるか"""
        other = copy.copy(self)
        other.data = {**self.data, **data}
        return other.shown()

    def export_backup(self, path):
        content = {"app": "ChestCounter", "backup": 1,
                   "saved": datetime.datetime.now().isoformat(sep=" ", timespec="minutes"),
                   "data": {key: self.data[key] for key in BACKUP_KEYS}}
        Path(path).write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")

    def read_backup(self, path):
        """バックアップを読んで、(保存した日時, 戻す内容) を返す。おかしなファイルは ValueError"""
        try:
            if Path(path).stat().st_size > 20_000_000:
                raise ValueError("too large")
            content = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            if content["app"] != "ChestCounter" or content["backup"] != 1:
                raise ValueError("not a backup")
            data = {key: content["data"][key] for key in BACKUP_KEYS if key in content["data"]}
            count = lambda v: type(v) is int and v >= 0
            ok = all(count(data[k]) for k in ("self_total", "team_total", "self_broken", "team_broken"))
            for key, value in data.items():
                default = DEFAULTS[key]
                if key in ("files", "lang"):
                    ok &= value is None or isinstance(value, dict if key == "files" else str)
                else:
                    ok &= type(value) is type(default)
            ok &= all(isinstance(s, str) for s in data.get("sessions", []))
            ok &= all(v in ("done", "old", "queued", "skip") for v in (data.get("files") or {}).values())
            ok &= all(isinstance(m["at"], str) and all(count(m[k]) for k in MATCH_KEYS) for m in data.get("matches", []))
            today = data.get("today", DEFAULTS["today"])
            ok &= isinstance(today["date"], str) and count(today["opened"]) and count(today["broken"])
            ok &= data.get("style", "plate") in ("plate", "text", "split", "goal")
            ok &= data.get("theme", "light") in ("light", "dark") and data.get("lang") in (None, "ja", "en")
            ok &= 18 <= data.get("size", 32) <= 72 and data.get("goal", 0) >= 0
            if not ok:
                raise ValueError("broken backup")
            return str(content.get("saved", "")), data
        except (KeyError, TypeError, AttributeError, OSError, UnicodeError) as error:
            raise ValueError(str(error)) from error

    def restore(self, data, replays):
        """バックアップの内容に置き換える。replays は今フォルダにある終わった試合のファイル名。
        直前の状態は別のファイルに残す"""
        self.export_backup(self.path.with_name("before-restore.json"))
        current = self.data["files"] or {}
        restored = json.loads(json.dumps({**{k: DEFAULTS[k] for k in BACKUP_KEYS}, **data}))
        files = restored["files"] or {}
        # バックアップが知らない試合は、勝手に足さずに「過去分」にする（ボタンで数えられる）
        for name in set(current) | set(replays):
            files.setdefault(name, "old")
        restored["files"] = files
        self.data.update(restored)
        self.save()

    def apply_match(self, name, result, is_new, when=None):
        """リプレイの結果を加算する。同じ試合は二度足さない"""
        self.data["files"][name] = "done"
        added = result["counts"] and result["session"] not in self.data["sessions"]
        if added:
            self.data["sessions"].append(result["session"])
            at = datetime.datetime.fromtimestamp(when) if when else datetime.datetime.now()
            match = {"at": at.isoformat(sep=" ", timespec="seconds"), "past": not is_new}
            match.update({f"{w}_{k.lower()}": result[w + k] for w in ("self", "team") for k in ("Opened", "Broken")})
            self.data["matches"] = (self.data["matches"] + [match])[-HISTORY_LIMIT:]
            if is_new:  # 過去分の取り込みは「今日」に入れない
                today = self.today_data()
                today["opened"] += result["selfOpened"]
                today["broken"] += result["selfBroken"]
            for who in ("self", "team"):
                self.data[who + "_total"] += result[who + "Opened"]
                self.data[who + "_broken"] += result[who + "Broken"]
        self.save()
        return added


def replay_state(path):
    """"finished"=書き込み完了、"live"=記録中の印がある、None=それ以外（先頭の情報だけを見る）"""
    try:
        with open(path, "rb") as f:
            head = f.read(65536)
        magic, version = struct.unpack_from("<II", head, 0)
        if magic != 0x1CA2E27F:
            return None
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
        if live:
            return "live"
        return "finished" if not encrypted or any(key) else None
    except (OSError, struct.error):
        return None


def replay_finished(path):
    """試合が終わって書き込みが完了したリプレイか"""
    return replay_state(path) == "finished"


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


LIVE_TIMEOUT = 90  # 秒。記録中のリプレイは20秒ほどの区切りで書き足される


class Watcher:
    """リプレイのフォルダを数秒ごとに見て、終わった試合を読み取る"""

    def __init__(self, store, folder, events):
        self.store, self.folder, self.events = store, folder, events
        self.busy = set()
        self.failed = {}
        self.writes = {}  # 記録中のリプレイ {ファイル名: (大きさ, 最後に増えた時刻)}
        self.playing = False
        self.wake = threading.Event()
        if store.data["files"] is None and folder.is_dir():
            # 初回：すでにある分は勝手に足さない
            store.data["files"] = {p.name: "old" for p in folder.glob("*.replay") if replay_finished(p)}
            store.save()

    def detect_match(self, paths, now=None):
        """記録中の印があって、最近も書き足されているリプレイがあれば試合中"""
        now = time.time() if now is None else now
        writes = {}
        for path in paths:
            if self.store.data["files"].get(path.name) in ("done", "old", "skip") or replay_state(path) != "live":
                continue
            try:
                info = path.stat()
            except OSError:
                continue
            size, changed = self.writes.get(path.name, (info.st_size, info.st_mtime))
            if info.st_size != size:
                size, changed = info.st_size, now
            writes[path.name] = (size, max(changed, info.st_mtime))
        self.writes = writes
        # ゲームが落ちると記録中の印が残るので、書き足しが止まったら試合中とみなさない
        playing = any(now - changed < LIVE_TIMEOUT for _, changed in writes.values())
        if playing != self.playing:
            self.playing = playing
            self.events.put(("playing", playing))

    def scan(self):
        if not self.folder.is_dir():
            self.events.put(("status", "リプレイのフォルダが見つからない"))
            return
        if self.store.data["files"] is None:
            self.store.data["files"] = {}
        if not helper_command():
            self.events.put(("status", "読み取り部品がない（インストールし直してね）"))
            return
        paths = sorted(self.folder.glob("*.replay"))
        self.detect_match(paths)
        for path in paths:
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
#of,#meter,#foot{display:none}
#box.goal{flex-direction:column;align-items:stretch;gap:6px;background:#171717;min-width:220px;padding:6px 18px 10px}
#head{display:contents}.goal #head{display:flex;align-items:baseline;gap:10px}
.goal #n{font-size:40px}.goal #of{display:inline;font:22px num,Impact,sans-serif;color:#cfcfcf}
.goal #meter{display:block;height:10px;background:#3a3a3a}#fill{height:100%;width:0;background:#e8b23a}#pct{color:#ffd75e}
.goal #foot{display:flex;align-items:baseline;justify-content:space-between;gap:16px;font-size:12px}
</style>
<div id="box" class="plate"><div id="head"><span id="label" class="o"></span><span id="n" class="o">-</span><span id="of" class="o"></span></div><span id="sub" class="o"></span><div id="meter"><div id="fill"></div></div><div id="foot"><span id="note" class="o"></span><span id="pct" class="o"></span></div></div>
<script>
const $=id=>document.getElementById(id)
async function update(){
  try{const d=await(await fetch('/count',{cache:'no-store'})).json()
    $('box').className=d.style;$('n').textContent=d.count;$('label').textContent=d.label;$('sub').textContent=d.sub
    $('of').textContent=d.goal?'/ '+d.goal:'';$('fill').style.width=d.filled+'%';$('note').textContent=d.note;$('pct').textContent=d.percent}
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
                goal, filled, note, percent = store.goal_progress()
                body, kind = json.dumps({"count": store.shown(), "self": mine, "team": team, "style": store.data["style"],
                                         "label": i18n.t("宝箱"), "sub": i18n.t("自分 {a} ／ 味方 {b}", a=mine, b=team),
                                         "goal": goal, "filled": filled, "note": note, "percent": percent}), "application/json"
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
