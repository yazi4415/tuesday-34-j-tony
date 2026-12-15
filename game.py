"""大富翁（台灣版）遊戲邏輯。

所有規則、擲骰、抽卡、電腦玩家的決定都在這裡算。
前端只送出玩家的選擇，並依照回傳的「事件」播放動畫。

一局遊戲用一個 generator 跑：遇到需要真人決定的地方就 yield 一個「提示」
（擲骰子／要不要買／要不要升級／結束回合），收到選擇後再往下跑。
"""

import random
import time
import uuid

N = 26
START = 15000
PASS = 2000
MAXL = 3          # 房子最高等級
MAXR = 40         # 最多輪數
AI_KEEP = 2500    # 電腦買地／升級後至少要留的現金

# 名稱, 種類, 價格或稅金, 格子顏色
CELLS = [
    ["起點", "start", 0, "#FDF1D8"], ["台北車站", "prop", 4000, "#D9C2F0"],
    ["機會", "chance", 0, "#BFE0FA"], ["宜蘭", "prop", 2000, "#D9C2F0"],
    ["前往監獄", "jail", 0, "#FDF1D8"], ["花蓮", "prop", 3000, "#F9B5CB"],
    ["命運", "fate", 0, "#FFD58A"], ["台東", "prop", 3000, "#BFE3B4"],
    ["稅務局", "tax", 1000, "#FDF1D8"], ["墾丁", "prop", 3000, "#BFE3B4"],
    ["GO", "free", 0, "#FDF1D8"], ["屏東", "prop", 3000, "#BFE3B4"],
    ["機會", "chance", 0, "#BFE0FA"], ["高雄", "prop", 4000, "#BFE3B4"],
    ["命運", "fate", 0, "#FFD58A"], ["台南", "prop", 3000, "#D9C2F0"],
    ["所得稅", "tax", 2000, "#FDF1D8"], ["嘉義", "prop", 3000, "#BFE3B4"],
    ["前往監獄", "jail", 0, "#FDF1D8"], ["彰化", "prop", 2000, "#C6CBF2"],
    ["機會", "chance", 0, "#BFE0FA"], ["台中", "prop", 4000, "#BFE3B4"],
    ["命運", "fate", 0, "#FFD58A"], ["新竹", "prop", 2000, "#BFE0FA"],
    ["稅務局", "tax", 1000, "#FDF1D8"], ["機會", "chance", 0, "#BFE0FA"],
]
assert len(CELLS) == N
STATION = 1   # 「最近的車站」＝台北車站
AIRPORT = 13  # 「機場」＝高雄

CHANCE = [
    ("前進到最近的車站。", ("goto", STATION)),
    ("獲得 1000 元。", ("gain", 1000)),
    ("支付 1000 元給銀行。", ("pay", 1000)),
    ("前進三格。", ("fwd", 3)),
    ("回到起點。", ("start",)),
    ("抽一次命運卡。", ("fate",)),
]
FATE = [
    ("意外之財！獲得 2000 元。", ("gain", 2000)),
    ("不小心跌倒，支付 1000 元。", ("pay", 1000)),
    ("工作升遷，獲得 1500 元。", ("gain", 1500)),
    ("出國旅行，前進到機場（高雄）。", ("goto", AIRPORT)),
    ("家裡有事，回到起點。", ("start",)),
    ("恭喜中獎！獲得 3000 元。", ("gain", 3000)),
]
COLORS = ["#e53935", "#1e88e5", "#43a047", "#fb8c00"]


def config():
    """給前端畫棋盤用的資料。"""
    return {
        "cells": CELLS, "n": N, "start": START, "pass": PASS,
        "maxLevel": MAXL, "maxRounds": MAXR, "colors": COLORS,
        "chance": [t for t, _ in CHANCE], "fate": [t for t, _ in FATE],
    }


class BadAction(Exception):
    pass


class Game:
    def __init__(self, types, rng=None):
        if not 2 <= len(types) <= 4:
            raise BadAction("玩家人數要 2～4 人")
        self.id = uuid.uuid4().hex
        self.rng = rng or random.Random()
        self.players = [
            {"i": i, "name": ("電腦" if ai else "玩家") + str(i + 1), "ai": bool(ai),
             "color": COLORS[i], "money": START, "pos": 0, "skip": 0, "alive": True}
            for i, ai in enumerate(types)
        ]
        self.owner = {}   # 格子編號 -> 玩家編號
        self.level = {}   # 格子編號 -> 0~3
        self.cur = 0
        self.rounds = 0
        self.dice = [1, 1]
        self.events = []
        self.prompt = None
        self.seq = 0
        self.over = False
        self.touched = time.time()
        self._gen = self._main()
        self._advance(None)

    # ---------- 對外 ----------
    def act(self, seq, choice):
        """真人玩家回應目前的提示。"""
        if self.over or self.prompt is None:
            raise BadAction("遊戲已結束")
        if seq != self.prompt["seq"]:
            raise BadAction("這個動作已經處理過了")
        if self.prompt["type"] in ("buy", "upgrade"):
            choice = bool(choice)
        else:
            choice = None
        self._advance(choice)

    def snapshot(self):
        return {"id": self.id, "events": self.events, "prompt": self.prompt,
                "over": self.over, "state": self.state()}

    def state(self):
        return {
            "players": [dict(p) for p in self.players],
            "owner": {str(k): v for k, v in self.owner.items()},
            "level": {str(k): v for k, v in self.level.items()},
            "cur": self.cur, "dice": list(self.dice), "rounds": self.rounds,
        }

    def assets(self, p):
        total = p["money"]
        for k, o in self.owner.items():
            if o == p["i"]:
                total += CELLS[k][2] + self.level[k] * (CELLS[k][2] // 2)
        return total

    # ---------- 內部 ----------
    def _advance(self, choice):
        self.touched = time.time()
        self.events = []
        try:
            self.prompt = self._gen.send(choice)
        except StopIteration:
            self.prompt = None
            self.over = True

    def _ev(self, t, **kw):
        kw["t"] = t
        kw["s"] = self.state()
        self.events.append(kw)

    def _ask(self, kind, **kw):
        self.seq += 1
        kw.update(type=kind, seq=self.seq, p=self.cur)
        return kw

    def _rent(self, cell):
        return round(CELLS[cell][2] * 0.3 * (1 + 0.6 * self.level[cell]) / 100) * 100

    def _check_bankrupt(self, p):
        if p["money"] < 0 and p["alive"]:
            p["alive"] = False
            for k in [k for k, o in self.owner.items() if o == p["i"]]:
                del self.owner[k]
                del self.level[k]
            self._ev("bankrupt", p=p["i"])

    def _main(self):
        self._ev("start")
        while True:
            alive = [p for p in self.players if p["alive"]]
            if len(alive) <= 1 or self.rounds >= MAXR:
                ranking = sorted(alive, key=self.assets, reverse=True)
                self._ev("end", winner=ranking[0]["i"], by_rounds=self.rounds >= MAXR,
                         ranking=[{"p": p["i"], "assets": self.assets(p)} for p in ranking])
                return
            p = self.players[self.cur]
            if p["alive"]:
                yield from self._turn(p)
                if p["ai"]:
                    # 電腦的回合結束：先把事件交給前端播放，前端會自動接著要下一段
                    yield self._ask("auto")
            self.cur = (self.cur + 1) % len(self.players)
            if self.cur == 0:
                self.rounds += 1

    def _turn(self, p):
        self._ev("turn", p=p["i"])
        if p["skip"] > 0:
            p["skip"] -= 1
            self._ev("jailstay", p=p["i"])
            return
        if not p["ai"]:
            yield self._ask("roll")
        self.dice = [self.rng.randint(1, 6), self.rng.randint(1, 6)]
        self._ev("dice", p=p["i"], d=list(self.dice))
        self._move(p, sum(self.dice))
        yield from self._land(p)
        if not p["ai"] and p["alive"]:
            yield self._ask("endturn")

    def _move(self, p, steps):
        for _ in range(steps):
            p["pos"] = (p["pos"] + 1) % N
            passed = p["pos"] == 0
            if passed:
                p["money"] += PASS
            self._ev("step", p=p["i"], pos=p["pos"], passed=passed)

    def _land(self, p):
        i = p["pos"]
        name, kind, value, _ = CELLS[i]
        self._ev("land", p=p["i"], cell=i)
        if kind == "prop":
            if i not in self.owner:
                if p["money"] >= value:
                    if p["ai"]:
                        yes = p["money"] - value >= AI_KEEP
                    else:
                        yes = yield self._ask("buy", cell=i, price=value)
                    if yes:
                        p["money"] -= value
                        self.owner[i] = p["i"]
                        self.level[i] = 0
                        self._ev("buy", p=p["i"], cell=i)
                else:
                    self._ev("nocash", p=p["i"], cell=i)
            elif self.owner[i] == p["i"]:
                cost = value // 2
                if self.level[i] < MAXL and p["money"] >= cost:
                    if p["ai"]:
                        yes = p["money"] - cost >= AI_KEEP
                    else:
                        yes = yield self._ask("upgrade", cell=i, price=cost)
                    if yes:
                        p["money"] -= cost
                        self.level[i] += 1
                        self._ev("upgrade", p=p["i"], cell=i, level=self.level[i])
            else:
                to = self.players[self.owner[i]]
                r = self._rent(i)
                p["money"] -= r
                to["money"] += r
                self._ev("rent", p=p["i"], to=to["i"], amount=r, cell=i)
                self._check_bankrupt(p)
        elif kind == "tax":
            p["money"] -= value
            self._ev("tax", p=p["i"], amount=value)
            self._check_bankrupt(p)
        elif kind == "jail":
            p["skip"] = 1
            self._ev("jail", p=p["i"])
        elif kind in ("chance", "fate"):
            yield from self._card(p, kind)

    def _card(self, p, kind):
        text, (fx, *arg) = self.rng.choice(CHANCE if kind == "chance" else FATE)
        self._ev("card", p=p["i"], kind=kind, text=text)
        if fx == "gain":
            p["money"] += arg[0]
            self._ev("cardfx", p=p["i"])
        elif fx == "pay":
            p["money"] -= arg[0]
            self._ev("cardfx", p=p["i"])
            self._check_bankrupt(p)
        elif fx == "fwd":
            self._move(p, arg[0])
            yield from self._land(p)
        elif fx == "goto":
            self._move(p, (arg[0] - p["pos"]) % N or N)
            yield from self._land(p)
        elif fx == "start":
            p["pos"] = 0
            p["money"] += PASS
            self._ev("cardfx", p=p["i"])
        elif fx == "fate":
            yield from self._card(p, "fate")
