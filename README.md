# 大富翁線上遊戲（台灣版）

前端 HTML（3D 台灣島棋盤、動畫、音效）＋ 後端 Python（Flask，負責所有遊戲規則）。

## 資料夾結構

```
app.py            後端：Flask 伺服器，提供網頁與遊戲 API
game.py           後端：遊戲規則（擲骰、買地、升級、租金、抽卡、電腦玩家、勝負）
test_game.py      自我測試
requirements.txt  Python 套件
render.yaml       Render 部署設定
static/           前端：index.html、board.jpg、cards.jpg、robots.txt、sitemap.xml
legacy/           舊版 2D 單機網頁（純前端，留存參考，不會被部署使用）
```

## 本機執行

```powershell
pip install -r requirements.txt
python app.py
```

打開 <http://localhost:5000>。

測試：`python -m unittest test_game`

## 部署

### 1. 上傳到 GitHub

在 GitHub 建一個新的空 repo，然後在這個資料夾執行：

```powershell
git remote add origin https://github.com/你的帳號/你的repo.git
git push -u origin main
```

### 2. 在 Render 部署

方法 A（建議）：Render 後台 → **New → Blueprint** → 選這個 repo，會自動讀 `render.yaml`。

方法 B：**New → Web Service** → 選這個 repo，手動填：

| 欄位 | 值 |
|---|---|
| Runtime | Python 3 |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `gunicorn app:app --workers 1 --threads 8 --bind 0.0.0.0:$PORT` |

部署好後，把 `static/index.html`、`static/robots.txt`、`static/sitemap.xml` 裡的 `YOUR-DOMAIN` 換成 Render 給的網址（例如 `taiwan-monopoly.onrender.com`）。

## 注意

- 免費方案閒置約 15 分鐘會休眠，第一次打開要等 30～60 秒喚醒；畫面上會顯示「伺服器啟動中」。
- 遊戲進度存在伺服器記憶體，所以 **worker 只能 1 個**；伺服器重啟或 2 小時沒動作，該局就會消失，畫面會提示重新開始。

## API

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/api/config` | 棋盤格子、卡片等資料 |
| POST | `/api/new` | 開新局，body：`{"types":[false,true,true]}`（true＝電腦） |
| POST | `/api/game/<id>/act` | 回應提示，body：`{"seq":提示編號,"choice":true/false}` |
| GET | `/api/game/<id>` | 目前狀態 |

每次回傳 `events`（給前端依序播動畫）和 `prompt`（下一個要真人做的決定：`roll`／`buy`／`upgrade`／`endturn`；`auto` 表示電腦回合，前端會自動繼續）。
