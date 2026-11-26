"""Замер скорости Окурмана.
Запуск:  python tools/speed.py
1) Обычная база (демо) и большая база (50 000 книг, 15 000 читателей, 120 000 выдач).
2) Для каждой: время ответа сервера на частые действия (по 100 запросов, медиана и 95-й процентиль),
   10 компьютеров одновременно, и время в браузере: открыть страницу, войти, выдать книгу, принять книгу."""
import datetime as dt
import os
import random
import shutil
import socket
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import json
import http.cookiejar

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from server import db as dbm  # noqa: E402


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def make_big(path):
    con = sqlite3.connect(path)
    rnd = random.Random(1)
    depts = [r[0] for r in con.execute("SELECT id FROM depts WHERE issues=1")]
    words = "Ак кеме Жамийла Манас Ажар Кең-Суу Сынган кылыч Делбирим Ырлар Жомоктор Тарых Сөздүк Война мир Сказки Повести Рассказы Стихи Белый пароход".split()
    authors = "Айтматов Ч.|Сыдыкбеков Т.|Баялинов К.|Толстой Л.|Пушкин А.|Касымбеков Т.|Жусупов К.|Носов Н.|Чехов А.|Абай".split("|")
    books = []
    for i in range(50000):
        inv = f"{100000 + i}"
        t = " ".join(rnd.sample(words, 2)); a = rnd.choice(authors)
        books.append((inv, t, a, rnd.randint(1960, 2025), rnd.choice(["kg", "ru", "uz"]), rnd.choice(["adult", "kid"]),
                      rnd.choice(depts), dbm.book_search_text({"inv": inv, "title": t, "author": a})))
    con.executemany("INSERT INTO books(inv,title,author,year,lang,aud,dept,search) VALUES(?,?,?,?,?,?,?,?)", books)
    lasts = "Асанов Токтосунов Каримов Мамытов Юсупов Осмонов Бекова Сыдыкова Жумабаев Алиев Ниязов Сатаров".split()
    firsts = "Айгерим Нурлан Зарина Эрлан Алишер Гүлнара Бакыт Айпери Азамат Мээрим Бектур Жибек".split()
    readers = []
    y = dt.date.today().year
    for i in range(15000):
        last, first = rnd.choice(lasts), rnd.choice(firsts)
        ticket = f"{5000 + i}/{y}"
        phone = f"0{rnd.choice([555, 700, 772, 707])}{rnd.randint(100000, 999999)}"
        readers.append((ticket, 5000 + i, last, first, phone, phone, (dt.date.today() - dt.timedelta(days=rnd.randint(0, 900))).isoformat(),
                        dbm.reader_search_text({"last": last, "first": first, "ticket": ticket})))
    con.executemany("INSERT INTO readers(ticket,ticket_no,last,first,phone,phone_digits,registered,search) VALUES(?,?,?,?,?,?,?,?)", readers)
    rmin, rmax = con.execute("SELECT MIN(id),MAX(id) FROM readers").fetchone()
    loans, today = [], dt.date.today()
    for i in range(120000):
        issued = today - dt.timedelta(days=rnd.randint(20, 1000))
        loans.append((rnd.randint(rmin, rmax), f"{100000 + rnd.randrange(50000)}", issued.isoformat(), (issued + dt.timedelta(days=14)).isoformat(),
                      (issued + dt.timedelta(days=rnd.randint(1, 20))).isoformat(), "passport", str(rnd.randint(1, 60)), 1, 1, issued.isoformat()))
    con.executemany("INSERT INTO loans(reader_id,inv,issued,due,returned,pledge_type,cell,issued_by,returned_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)", loans)
    active = rnd.sample(range(50000), 3000)  # 3000 книг сейчас на руках, часть просрочена
    for k, b in enumerate(active):
        issued = today - dt.timedelta(days=rnd.randint(0, 40))
        con.execute("INSERT INTO loans(reader_id,inv,issued,due,pledge_type,cell,issued_by,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (rnd.randint(rmin, rmax), f"{100000 + b}", issued.isoformat(), (issued + dt.timedelta(days=14)).isoformat(), "passport", str(k % 60), 2, issued.isoformat()))
    con.commit(); con.execute("ANALYZE"); con.close()


def start(big):
    data = tempfile.mkdtemp(prefix="okspeed-")
    port = free_port()
    env = dict(os.environ, OKURMAN_DATA=data, OKURMAN_PORT=str(port), OKURMAN_HOST="127.0.0.1")
    subprocess.run([sys.executable, "-m", "server.seed"], cwd=ROOT, env=env, check=True, capture_output=True)
    if big:
        make_big(os.path.join(data, "okurman.db"))
    p = subprocess.Popen([sys.executable, "-c", "from server.main import run; run()"], cwd=ROOT, env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(80):
        try:
            socket.create_connection(("127.0.0.1", port), 0.3).close(); break
        except OSError:
            time.sleep(0.2)
    return p, port, data


class Client:
    def __init__(self, base, code):
        self.base = base
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.call("/api/login", {"code": code})

    def call(self, path, body=None, method=None):
        data = json.dumps(body).encode() if body is not None else None
        path = urllib.parse.quote(path, safe="/?=&")
        req = urllib.request.Request(self.base + path, data=data, method=method or ("POST" if data else "GET"),
                                     headers={"Content-Type": "application/json"} if data else {})
        t = time.perf_counter()
        with self.op.open(req) as r:
            out = r.read()
        return (time.perf_counter() - t) * 1000, out


def pct(xs, p):
    xs = sorted(xs); return xs[min(len(xs) - 1, int(len(xs) * p))]


def bench_api(port, label):
    base = f"http://127.0.0.1:{port}"
    c = Client(base, "735142")
    t0 = dt.date.today()
    tests = [
        ("Поиск читателя по фамилии", "/api/readers?q=асан&limit=6"),
        ("Поиск читателя по телефону", "/api/readers?q=0555&limit=6"),
        ("Поиск книги по названию", "/api/books?q=манас&limit=8"),
        ("Поиск книги по номеру", "/api/books?q=1234&limit=8"),
        ("Книги на руках (приём)", "/api/loans/active?dept=abon&limit=8"),
        ("Список должников", "/api/loans/active?overdue=1&dept=abon&limit=500"),
        ("Счётчики на главной", "/api/stats?dept=abon"),
        ("Отчёт за месяц", f"/api/reports?frm={t0.replace(day=1).isoformat()}&to={t0.isoformat()}"),
        ("Отчёт за год", f"/api/reports?frm={(t0 - dt.timedelta(days=365)).isoformat()}&to={t0.isoformat()}"),
    ]
    rows = []
    for name, url in tests:
        c.call(url)
        n = 30 if "Отчёт" in name else 100
        ts = [c.call(url)[0] for _ in range(n)]
        rows.append((name, statistics.median(ts), pct(ts, .95)))
    # выдача + приём (запись в базу)
    readers = json.loads(c.call("/api/readers?recent=1&limit=1")[1])["items"]
    free = [b for b in json.loads(c.call("/api/books?dept=abon&limit=200")[1])["items"] if not b.get("out")]
    wr = []
    for b in free[:40]:
        ms1, out = c.call("/api/loans", {"reader_id": readers[0]["id"], "inv": b["inv"], "pledge_type": "passport", "cell": "5", "term": 14})
        lid = json.loads(out)["id"]
        ms2, _ = c.call(f"/api/loans/{lid}/return", {})
        wr.append(ms1 + ms2)
    rows.append(("Выдать + принять книгу (запись)", statistics.median(wr), pct(wr, .95)))
    # 10 компьютеров одновременно ищут и открывают главную
    lat, errs = [], []

    def worker():
        cl = Client(base, "482615")
        for _ in range(30):
            for u in ("/api/readers?q=кар&limit=6", "/api/books?q=ак&limit=8", "/api/stats"):
                try:
                    lat.append(cl.call(u)[0])
                except Exception as e:  # noqa: BLE001
                    errs.append(str(e))
    from server import main as _m  # noqa: F401
    th = [threading.Thread(target=worker) for _ in range(10)]
    t = time.perf_counter(); [x.start() for x in th]; [x.join() for x in th]; total = time.perf_counter() - t
    rows.append((f"10 компьютеров сразу ({len(lat)} запросов за {total:.1f} с)", statistics.median(lat), pct(lat, .95)))
    return rows, len(errs)


def bench_browser(port):
    from playwright.sync_api import sync_playwright
    base = f"http://127.0.0.1:{port}/"
    res = {}
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(viewport={"width": 1366, "height": 800})
        t = time.perf_counter(); pg.goto(base); pg.wait_for_selector("#pinbox .key"); res["Открыть страницу (первый раз)"] = (time.perf_counter() - t) * 1000
        nav = pg.evaluate("JSON.stringify(performance.getEntriesByType('navigation')[0])")
        size = pg.evaluate("performance.getEntriesByType('resource').reduce((s,r)=>s+(r.transferSize||r.encodedBodySize||0),0)") + json.loads(nav).get("transferSize", 0)
        res["_size"] = size
        for ch in "17078":
            pg.click(f'#pinbox [data-act="key"][data-n="{ch}"]')
        t = time.perf_counter(); pg.click('#pinbox [data-act="key"][data-n="2"]'); pg.wait_for_selector("#v-home .tiles"); res["Вход: от последней цифры до главной"] = (time.perf_counter() - t) * 1000
        pg.click('#v-home [data-act="start-issue"]'); pg.wait_for_selector("#iq")
        t = time.perf_counter(); pg.fill("#iq", "Асанова"); pg.wait_for_selector('#iRes [data-act="iss-reader"]'); res["Выдача: найти читателя"] = (time.perf_counter() - t) * 1000
        pg.wait_for_timeout(300); pg.click('#iRes [data-act="iss-reader"]'); pg.wait_for_selector("#ib")
        t = time.perf_counter(); pg.fill("#ib", "Айтматов"); pg.wait_for_selector('#bRes [data-act="iss-book"]'); res["Выдача: найти книгу"] = (time.perf_counter() - t) * 1000
        pg.wait_for_timeout(300); pg.click('#bRes [data-act="iss-book"]'); pg.wait_for_selector("#icell")
        pg.click('#v-issue [data-act="ptype"]'); pg.fill("#icell", "4"); pg.dispatch_event("#icell", "input"); pg.click("#i3next")
        pg.wait_for_selector('[data-act="iss-confirm"]')
        t = time.perf_counter(); pg.click('[data-act="iss-confirm"]'); pg.wait_for_selector("#v-issue .done"); res["Выдача: «Да, выдать» до «Книга выдана»"] = (time.perf_counter() - t) * 1000
        pg.click('#v-issue [data-act="home"]'); pg.wait_for_selector('#v-home [data-act="start-return"]')
        t = time.perf_counter(); pg.click('#v-home [data-act="start-return"]'); pg.wait_for_selector('#rRes [data-act="ret-pick"]'); res["Приём: открыть список книг на руках"] = (time.perf_counter() - t) * 1000
        pg.wait_for_timeout(300); pg.click('#rRes [data-act="ret-pick"]'); pg.wait_for_selector('[data-act="ret-confirm"]')
        t = time.perf_counter(); pg.click('[data-act="ret-confirm"]'); pg.wait_for_selector("#v-return .done"); res["Приём: «Принять» до «Книга принята»"] = (time.perf_counter() - t) * 1000
        t = time.perf_counter(); pg.evaluate("go('debtors')"); pg.wait_for_selector("#v-debtors .stats"); res["Открыть «Должники»"] = (time.perf_counter() - t) * 1000
        br.close()
    return res


def main():
    for big in (False, True):
        label = "БОЛЬШАЯ база: 50 000 книг, 15 000 читателей, 123 000 выдач" if big else "Обычная база (демо-данные)"
        t = time.perf_counter()
        p, port, data = start(big)
        prep = time.perf_counter() - t
        try:
            rows, errs = bench_api(port, label)
            br = bench_browser(port)
            dbsize = os.path.getsize(os.path.join(data, "okurman.db"))
        finally:
            p.terminate(); p.wait()
            shutil.rmtree(data, ignore_errors=True)
        print(f"\n=== {label} (подготовка {prep:.0f} с, файл базы {dbsize / 1e6:.1f} МБ) ===")
        print("Сервер (мс):  медиана | 95% запросов быстрее")
        for name, med, p95 in rows:
            print(f"  {name:<52} {med:7.1f} | {p95:7.1f}")
        print(f"  ошибок при одновременной работе: {errs}")
        print("Браузер (мс, вместе с отрисовкой экрана):")
        for k, v in br.items():
            if not k.startswith("_"):
                print(f"  {k:<52} {v:7.0f}")
        print(f"  размер страницы со шрифтами: {br['_size'] / 1024:.0f} КБ")


if __name__ == "__main__":
    main()
