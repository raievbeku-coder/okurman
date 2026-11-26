"""Полный доступ у Жумабаевой Асель и полный цикл учётной записи сотрудника:
добавить → войти своим кодом → работать → удалить → код больше не открывает программу.
Цикл повторяется 30 раз, чтобы проверить, что ничего не ломается и коды не путаются."""
import random

import pytest

from test_api import LIB, c, login  # noqa: F401

ZAMIRA = 2


@pytest.fixture(autouse=True)
def reset_ip_limit():
    from server import main
    main._fails.clear()
    yield
    main._fails.clear()


def relogin(c, code):
    from server import main
    c.post("/api/logout")
    main._fails.clear()
    return c.post("/api/login", json={"code": code})


def test_zamira_has_full_access(c):
    login(c, ZAMIRA)
    me = c.get("/api/me").json()["user"]
    assert me["role"] == "admin" and me["dept"] == "abon"
    for url in ["/api/admin/staff", "/api/admin/logs", "/api/admin/settings", "/api/reports", "/api/admin/health"]:
        assert c.get(url).status_code == 200, url
    # видит все отделы, но может работать и на абонементе
    assert len(c.get("/api/loans/active", params={"dept": "all"}).json()) > len(c.get("/api/loans/active", params={"dept": "abon"}).json())
    l = c.post("/api/loans", json={"reader_id": 1, "inv": "004513", "pledge_type": "passport", "cell": "3", "term": 14}).json()
    assert l.get("id") and l["due"] > l["issued"]  # выдаёт книги как обычный библиотекарь


def test_staff_cycle_30_times(c):
    login(c, ZAMIRA)
    depts = [d["id"] for d in c.get("/api/depts").json() if d["issues"]]
    rnd = random.Random(7)
    used = {"482615", "735142", "300303", "400404", "500505", "600606", "710710"}
    for i in range(30):
        code = f"{rnd.randint(100000, 999999)}"
        while code in used:
            code = f"{rnd.randint(100000, 999999)}"
        used.add(code)
        dept = depts[i % len(depts)]
        name = f"Тестова Сотрудница {i + 1}"
        # 1) Асель добавляет сотрудника и выдаёт ему код
        s = c.post("/api/admin/staff", json={"name": name, "role": "lib", "dept": dept, "pin": code})
        assert s.status_code == 200, s.text
        sid = s.json()["id"]
        assert any(x["id"] == sid for x in c.get("/api/admin/staff").json())
        # 2) новый сотрудник входит своим кодом и попадает в свой отдел
        assert relogin(c, code).status_code == 200
        me = c.get("/api/me").json()["user"]
        assert me["id"] == sid and me["name"] == name and me["dept"] == dept and me["role"] == "lib"
        assert c.get("/api/admin/staff").status_code == 403  # управление ему закрыто
        assert all(l["book"]["dept"] == dept for l in c.get("/api/loans/active", params={"dept": "all"}).json())
        if i % 5 == 0:  # каждый пятый успевает записать читателя
            r = c.post("/api/readers", json={"last": f"Читатель{i}", "first": "Тест", "phone": f"0555{i:06d}", "rules_ok": True})
            assert r.status_code == 200
        # 3) Асель удаляет учётную запись
        assert relogin(c, "735142").status_code == 200
        assert c.delete(f"/api/admin/staff/{sid}").json()["ok"]
        assert not any(x["id"] == sid for x in c.get("/api/admin/staff").json())
        assert c.delete(f"/api/admin/staff/{sid}").status_code == 404  # второй раз удалить нечего
        # 4) старым кодом войти нельзя
        r = relogin(c, code)
        assert r.status_code != 200 and r.json()["error"] == "wrong_pin"
        assert relogin(c, "735142").status_code == 200
        # 5) освободившийся код можно отдать другому человеку
        if i % 10 == 9:
            s2 = c.post("/api/admin/staff", json={"name": f"Новая {i}", "role": "lib", "dept": dept, "pin": code}).json()
            assert relogin(c, code).status_code == 200 and c.get("/api/me").json()["user"]["id"] == s2["id"]
            assert relogin(c, "735142").status_code == 200
            assert c.delete(f"/api/admin/staff/{s2['id']}").json()["ok"]
    # журнал сохранил все действия удалённых сотрудников с их именами
    logs = c.get("/api/admin/logs", params={"limit": 2000}).json()
    assert sum(1 for g in logs if g["type"] == "staff_deleted") == 33
    assert any(g["staff"] == "Тестова Сотрудница 1" and g["type"] == "login" for g in logs)
    assert c.get("/api/admin/health").json()["integrity"] == "ok"


def test_give_and_take_full_access(c):
    login(c, ZAMIRA)
    s = c.post("/api/admin/staff", json={"name": "Асанова Нуриза", "role": "lib", "dept": "kids", "pin": "482913"}).json()
    assert relogin(c, "482913").status_code == 200
    assert c.get("/api/reports").status_code == 403
    relogin(c, "735142")
    r = c.patch(f"/api/admin/staff/{s['id']}", json={"role": "admin"}).json()
    assert r["role"] == "admin" and r["dept"] == "kids"
    assert relogin(c, "482913").status_code == 200
    assert c.get("/api/reports").status_code == 200  # теперь у неё полный доступ
    # она может добавить своего сотрудника, и он сразу работает
    n = c.post("/api/admin/staff", json={"name": "Жаңы Китепканачы", "role": "lib", "dept": "kids", "pin": "350271"})
    assert n.status_code == 200
    assert relogin(c, "350271").status_code == 200 and c.get("/api/me").json()["user"]["dept"] == "kids"
    relogin(c, "735142")
    assert c.patch(f"/api/admin/staff/{s['id']}", json={"role": "lib"}).json()["role"] == "lib"
    assert relogin(c, "482913").status_code == 200 and c.get("/api/reports").status_code == 403


def test_admin_safety_rules(c):
    login(c, ZAMIRA)
    me = c.get("/api/me").json()["user"]["id"]
    assert c.patch(f"/api/admin/staff/{me}", json={"role": "lib"}).json()["error"] == "self_demote"
    assert c.delete(f"/api/admin/staff/{me}").json()["error"] == "self_delete"
    # Асель удаляет Бермет: остаётся одна с полным доступом, и её саму снять уже некому
    assert c.delete("/api/admin/staff/1").json()["ok"]
    relogin(c, "482615")
    assert c.get("/api/me").status_code == 401  # удалённая Бермет не входит
    relogin(c, "735142")
    s = c.post("/api/admin/staff", json={"name": "Админ Второй", "role": "admin", "pin": "640517"}).json()
    assert s["role"] == "admin" and s["dept"] is None
    relogin(c, "640517")
    assert c.patch(f"/api/admin/staff/{ZAMIRA}", json={"role": "lib", "dept": "abon"}).json()["role"] == "lib"
    assert c.delete(f"/api/admin/staff/{ZAMIRA}").json()["ok"]
    # в программе всегда остаётся хотя бы один сотрудник с полным доступом
    from server import db
    con = db.connect()
    assert con.execute("SELECT COUNT(*) FROM staff WHERE role='admin' AND active=1 AND deleted IS NULL").fetchone()[0] == 1


def test_librarian_cannot_delete_or_promote(c):
    login(c, LIB)
    assert c.delete("/api/admin/staff/3").status_code == 403
    assert c.patch(f"/api/admin/staff/{LIB}", json={"role": "admin"}).status_code == 403
    assert c.post("/api/admin/staff", json={"name": "X", "role": "admin", "pin": "918273"}).status_code == 403
