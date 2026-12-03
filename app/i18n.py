"""表示する言葉の切り替え。日本語の文をそのまま鍵にする"""
import ctypes
import locale
import sys

LANG = "ja"

EN = {
    '導入前の分などは、ここで合計を入力。直した数に、次の試合の分が足される。': 'Enter a total here to include chests from before you installed. Later matches are added to it.',
    '宝箱カウンター': 'Chest Counter',
    '宝箱': 'Chests',
    '閉じる': 'Close',
    '最小化': 'Minimize',
    '最大化': 'Maximize',
    'カウンター': 'Counter',
    '設定': 'Settings',
    '累計': 'Total',
    '自分の数を直す': 'Edit my count',
    '味方の数を直す': 'Edit team count',
    '自分 {a}\u3000味方 {b}\u3000今日（自分） {c}': 'Me {a}   Team {b}   Today (me) {c}',
    '自分 {a} ／ 味方 {b}': 'Me {a} / Team {b}',
    'リプレイ自動集計': 'Automatic replay counting',
    '試合が終わるのを待ってる': 'Waiting for a match to finish',
    '一度数えた試合は、もう一度足されないよ。': 'A match that was already counted is never added again.',
    '失敗の記録を開く': 'Open error log',
    '失敗の記録': 'Error log',
    '記録の場所：\n{path}': 'Log location:\n{path}',
    '過去のリプレイを取り込み中（残り{n}件）': 'Importing past replays ({n} left)',
    '残っている過去のリプレイも数える（{n}件）': 'Count remaining past replays ({n})',
    '集計中（数は試合が終わると増える）': 'Tracking this match (the count updates when it ends)',
    '試合ごとの記録': 'Match history',
    '次の試合から、ここに増えた数が残る。': 'From your next match, the amount added will be listed here.',
    '自分 開{a}・壊{b}　味方 開{c}・壊{d}': 'Me {a} opened, {b} destroyed / Team {c} opened, {d} destroyed',
    '（過去分）': ' (past replay)',
    '記録のバックアップ': 'Backup',
    '数と試合の記録、見た目の設定をファイルに保存する。PCを替えるときや、念のために。': 'Saves counts, match history and appearance settings to a file.',
    'ファイルに保存': 'Save to file',
    'ファイルから戻す': 'Restore from file',
    '宝箱カウンター-バックアップ': 'ChestCounter-backup',
    '保存できなかった': 'Could not save',
    '保存した：{path}': 'Saved: {path}',
    '読み込めなかった': 'Could not load',
    '宝箱カウンターのバックアップではないか、壊れている。': 'This is not a Chest Counter backup, or it is damaged.',
    '{saved} のバックアップに戻す？\n今の累計 {now} → {then}': 'Restore the backup from {saved}?\nTotal now {now} → {then}',
    '戻した。直前の状態は before-restore.json に残してある。': 'Restored. The previous state was kept in before-restore.json.',
    '数えていない過去のリプレイはない': 'No uncounted past replays',
    '対応していない形式で読めないリプレイを{n}件飛ばした。': 'Skipped replays in an unsupported format: {n}',
    '{n}件は読み取りに失敗した。次に起動したとき、もう一度試すよ。': 'Replays that failed to read: {n}. They will be retried next launch.',
    '過去のリプレイ': 'Past replays',
    '{n}件を数えて今の数に足す？\n手で入力した数に含まれる試合があると二重になるので注意。': 'Count {n} replays and add them to the total?\nMatches already included in a number you typed in will be counted twice.',
    'はい': 'Yes',
    'いいえ': 'No',
    '決定': 'OK',
    'キャンセル': 'Cancel',
    '数え方': 'Counting',
    '味方の分を累計に含める': 'Include teammates in the total',
    '壊した宝箱も数える（リプレイ集計分）': 'Count destroyed chests (replays)',
    'オン': 'On',
    'オフ': 'Off',
    'オーバーレイ': 'Overlay',
    'プレート': 'Plate',
    '文字だけ': 'Text only',
    '内訳': 'Breakdown',
    '目標バー': 'Goal bar',
    '目標を入力': 'Set goal',
    '目標の数：{n}': 'Goal: {n}',
    '目標の数：未設定': 'Goal: not set',
    '目標の数（0で未設定）': 'Goal (0 to clear)',
    '目標が未設定': 'No goal set',
    '目標達成': 'Goal reached',
    'あと {n}': '{n} to go',
    '大きさ': 'Size',
    '位置を固定する': 'Lock position',
    '固定中はマウスに反応せず、クリックはゲームに届く。掴んで動かすときはオフ。': 'While locked it ignores the mouse and clicks reach the game. Turn off to drag it.',
    '四隅に寄せる': 'Snap to corner',
    '左上': 'Top left',
    '右上': 'Top right',
    '左下': 'Bottom left',
    '右下': 'Bottom right',
    'OBSのブラウザソースに貼るURL': 'URL for an OBS browser source',
    'コピー': 'Copy',
    '表示と起動': 'Appearance and startup',
    'テーマ': 'Theme',
    'ライト': 'Light',
    'ダーク': 'Dark',
    '言語': 'Language',
    'PC起動時に自動で起動する': 'Start when the PC starts',
    'インストールした版でだけ使える。': 'Only available in the installed version.',
    '自動起動を変更できなかった': 'Could not change the startup setting',
    'アプリの更新': 'App update',
    '今のバージョン {v}': 'Current version {v}',
    '更新を確認': 'Check for updates',
    '非公式ツール。Epic Games とは関係ありません。': 'Unofficial tool. Not affiliated with Epic Games.',
    '数を直す': 'Edit count',
    '正しい数を入力': 'Enter the correct number',
    '確認中…': 'Checking…',
    '今のバージョン {v}（最新だよ）': 'Current version {v} (up to date)',
    '確認できなかった。ネットの接続を見てから、もう一度押してね。': 'Could not check. Check your connection and try again.',
    '更新': 'Update',
    '{new} に更新中': 'Updating to {new}',
    'ダウンロード中…': 'Downloading…',
    'ダウンロード中… {p}%': 'Downloading… {p}%',
    'インストーラーを起動するよ。いったん閉じて、終わると自動で開き直す。': 'Starting the installer. The app will close and reopen when it finishes.',
    '新しい版 {new} があるよ。今すぐ更新する？': 'Version {new} is available. Update now?',
    '更新ファイルをダウンロード中…': 'Downloading the update…',
    '新しい版 {new} があるよ（今のバージョン {v}）': 'Version {new} is available (current {v})',
    '更新できなかった': 'Update failed',
    '対応していない形式のリプレイを1件飛ばした': 'Skipped one replay in an unsupported format',
    '読み取りに失敗した（下の記録を確認）': 'Failed to read a replay (see the log below)',
    '反映した：自分 開けた{a}・壊した{b}、味方 開けた{c}・壊した{d}': 'Added: me {a} opened, {b} destroyed / team {c} opened, {d} destroyed',
    '対象外のモードか、加算済みの試合だった': 'Unsupported mode, or this match was already counted',
    'リプレイのフォルダが見つからない': 'Replay folder not found',
    '読み取り部品がない（インストールし直してね）': 'The replay reader is missing (please reinstall)',
    'リプレイを読み取り中…': 'Reading a replay…',
    'フォルダを読めない：{error}': 'Cannot read the folder: {error}',
    '起動できない': 'Cannot start',
    'もう起動してるか、他のソフトが同じ番号を使ってるみたい。\n古い版を閉じてから開き直してね。': 'The app may already be running, or another app is using the same port.\nClose the old one and try again.',
}


def system_language():
    """Windowsの表示言語が日本語なら ja、それ以外は en"""
    if sys.platform == "win32":
        return "ja" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x11 else "en"
    return "ja" if (locale.getlocale()[0] or "ja").startswith("ja") else "en"


def use(lang):
    global LANG
    LANG = lang if lang in ("ja", "en") else system_language()


def t(text, **values):
    if LANG == "en":
        text = EN.get(text, text)
    return text.format(**values) if values else text
