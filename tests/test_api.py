"""Автотесты Окурман. Запуск из папки программы:  python -m pytest -q
Каждый тест получает чистую демо-базу во временной папке."""
import io
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture()
def c(tmp_path, monkeypatch):
    from server import db
    monkeypatch.setattr(db, "DATA", str(tmp_path))
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "okurman.db"))
    monkeypatch.setattr(db, "BACKUPS", str(tmp_path / "backups"))
    from server import main, seed
    seed.seed()
    from fastapi.testclient import TestClient
    with TestClient(main.app) as client:
        yield client


CODES = {1: "482615", 2: "735142", 3: "300303", 4: "400404", 5: "500505", 6: "600606", 7: "710710"}
LIB = 7  # Бекова Айпери, библиотекарь абонемента без полного доступа


def login(c, sid, code=None):
    c.post("/api/logout")
    from server import main
    main._fails.clear()
    r = c.post("/api/login", json={"code": code or CODES[sid]})
    assert r.status_code == 200, r.text


def test_login_by_code_only(c):
    assert c.get("/api/login-staff").status_code in (404, 405)  # список имён до входа больше не отдаётся
    assert c.post("/api/login", json={"code": "000000"}).json()["error"] == "wrong_pin"
    assert c.post("/api/login", json={"code": "1234"}).json()["error"] == "wrong_pin"
    assert c.post("/api/login", json={"code": "735142"}).status_code == 200
    me = c.get("/api/me").json()["user"]
    assert me["name"] == "Жумабаева Асель" and me["dept"] == "abon" and me["role"] == "admin"  # полный доступ, рабочее место абонемент
    c.post("/api/logout")
    assert c.post("/api/login", json={"code": "710710"}).status_code == 200
    assert c.get("/api/me").json()["user"]["role"] == "lib"
    c.post("/api/logout")
    c.post("/api/login", json={"code": "482615"})
    assert c.get("/api/me").json()["user"]["role"] == "admin"


def test_codes_unique_and_six_digits(c):
    login(c, 1)
    assert c.post("/api/admin/staff", json={"name": "Новая", "role": "lib", "dept": "kids", "pin": "1234"}).json()["error"] == "pin_format"
    assert c.post("/api/admin/staff", json={"name": "Новая", "role": "lib", "dept": "kids", "pin": "710710"}).json()["error"] == "code_taken"
    s = c.post("/api/admin/staff", json={"name": "Новая", "role": "lib", "dept": "kids", "pin": "735190"}).json()
    assert c.patch(f"/api/admin/staff/{s['id']}", json={"pin": "482615"}).json()["error"] == "code_taken"
    assert c.patch(f"/api/admin/staff/{s['id']}", json={"pin": "735190"}).json()["name"] == "Новая"  # свой же код можно сохранить
    c.patch(f"/api/admin/staff/{s['id']}", json={"active": False, "left_reason": "quit"})
    c.post("/api/logout")
    assert c.post("/api/login", json={"code": "735190"}).json()["error"] == "wrong_pin"  # уволенный не входит


def test_issue_return_rules(c):
    login(c, LIB)  # абонемент
    assert c.post("/api/loans", json={"reader_id": 2, "inv": "004514", "pledge_type": "passport", "cell": "5", "term": 14}).json()["error"] == "book_out"
    assert c.post("/api/loans", json={"reader_id": 2, "inv": "005121", "pledge_type": "passport", "cell": "5", "term": 14}).json()["error"] == "other_dept"
    l = c.post("/api/loans", json={"reader_id": 2, "inv": "004513", "pledge_type": "passport", "pledge_last4": "12a34", "cell": "5", "term": 7}).json()
    assert l["pledge_last4"] == "1234"
    assert c.post(f"/api/loans/{l['id']}/return").json()["returned"]
    assert c.post(f"/api/loans/{l['id']}/return").json()["error"] == "already_returned"


def test_hall_only_today(c):
    login(c, 4)  # читальный зал
    l = c.post("/api/loans", json={"reader_id": 1, "inv": "006002", "pledge_type": "ticket", "cell": "2", "term": 30}).json()
    assert l["due"] == l["issued"]
    assert c.post(f"/api/loans/{l['id']}/extend", json={"days": 7}).json()["error"] == "hall_no_extend"


def test_extend_limit(c):
    login(c, LIB)
    lid = c.get("/api/loans/active", params={"q": "ак кеме"}).json()[0]["id"]
    a = c.post(f"/api/loans/{lid}/extend", json={"days": 7}).json()
    assert a["extended"] == 1
    b = c.post(f"/api/loans/{lid}/extend", json={"days": 7}).json()
    assert b["due"] > a["due"]
    assert c.post(f"/api/loans/{lid}/extend", json={"days": 7}).json()["error"] == "extend_limit"


def test_overdue_extend_counts_from_today(c):
    login(c, LIB)
    late = c.get("/api/loans/active", params={"overdue": 1}).json()[0]
    from server import db
    r = c.post(f"/api/loans/{late['id']}/extend", json={"days": 7}).json()
    assert r["due"] == (db.today() + __import__("datetime").timedelta(days=7)).isoformat()


def test_reader_add_edit_search(c):
    login(c, LIB)
    r = c.post("/api/readers", json={"last": "Тест", "first": "Ёлка", "phone": "0555 1", "rules_ok": True}).json()
    assert r["ticket"].startswith("2593/")
    assert c.get("/api/readers", params={"q": "елка"}).json()["total"] == 1
    e = c.patch(f"/api/readers/{r['id']}", json={"last": "Новая", "phone": "0700 99 88 77"}).json()
    assert e["last"] == "Новая" and e["first"] == "Ёлка"
    assert c.get("/api/readers", params={"q": "новая"}).json()["total"] == 1
    assert c.get("/api/readers", params={"q": "998"}).json()["total"] == 1
    assert c.patch(f"/api/readers/{r['id']}", json={"last": " "}).json()["error"] == "reader_required"


def test_books_manual(c):
    login(c, LIB)  # абонемент не может править каталог
    assert c.post("/api/books", json={"inv": "1", "title": "X", "dept": "abon"}).json()["error"] == "forbidden"
    login(c, 5)  # каталогизация
    assert c.post("/api/books", json={"inv": "777/1", "title": "Новая книга", "author": "Автор", "year": 2024, "lang": "kg", "aud": "kid", "dept": "kids"}).json()["ok"]
    assert c.post("/api/books", json={"inv": "777/1", "title": "Дубль", "dept": "kids"}).json()["error"] == "inv_exists"
    assert c.patch("/api/books/777/1", json={"inv": "zzz", "title": "Исправлено", "dept": "abon"}).json()["ok"]
    b = c.get("/api/books", params={"q": "исправлено"}).json()["items"][0]
    assert b["inv"] == "777/1" and b["dept"] == "abon"


def test_staff_leave_and_rename(c):
    login(c, 1)
    assert c.patch("/api/admin/staff/1", json={"active": False}).json()["error"] == "self_disable"
    s = c.patch("/api/admin/staff/5", json={"active": False, "left_reason": "retired"}).json()
    assert s["left_reason"] == "retired" and not s["active"]
    c.post("/api/logout")
    assert c.post("/api/login", json={"code": "500505"}).json()["error"] == "wrong_pin"  # ушла на пенсию — код не работает
    login(c, 1)
    assert c.patch("/api/admin/staff/4", json={"name": "Сатаров Бакыт Асанович"}).json()["name"].endswith("Асанович")


def test_reports(c):
    login(c, LIB)
    assert c.get("/api/reports").status_code == 403
    login(c, 1)
    from server import db
    t = db.today()
    r = c.get("/api/reports", params={"frm": (t.replace(day=1) if t.day > 25 else t - __import__("datetime").timedelta(days=90)).isoformat(), "to": t.isoformat()}).json()
    assert r["issues"] >= 1 and r["overdue_now"] == 3 and len(r["debtors"]) == 3
    assert sum(x["issues"] for x in r["by_dept"]) == r["issues"]
    x = c.get("/api/reports.xlsx")
    assert x.status_code == 200 and x.content[:2] == b"PK"
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(x.content))
    assert "Должники" in wb.sheetnames and wb["Должники"].max_row == 6


def test_import_csv(c):
    login(c, 1)
    csv_ = "Инв. номер;Название;Автор;Год;Язык;Для кого;Отдел\n900001;Тест;А.;2020;кыргызча;детская;Детский отдел\n;пусто;;;;;\n".encode("cp1251")
    r = c.post("/api/admin/import", files={"file": ("k.csv", csv_, "text/csv")}, data={"default_dept": "abon"}).json()
    assert r["added"] == 1 and r["error_count"] == 1


def test_returning_reader_not_duplicated(c):
    login(c, LIB)
    first = c.post("/api/readers", json={"last": "Бекова", "first": "Нурай", "phone": "0700 11 22 33", "birth": "2012-05-01", "rules_ok": True}).json()
    # пришла второй раз, библиотекарь начал записывать заново: тот же телефон
    r = c.post("/api/readers", json={"last": "Бекова", "first": "Нурай", "phone": "0700-112-233", "rules_ok": True})
    assert r.status_code == 409 and r.json()["error"] == "reader_exists"
    assert r.json()["matches"][0]["ticket"] == first["ticket"]
    # другой телефон, но те же ФИО и дата рождения
    r = c.post("/api/readers", json={"last": "бекова", "first": "нурай", "phone": "0555 000 000", "birth": "2012-05-01", "rules_ok": True})
    assert r.status_code == 409
    # полная тёзка с другой датой рождения: записываем, если подтвердили
    r = c.post("/api/readers", json={"last": "Бекова", "first": "Нурай", "phone": "0555 999 999", "birth": "2010-01-01", "rules_ok": True})
    assert r.status_code == 200
    # читатель помнит прошлые визиты
    items = c.get("/api/readers", params={"q": "асанова"}).json()["items"]
    assert items[0]["visits"] == 3 and items[0]["last_visit"]


def test_whatsapp_remind(c):
    login(c, 1)
    me = c.get("/api/me").json()
    assert "{книги}" in me["remind_text"] and "Саламатсызбы" in me["remind_text"]
    assert c.patch("/api/admin/settings", json={"remind_text": "без списка книг"}).json()["error"] == "remind_need_books"
    assert c.patch("/api/admin/settings", json={"remind_text": "Салам, {имя}! {книги}"}).json()["ok"]
    login(c, LIB)
    late = c.get("/api/loans/active", params={"overdue": 1}).json()[0]
    assert c.post(f"/api/readers/{late['reader']['id']}/remind").json()["marked"] >= 1
    again = [l for l in c.get("/api/loans/active", params={"overdue": 1}).json() if l["id"] == late["id"]][0]
    from server import db
    assert again["reminded"] == db.today().isoformat()


def test_real_branches_and_rename(c):
    login(c, 1)
    ids = [d["id"] for d in c.get("/api/depts").json()]
    assert ids == ["abon", "hall", "nur", "smu", "hosp", "village", "youth", "kids", "mobile", "cat"]
    assert c.patch("/api/admin/depts/nur", json={"name_kg": "«Нур Келечек» филиалы", "name_ru": " "}).json()["error"] == "name_required"
    assert c.patch("/api/admin/depts/nur", json={"name_kg": "Нур-Келечек", "desc_ru": "Микрорайон"}).json()["ok"]
    d = [x for x in c.get("/api/depts").json() if x["id"] == "nur"][0]
    assert d["name_kg"] == "Нур-Келечек" and d["desc_ru"] == "Микрорайон" and d["books"] == 1
    login(c, 6)  # библиотекарь филиала видит только свой филиал
    assert [l["book"]["dept"] for l in c.get("/api/loans/active").json()] == ["nur"]
