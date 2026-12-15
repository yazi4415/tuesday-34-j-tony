"""大富翁後端：Flask 提供網頁（static/）和遊戲 API。

本機執行：python app.py  → 打開 http://localhost:5000
Render 上用 gunicorn 執行（見 render.yaml）。
"""

import os
import threading
import time

from flask import Flask, jsonify, request, send_from_directory

from game import BadAction, Game, config

app = Flask(__name__, static_folder="static", static_url_path="")

GAME_TTL = 2 * 60 * 60   # 兩小時沒動作的遊戲會被清掉
MAX_GAMES = 500

_games = {}
_locks = {}
_lock = threading.Lock()


def _cleanup():
    now = time.time()
    for gid in [g for g, game in _games.items() if now - game.touched > GAME_TTL]:
        _games.pop(gid, None)
        _locks.pop(gid, None)
    while len(_games) >= MAX_GAMES:
        oldest = min(_games, key=lambda g: _games[g].touched)
        _games.pop(oldest, None)
        _locks.pop(oldest, None)


def _get(gid):
    with _lock:
        return _games.get(gid), _locks.get(gid)


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/api/config")
def api_config():
    return jsonify(config())


@app.post("/api/new")
def api_new():
    data = request.get_json(silent=True) or {}
    types = data.get("types")
    if not isinstance(types, list):
        return jsonify(error="types 要是陣列，例如 [false, true, true]"), 400
    try:
        game = Game([bool(t) for t in types])
    except BadAction as e:
        return jsonify(error=str(e)), 400
    with _lock:
        _cleanup()
        _games[game.id] = game
        _locks[game.id] = threading.Lock()
    return jsonify(game.snapshot())


@app.get("/api/game/<gid>")
def api_state(gid):
    game, _ = _get(gid)
    if not game:
        return jsonify(error="找不到這局遊戲，可能已過期"), 404
    return jsonify(game.snapshot())


@app.post("/api/game/<gid>/act")
def api_act(gid):
    game, lock = _get(gid)
    if not game:
        return jsonify(error="找不到這局遊戲，可能已過期"), 404
    data = request.get_json(silent=True) or {}
    with lock:
        try:
            game.act(data.get("seq"), data.get("choice"))
        except BadAction as e:
            return jsonify(error=str(e), **game.snapshot()), 409
        return jsonify(game.snapshot())


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
