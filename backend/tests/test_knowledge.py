import io
import zipfile


def _note(client, auth, **kw):
    r = client.post("/api/v1/notes", json={"title": "t", "body": "b", **kw}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


def test_crud_and_default_category(client, auth):
    n = _note(client, auth, title="証明書更新の手順", body="IISで証明書を更新する。certbot renew を実行。", tags=["#iis", "cert", "cert"])
    assert n["category"] == "inbox" and n["tags"] == ["iis", "cert"]
    r = client.patch(f"/api/v1/notes/{n['id']}", json={"category": "インフラ", "base_updated_at": n["updated_at"]}, headers=auth)
    assert r.status_code == 200 and r.json()["category"] == "インフラ"
    stale = client.patch(f"/api/v1/notes/{n['id']}", json={"title": "x", "base_updated_at": n["updated_at"]}, headers=auth)
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "note.conflict"
    cats = client.get("/api/v1/categories", headers=auth).json()
    assert {"name": "インフラ", "count": 1} in cats["items"]


def test_search_japanese_trigram_and_short_terms(client, auth):
    _note(client, auth, title="AWS IAM エラー対応", body="AccessDenied が出たらポリシーを確認する。証明書とは無関係。")
    _note(client, auth, title="証明書の更新", body="Let's Encrypt の証明書を90日ごとに更新する。")
    _note(client, auth, title="議事録", body="来週の定例について")
    r = client.get("/api/v1/search", params={"q": "ポリシー"}, headers=auth).json()
    assert r["total"] == 1 and "\u0002ポリシー\u0003" in r["items"][0]["snippet"]
    r = client.get("/api/v1/search", params={"q": "証明"}, headers=auth).json()  # 2 chars → LIKE fallback
    assert r["total"] == 2
    r = client.get("/api/v1/search", params={"q": "証明書 90日"}, headers=auth).json()
    assert r["total"] == 1 and r["items"][0]["title"] == "証明書の更新"
    r = client.get("/api/v1/search", params={"q": "aws iam"}, headers=auth).json()  # case-insensitive
    assert r["total"] == 1
    r = client.get("/api/v1/search", params={"q": '"100%_x"'}, headers=auth).json()  # wildcards escaped
    assert r["total"] == 0


def test_search_follows_updates_and_trash(client, auth):
    n = _note(client, auth, title="古いタイトル", body="キーワードなし")
    client.patch(f"/api/v1/notes/{n['id']}", json={"body": "新しいキーワード入り"}, headers=auth)
    assert client.get("/api/v1/search", params={"q": "キーワード入り"}, headers=auth).json()["total"] == 1
    client.delete(f"/api/v1/notes/{n['id']}", headers=auth)
    assert client.get("/api/v1/search", params={"q": "キーワード入り"}, headers=auth).json()["total"] == 0
    trash = client.get("/api/v1/notes", params={"trash": True}, headers=auth).json()
    assert trash["total"] == 1
    assert client.delete(f"/api/v1/notes/{n['id']}", params={"permanent": True}, headers=auth).status_code == 409
    client.post(f"/api/v1/notes/{n['id']}/restore", headers=auth)
    assert client.get("/api/v1/search", params={"q": "キーワード入り"}, headers=auth).json()["total"] == 1
    client.delete(f"/api/v1/notes/{n['id']}", headers=auth)
    assert client.delete(f"/api/v1/notes/{n['id']}", params={"permanent": True, "confirm": True}, headers=auth).status_code == 200
    assert client.get(f"/api/v1/notes/{n['id']}", headers=auth).status_code == 404


def test_member_cannot_edit_others(client, auth, member_auth):
    n = _note(client, auth, title="admin のメモ")
    assert client.get(f"/api/v1/notes/{n['id']}", headers=member_auth).status_code == 200
    assert client.patch(f"/api/v1/notes/{n['id']}", json={"title": "x"}, headers=member_auth).status_code == 403
    assert client.delete(f"/api/v1/notes/{n['id']}", headers=member_auth).status_code == 403


def _docx(text):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                   f'<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>')
    return buf.getvalue()


def test_import_markdown_docx_and_download(client, auth):
    md = "# 障害対応手順\n\nDNS の応答がない場合は named を再起動する。".encode()
    r = client.post("/api/v1/documents/import", files={"file": ("runbook.md", md, "text/markdown")},
                    data={"category": "手順書"}, headers=auth)
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["title"] == "障害対応手順" and d["kind"] == "document" and d["category"] == "手順書" and d["has_file"]
    assert client.get("/api/v1/search", params={"q": "named"}, headers=auth).json()["total"] == 1
    f = client.get(f"/api/v1/notes/{d['id']}/file", headers=auth)
    assert f.status_code == 200 and f.content == md
    r = client.post("/api/v1/documents/import", files={"file": ("仕様書.docx", _docx("バックアップは毎晩2時に実行"), "application/octet-stream")}, headers=auth)
    assert r.status_code == 201 and "毎晩2時" in r.json()["body"]
    sjis = "シフトJISの文書です".encode("cp932")
    r = client.post("/api/v1/documents/import", files={"file": ("old.txt", sjis, "text/plain")}, headers=auth)
    assert r.json()["body"] == "シフトJISの文書です"


def test_import_rejects_bad_files(client, auth):
    r = client.post("/api/v1/documents/import", files={"file": ("x.exe", b"MZ....", "application/octet-stream")}, headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "import.unsupported"
    r = client.post("/api/v1/documents/import", files={"file": ("e.txt", b"   ", "text/plain")}, headers=auth)
    assert r.json()["error"]["code"] == "import.empty"
    r = client.post("/api/v1/documents/import", files={"file": ("bad.pdf", b"%PDF-broken", "application/pdf")}, headers=auth)
    assert r.json()["error"]["code"] == "import.unreadable"
    r = client.post("/api/v1/documents/import", files={"file": ("../../etc/passwd.txt", b"root", "text/plain")}, headers=auth)
    assert r.status_code == 201 and r.json()["source_name"] == "passwd.txt"


def test_import_pdf(client, auth):
    from pypdf import PdfWriter
    from pypdf.generic import NameObject, DictionaryObject, DecodedStreamObject
    w = PdfWriter()
    page = w.add_blank_page(width=300, height=200)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): w._add_object(font)})})
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 100 Td (Quarterly firewall review) Tj ET")
    page[NameObject("/Contents")] = w._add_object(stream)
    buf = io.BytesIO()
    w.write(buf)
    r = client.post("/api/v1/documents/import", files={"file": ("review.pdf", buf.getvalue(), "application/pdf")}, headers=auth)
    assert r.status_code == 201, r.text
    assert client.get("/api/v1/search", params={"q": "firewall"}, headers=auth).json()["total"] == 1


def test_notes_audited(app, client, auth):
    _note(client, auth, title="a")
    from app.core.db import AuditLog
    with app.state.sessionmaker() as db:
        assert db.query(AuditLog).filter_by(action="note.create").count() == 1
