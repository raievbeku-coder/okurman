"""Проверки безопасности и одновременной работы нескольких компьютеров."""
import io
import threading

import pytest

from test_api import LIB, c, login  # noqa: F401  (общая фикстура с демо-базой)

ADMIN_GET = ["/api/admin/staff", "/api/admin/logs", "/api/admin/settings", "/api/admin/backup", "/api/admin/import-template",
             "/api/admin/health", "/api/reports", "/api/reports.xlsx"]
PROTECTED = ["/api/me", "/api/depts", "/api/stats", "/api/readers", "/api/readers/1", "/api/books", "/api/loans/active"] + ADMIN_GET


@pytest.fixture(autouse=True)
def reset_ip_limit():
    from server import main
    main._fails.clear()
    yield
    main._fails.clear()


def test_without_login_everything_closed(c):
    for url in PROTECTED:
        assert c.get(url).status_code == 401, url
    assert c.post("/api/loans", json={"reader_id": 1, "inv": "004513", "pledge_type": "passport", "cell": "1", "term": 7}).status_code == 401
    assert c.post("/api/readers", json={"last": "a", "first": "b", "phone": "1", "rules_ok": True}).status_code == 401


def test_librarian_cannot_use_admin(c):
    login(c, LIB)
    for url in ADMIN_GET:
        assert c.get(url).status_code == 403, url
    assert c.post("/api/admin/staff", json={"name": "X", "role": "admin", "pin": "111111"}).status_code == 403
    assert c.patch("/api/admin/staff/2", json={"active": True}).status_code == 403
    assert c.patch("/api/admin/settings", json={"library_name": "x"}).status_code == 403
    assert c.post("/api/admin/import", files={"file": ("a.csv", b"x")}, data={"default_dept": "abon"}).status_code == 403


def test_other_department_blocked(c):
    login(c, 3)  # детский отдел
    lid = [l for l in c.get("/api/loans/active", params={"dept": "all"}).json()]
    assert all(l["book"]["dept"] == "kids" for l in lid)  # видит только свой отдел, даже если просит все
    from server import db
    con = db.connect()
    abon = con.execute("SELECT l.id FROM loans l JOIN books b ON b.inv=l.inv WHERE b.dept='abon' AND l.returned IS NULL").fetchone()[0]
    assert c.post(f"/api/loans/{abon}/return").json()["error"] == "other_dept"
    assert c.post(f"/api/loans/{abon}/extend", json={"days": 7}).json()["error"] == "other_dept"


def test_ip_bruteforce_lock(c):
    for i in range(10):
        c.post("/api/login", json={"code": f"{900000 + i}"})
    r = c.post("/api/login", json={"code": "500505"})
    assert r.status_code == 429  # с этого компьютера перебор остановлен для всех имён


def test_headers(c):
    r = c.get("/api/setup")
    assert r.headers["x-frame-options"] == "DENY"
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"


def test_long_strings_rejected(c):
    login(c, LIB)
    r = c.post("/api/readers", json={"last": "a" * 501, "first": "b", "phone": "1", "rules_ok": True})
    assert r.status_code == 422


def test_sql_injection_is_just_text(c):
    login(c, LIB)
    evil = "x'); DROP TABLE readers; --"
    r = c.post("/api/readers", json={"last": evil, "first": "<img src=x onerror=alert(1)>", "phone": "0555", "rules_ok": True}).json()
    assert r["last"] == evil
    assert c.get("/api/readers", params={"q": "' OR 1=1 --"}).json()["total"] == 0
    assert c.get("/api/readers").json()["total"] == 7


def test_excel_formula_not_executed(c):
    login(c, LIB)
    r = c.post("/api/readers", json={"last": "=HYPERLINK(\"http://x\",\"y\")", "first": "Т", "phone": "1", "rules_ok": True}).json()
    c.post("/api/loans", json={"reader_id": r["id"], "inv": "004513", "pledge_type": "passport", "cell": "1", "term": 7})
    from server import db
    con = db.connect()
    with con:
        con.execute("UPDATE loans SET due='2020-01-01' WHERE inv='004513'")
    login(c, 1)
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(c.get("/api/reports.xlsx").content))
    cells = [x for row in wb["Должники"].iter_rows() for x in row if isinstance(x.value, str) and "HYPERLINK" in x.value]
    assert cells and all(x.data_type == "s" for x in cells)


def test_parallel_registration_unique_tickets(c):
    login(c, LIB)
    out, errs = [], []

    def add(i):
        r = c.post("/api/readers", json={"last": f"Парал{i}", "first": "А", "phone": "1", "rules_ok": True})
        (out if r.status_code == 200 else errs).append(r.json())

    th = [threading.Thread(target=add, args=(i,)) for i in range(12)]
    [t.start() for t in th]
    [t.join() for t in th]
    assert not errs and len({x["ticket"] for x in out}) == 12


def test_double_return_only_once(c):
    login(c, LIB)
    lid = c.get("/api/loans/active", params={"q": "ак кеме"}).json()[0]["id"]
    res = []
    th = [threading.Thread(target=lambda: res.append(c.post(f"/api/loans/{lid}/return").status_code)) for _ in range(4)]
    [t.start() for t in th]
    [t.join() for t in th]
    assert sorted(res) == [200, 409, 409, 409]


def test_undo_only_by_issuer(c):
    login(c, LIB)
    l = c.post("/api/loans", json={"reader_id": 1, "inv": "004513", "pledge_type": "passport", "cell": "1", "term": 7}).json()
    login(c, 1)
    assert c.post(f"/api/loans/{l['id']}/undo").json()["error"] == "undo_expired"


def test_setup_cannot_be_repeated(c):
    assert c.post("/api/setup", json={"name": "Хакер", "pin": "111111"}).json()["error"] == "already_setup"


def test_big_upload_rejected(c, monkeypatch):
    login(c, 1)
    big = b"a" * (30 * 1024 * 1024 + 10)
    assert c.post("/api/admin/import", files={"file": ("big.csv", big)}, data={"default_dept": "abon"}).json()["error"] == "file_too_big"


def test_disabled_staff_loses_session_at_once(c):
    login(c, LIB)
    other = c.cookies.get("okurman_session")
    login(c, 1)
    c.patch(f"/api/admin/staff/{LIB}", json={"active": False, "left_reason": "quit"})
    c.cookies.set("okurman_session", other)
    assert c.get("/api/me").status_code == 401


def test_health(c):
    login(c, 1)
    h = c.get("/api/admin/health").json()
    assert h["ok"] and h["integrity"] == "ok" and h["counts"]["books"] == 24
