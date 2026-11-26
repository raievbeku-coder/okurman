"""Проверка через настоящий экран (как это делает человек): Асель добавляет сотрудника,
выдаёт код, сотрудник входит, Асель удаляет учётную запись, старый код больше не открывает программу.
Запуск:  python tools/ui_staff_cycle.py [сколько_раз] [папка_для_скриншотов]"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright  # noqa: E402

from shots import start_server  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 30
OUT = sys.argv[2] if len(sys.argv) > 2 else None
ZAMIRA = "735142"


def main():
    proc, port, data = start_server()
    base = f"http://127.0.0.1:{port}/"
    ok = 0
    t0 = time.time()
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(viewport={"width": 1366, "height": 900})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(base)

        def shot(name):
            if OUT:
                os.makedirs(OUT, exist_ok=True)
                pg.wait_for_timeout(300)
                pg.screenshot(path=os.path.join(OUT, name + ".png"), full_page=True)

        def enter(code):
            pg.wait_for_selector("#pinbox")
            for ch in code:
                pg.click(f'#pinbox [data-act="key"][data-n="{ch}"]')

        def login(code):
            enter(code)
            pg.wait_for_selector("#v-home .tiles", timeout=8000)

        def logout():
            pg.click('[data-act="logout"]')
            pg.wait_for_selector("#pinbox")

        def open_admin():
            pg.evaluate("go('admin')")
            pg.wait_for_selector('#v-admin [data-act="staff-add"]')

        def row(name):
            return pg.locator("#v-admin .lrow.sr", has_text=name).first

        login(ZAMIRA)
        assert pg.evaluate("S.me.role") == "admin" and pg.evaluate("S.dept") == "abon"
        shot("01-zamira-home")
        open_admin()
        shot("02-zamira-admin")
        depts = pg.evaluate("S.depts.filter(d=>d.issues).map(d=>d.id)")
        for i in range(N):
            name = f"Сынак Кызматкер {i + 1}"
            dept = depts[i % len(depts)]
            # 1) добавить сотрудника, код придумывает программа
            pg.click('#v-admin [data-act="staff-add"]')
            pg.fill("#sName", name)
            pg.select_option("#sDept", dept)
            pg.click('#fStaff [data-act="gen-code"]')
            code = pg.input_value("#sPin")
            assert len(code) == 6 and code.isdigit(), code
            if i == 0:
                shot("03-add-staff-form")
            pg.click('#fStaff button[type="submit"]')
            row(name).wait_for()
            if i == 0:
                shot("04-staff-added")
            # 2) новый сотрудник входит своим кодом
            logout()
            login(code)
            me = pg.evaluate("[S.me.name,S.me.dept,S.me.role]")
            assert me == [name, dept, "lib"], me
            assert pg.locator('#nav [data-view="admin"]').count() == 0  # управления у него нет
            if i == 0:
                shot("05-new-staff-home")
            logout()
            # 3) Асель удаляет учётную запись
            login(ZAMIRA)
            open_admin()
            row(name).locator('[data-act="staff-edit"]').click()
            pg.click('#v-admin [data-act="staff-del-ask"]')
            if i == 0:
                shot("06-delete-confirm")
            pg.click('#v-admin [data-act="staff-del-yes"]')
            row(name).wait_for(state="detached")  # строка исчезла из списка
            assert "удалена" in (pg.text_content("#toast") or "")
            assert row(name).count() == 0, pg.text_content("#toast")
            if i == 0:
                shot("07-deleted")
            # 4) старый код не открывает программу
            logout()
            enter(code)
            for _ in range(50):  # ждём сообщение «код неверный»
                if (pg.text_content("#pinerr") or "").strip():
                    break
                pg.wait_for_timeout(100)
            assert (pg.text_content("#pinerr") or "").strip()
            assert pg.evaluate("S.me") is None
            if i == 0:
                shot("08-old-code-refused")
            login(ZAMIRA)
            open_admin()
            ok += 1
            print(f"цикл {i + 1}: добавлен, вошёл, удалён, код закрыт — ок ({dept}, код {code[:2]}****)", flush=True)

        # 5) дать полный доступ через экран и проверить
        pg.click('#v-admin [data-act="staff-add"]')
        pg.fill("#sName", "Толук Мүмкүнчүлүк")
        pg.select_option("#sDept", "kids")
        pg.click('#fStaff [data-act="gen-code"]')
        code = pg.input_value("#sPin")
        pg.click('#fStaff button[type="submit"]')
        row("Толук Мүмкүнчүлүк").locator('[data-act="staff-edit"]').click()
        pg.click('#v-admin [data-act="staff-role"][data-v="admin"]')
        pg.locator("#v-admin .lrow.sr", has_text="Толук Мүмкүнчүлүк").locator(".fullacc").wait_for()
        shot("09-full-access-given")
        logout()
        login(code)
        assert pg.evaluate("[S.me.role,S.dept]") == ["admin", "kids"]
        open_admin()  # у неё теперь есть управление
        shot("10-new-admin-sees-admin")
        logout()
        br.close()
        if errors:
            raise SystemExit("Ошибки на странице: " + "; ".join(errors))
    proc.terminate()
    proc.wait()
    print(f"Готово: {ok} из {N} циклов прошли, плюс выдача полного доступа. Время {time.time() - t0:.0f} с.")


if __name__ == "__main__":
    main()
