"""更新したあとに最初に出すお知らせ。新しい版を上に足していく"""

NOTES = (
    ("0.9.0", {
        "追加": [
            "小窓（オーバーレイ）を完全に隠せるようにした。設定の「オーバーレイ」にある「小窓を表示する」をオフにする。",
            "更新したあと、最初にこの画面で追加・変更した内容を知らせるようにした。",
        ],
        "変更": [
            "小窓を隠している間も、リプレイの集計とOBS用の表示はそのまま動く。",
        ],
    }),
)


def parse(version):
    try:
        return tuple(int(part) for part in str(version).lstrip("v").split("."))
    except ValueError:
        return (0,)


def since(seen, current):
    """seen より新しく current までの版のお知らせ（新しい順）。seen が分からないときは current の分だけ"""
    now = parse(current)
    if seen is None:
        return [(v, n) for v, n in NOTES if parse(v) == now]
    last = parse(seen)
    return [(v, n) for v, n in NOTES if last < parse(v) <= now]
