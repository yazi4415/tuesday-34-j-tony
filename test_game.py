"""快速自我測試：python test_game.py"""
import random
import unittest

from app import app
from game import Game, BadAction, N


def run(game, rng):
    """用隨機選擇把一局玩到底。"""
    guard = 0
    while not game.over:
        pr = game.prompt
        game.act(pr["seq"], rng.random() < 0.6 if pr["type"] in ("buy", "upgrade") else None)
        guard += 1
        assert guard < 20000, "遊戲沒有結束"
    return game


class GameTest(unittest.TestCase):
    def test_many_games_finish(self):
        for seed in range(300):
            rng = random.Random(seed)
            n = rng.randint(2, 4)
            g = run(Game([rng.random() < 0.5 for _ in range(n)], rng=random.Random(seed)), rng)
            end = g.events[-1]
            self.assertEqual(end["t"], "end")
            self.assertTrue(g.players[end["winner"]]["alive"])
            for p in g.players:
                self.assertTrue(0 <= p["pos"] < N)
            for k, o in g.owner.items():
                self.assertTrue(g.players[o]["alive"])

    def test_double_submit_rejected(self):
        g = Game([False, True])
        seq = g.prompt["seq"]
        g.act(seq, None)
        with self.assertRaises(BadAction):
            g.act(seq, None)

    def test_bad_player_count(self):
        with self.assertRaises(BadAction):
            Game([False])

    def test_api(self):
        c = app.test_client()
        self.assertEqual(c.get("/").status_code, 200)
        self.assertEqual(len(c.get("/api/config").get_json()["cells"]), N)
        r = c.post("/api/new", json={"types": [False, True, True]}).get_json()
        self.assertEqual(r["prompt"]["type"], "roll")
        r2 = c.post(f"/api/game/{r['id']}/act", json={"seq": r["prompt"]["seq"]})
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(c.post(f"/api/game/{r['id']}/act", json={"seq": r["prompt"]["seq"]}).status_code, 409)
        self.assertEqual(c.post("/api/game/nope/act", json={}).status_code, 404)
        self.assertEqual(c.post("/api/new", json={"types": [True]}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
