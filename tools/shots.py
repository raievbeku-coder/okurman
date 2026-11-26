"""Скриншоты всех главных экранов для проверки дизайна.
Запуск:  python tools/shots.py <папка_для_картинок>
Каждый прогон: новая демо-база во временной папке, свой сервер, 4 вида (1366/390 x светлая/тёмная) + кыргызский 1366."""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "shots")
VIEWS = [("1366", 1366, 800, "light", "ru"), ("1366", 1366, 800, "dark", "ru"),
         ("390", 390, 844, "light", "ru"), ("390", 390, 844, "dark", "ru"), ("1366", 1366, 800, "light", "kg")]


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def start_server():
    data = tempfile.mkdtemp(prefix="okshots-")
    port = free_port()
    env = dict(os.environ, OKURMAN_DATA=data, OKURMAN_PORT=str(port), OKURMAN_HOST="127.0.0.1")
    subprocess.run([sys.executable, "-m", "server.seed"], cwd=ROOT, env=env, check=True, capture_output=True)
    p = subprocess.Popen([sys.executable, "-c", "from server.main import run; run()"], cwd=ROOT, env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            socket.create_connection(("127.0.0.1", port), 0.3).close(); break
        except OSError:
            time.sleep(0.2)
    return p, port, data


def run_view(pw, tag, w, h, scheme, lang):
    proc, port, data = start_server()
    base = f"http://127.0.0.1:{port}/"
    d = os.path.join(OUT, f"{tag}-{scheme}-{lang}")
    os.makedirs(d, exist_ok=True)
    br = pw.chromium.launch()
    ctx = br.new_context(viewport={"width": w, "height": h}, color_scheme=scheme, reduced_motion="reduce",
                         device_scale_factor=1)
    ctx.add_init_script(f"try{{localStorage.setItem('okurman-prefs',JSON.stringify({{lang:'{lang}',size:1}}))}}catch(e){{}}")
    pg = ctx.new_page()
    n = [0]

    def shot(name):
        pg.wait_for_timeout(350)
        n[0] += 1
        pg.screenshot(path=os.path.join(d, f"{n[0]:02d}-{name}.png"), full_page=True)

    def login(code):
        for ch in code:
            pg.click(f'#pinbox [data-act="key"][data-n="{ch}"]')
        pg.wait_for_selector("#v-home .tiles", timeout=8000)

    def nav(v):
        b = pg.query_selector(f'#nav [data-view="{v}"]')
        if b and b.is_visible():
            b.click()
        else:
            pg.evaluate(f"go('{v}')")
        pg.wait_for_timeout(500)

    pg.goto(base)
    pg.wait_for_selector("#pinbox")
    shot("login")
    for ch in "12":
        pg.click(f'#pinbox [data-act="key"][data-n="{ch}"]')
    shot("login-typing")
    pg.click('#pinbox [data-act="key-del"]'); pg.click('#pinbox [data-act="key-del"]')
    for ch in "999999":
        pg.click(f'#pinbox [data-act="key"][data-n="{ch}"]')
    pg.wait_for_timeout(600)
    shot("login-error")
    login("735142")
    shot("home-librarian")

    # выдача
    pg.click('#v-home [data-act="start-issue"]')
    pg.wait_for_selector("#iq")
    shot("issue-1-reader")
    pg.fill("#iq", "Асанова"); pg.wait_for_selector('#iRes [data-act="iss-reader"]')
    shot("issue-1-found")
    pg.click('#iRes [data-act="iss-reader"]')
    pg.wait_for_selector("#ib")
    pg.fill("#ib", "Айтматов"); pg.wait_for_selector("#bRes .bigrow")
    shot("issue-2-book")
    pg.click('#bRes [data-act="iss-book"]')
    pg.wait_for_selector("#icell")
    shot("issue-3-pledge-empty")
    pg.click("#i3next")
    shot("issue-3-errors")
    pg.click('#v-issue [data-act="ptype"]')
    pg.fill("#icell", "12"); pg.dispatch_event("#icell", "input")
    shot("issue-3-pledge")
    pg.click("#i3next")
    pg.wait_for_selector('[data-act="iss-confirm"]')
    shot("issue-4-check")
    pg.click('[data-act="iss-confirm"]')
    pg.wait_for_selector("#v-issue .done")
    shot("issue-5-done")

    # приём
    pg.click('#v-issue [data-act="home"]')
    pg.wait_for_selector('#v-home [data-act="start-return"]')
    pg.click('#v-home [data-act="start-return"]')
    pg.wait_for_selector('#rRes [data-act="ret-pick"]')
    shot("return-1-find")
    pg.click('#rRes [data-act="ret-pick"]')
    pg.wait_for_selector('[data-act="ret-confirm"]')
    shot("return-2-check")
    pg.click('[data-act="ret-confirm"]')
    pg.wait_for_selector("#v-return .done")
    shot("return-3-done")

    for v in ["readers", "debtors", "catalog"]:
        nav(v)
        shot(v)
        if v == "debtors":
            ext = pg.query_selector('#v-debtors [data-act="extend"]')
            if ext:
                ext.click(); pg.wait_for_selector("#toast:not([hidden])"); shot("debtors-toast")
    # карточка читателя
    nav("readers")
    first = pg.query_selector('#v-readers [data-act="open-reader"], #v-readers .bigrow, #v-readers .lrow[data-id]')
    if first:
        first.click(); pg.wait_for_timeout(600); shot("reader-card")

    # админ
    pg.click('[data-act="logout"]')
    pg.wait_for_selector("#pinbox")
    login("482615")
    shot("home-admin")
    nav("admin")
    shot("admin")
    nav("reports")
    pg.wait_for_timeout(800)
    shot("reports")
    br.close()
    proc.terminate(); proc.wait()
    shutil.rmtree(data, ignore_errors=True)
    print("ok", d)


if __name__ == "__main__":
    only = sys.argv[2:] or None
    with sync_playwright() as pw:
        for v in VIEWS:
            key = f"{v[0]}-{v[3]}-{v[4]}"
            if only and key not in only:
                continue
            run_view(pw, *v)
