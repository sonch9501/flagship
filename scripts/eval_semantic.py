"""Semantic-search quality check with the real bge-m3 via Ollama, in a throwaway data dir."""
import sys, tempfile, pathlib, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "backend"))
from fastapi.testclient import TestClient
from app.core.config import REPO_ROOT, CoreConfig
from app.main import create_app
from app.knowledge import search as S

tmp = pathlib.Path(tempfile.mkdtemp())
app = create_app(CoreConfig(data_dir=tmp / "data", shared_dir=REPO_ROOT / "shared", database_url=None))
c = TestClient(app, headers={"X-Flagship-Client": "cli"})
c.__enter__()
tok = c.post("/api/v1/setup/initialize", json={"admin_username": "admin", "admin_password": "correct-horse-battery"},
             headers={"X-Setup-Token": app.state.setup_token}).json()["token"]
H = {"Authorization": f"Bearer {tok}"}
c.post("/api/v1/providers", json={"kind": "ollama", "default_model": "bge-m3"}, headers=H)
r = c.patch("/api/v1/settings", json={"scope": "system", "set": {"search.semantic": True, "search.embedding_provider": "ollama"}, "confirm": True}, headers=H)
assert r.status_code == 200, r.text
NOTES = [
 ("サーバー証明書の更新手順", "IISでSSL証明書を差し替える。証明書ストアにpfxをインポートし、サイトのバインドを443で更新する。期限の30日前に作業する。", "インフラ"),
 ("Ansibleでのパッケージ配布", "playbookでyumモジュールを使い、全サーバーにnginxをインストールする。inventoryはグループごとに分ける。", "インフラ"),
 ("バックアップ運用ルール", "毎晩2時にデータベースのダンプを取得し、7世代保管する。月初に復元テストを行う。", "運用"),
 ("障害発生時の連絡フロー", "サービス停止を検知したら、まず当番に電話し、15分以内に顧客へ第一報を送る。", "運用"),
 ("経費精算の締め日", "交通費と出張費は毎月25日までに申請する。領収書は電子化して添付すること。", "総務"),
 ("有給休暇の申請方法", "休みを取る3日前までに勤怠システムから申請し、上長の承認を得る。", "総務"),
 ("新人研修の時間割", "初日はPCセットアップ、2日目はLinux基礎、3日目にAnsible入門を行う。", "教育"),
 ("社内Wi-Fiの接続方法", "SSIDはCORP-5G。初回は端末証明書をインストールしてから接続する。", "IT"),
 ("パスワードポリシー", "12文字以上、英大文字小文字数字記号を含む。90日ごとの変更は不要とした。", "セキュリティ"),
 ("会議室の予約", "会議室はグループウェアのカレンダーから予約する。キャンセルは前日まで。", "総務"),
 ("カレーのレシピ", "玉ねぎを飴色になるまで炒め、鶏肉とトマト缶を加えて30分煮込む。", "個人"),
 ("ピアノ練習メモ", "ショパンのノクターンを左手だけで練習。テンポ60から始める。", "個人"),
]
for t, b, cat in NOTES:
    assert c.post("/api/v1/notes", json={"title": t, "body": b, "category": cat}, headers=H).status_code == 201
print("index:", app.state.indexer.run_once())
print("status:", json.dumps(c.get("/api/v1/index/status", headers=H).json(), ensure_ascii=False))
QUERIES = [  # paraphrases with little or no word overlap, plus a few negatives
 ("HTTPSの鍵が切れそう", "サーバー証明書の更新手順"),
 ("構成管理ツールでソフトを一斉に入れたい", "Ansibleでのパッケージ配布"),
 ("データが消えたときに戻せるようにしたい", "バックアップ運用ルール"),
 ("システムが落ちたら誰に知らせる？", "障害発生時の連絡フロー"),
 ("タクシー代の払い戻し", "経費精算の締め日"),
 ("休暇を取りたい", "有給休暇の申請方法"),
 ("無線LANにつながらない", "社内Wi-Fiの接続方法"),
 ("ログインに使う文字列の決まり", "パスワードポリシー"),
 ("夕飯に何を作る", "カレーのレシピ"),
 ("鍵盤楽器の上達", "ピアノ練習メモ"),
 ("宇宙ロケットの燃料", None),
 ("株価の予想", None),
]
sims_pos, sims_neg = [], []
for q, want in QUERIES:
    raw = app.state.indexer.query(app.state.sessionmaker(), q, k=5)
    top = [(h["note_id"], round(1 - h["distance"], 3)) for h in raw[:3]]
    res = c.get("/api/v1/search", params={"q": q, "mode": "auto"}, headers=H).json()
    titles = [(i["title"], i["match"], i.get("similarity")) for i in res["items"][:3]]
    ok = (titles and titles[0][0] == want) if want else (len(res["items"]) == 0)
    (sims_pos if want else sims_neg).append(top[0][1] if top else 0)
    print(("OK " if ok else "NG ") + q, "->", titles, "raw:", top)
print("MIN_SIMILARITY", S.MIN_SIMILARITY, "RELATIVE_BAND", S.RELATIVE_BAND)
print("best sim positives:", sorted(sims_pos), "negatives:", sorted(sims_neg))
c.__exit__(None, None, None)
