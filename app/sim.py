"""パイレーツショップアクセスが当たる確率の計算（宝箱1個ごとの独立した抽選）"""
import math
import random

BASE = 1 / 137_500  # 通常時の宝箱1個あたりの確率（2026年11月にFortnite公式が公表）
BOOSTS = (1.0, 1.5, 2.0, 10.0)  # 通常と、トレジャー・アワーの倍率


def chance(chests, boost=1.0):
    """chests 個開けて、1回以上当たる確率"""
    return -math.expm1(chests * math.log1p(-BASE * boost))


def needed(target, boost=1.0):
    """当たる確率が target 以上になる宝箱の数"""
    return math.ceil(math.log1p(-target) / math.log1p(-BASE * boost))


def draw(boost=1.0, rng=random.random):
    """当たるまで引いたとき、何個目で当たったか（1個ずつ引くのと同じ結果の分布）"""
    return max(1, math.ceil(math.log1p(-rng()) / math.log1p(-BASE * boost)))


def percent(value):
    """小さい確率も 0 に丸めないで表示する"""
    number = value * 100
    if number == 0:
        return "0%"
    if number >= 99.995:
        return "99.99%以上" if number < 100 else "100%"
    return f"{number:.2f}%" if number >= 1 else f"{number:.4f}%"


def duration(chests, per_hour):
    """(時間, 分)。端数の分は切り上げ"""
    minutes = math.ceil(chests * 60 / per_hour)
    return divmod(minutes, 60)
