"""«Обезьяний» тест: несколько сотрудников одновременно нажимают все кнопки программы в случайном порядке,
пока каждая кнопка не будет нажата не меньше TARGET раз (по умолчанию 1000).
Ищет: ошибки JavaScript на странице, ответы сервера 5xx (сбой сервера), зависания, порчу базы.

Запуск:  python tools/monkey.py [TARGET] [минут_максимум]

Нажатия идут через обработчики программы (как у человека), но без движения мыши — так в сотни раз быстрее.
Правила безопасности: настоящих сотрудников не удаляет, не закрывает и не меняет им доступ —
это делается только с учётными записями «Монки …», которые тест создаёт сам."""
import asyncio
import json
import os
import random
import sqlite3
import sys
import time
import urllib.request
import http.cookiejar

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shots import start_server  # noqa: E402

TARGET = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
MAX_MIN = float(sys.argv[2]) if len(sys.argv) > 2 else 110
LOG = os.environ.get("MONKEY_LOG")
WORKERS = [("735142", "Асель, полный доступ, абонемент"), ("710710", "Айпери, абонемент"),
           ("300303", "Айнура, детская"), ("500505", "Динара, каталогизация"),
           ("482615", "Бермет, главный админ"), ("400404", "Бакыт, читальный зал")]

MONKEY_JS = r"""
() => {
if (window.__monkey) return 'ready';
const C = {};            // нажатия по кнопкам
const TGT = __TARGET__;
const sleep = ms => new Promise(r => setTimeout(r, ms));
let inflight = 0;
const of = window.fetch;
window.fetch = (...a) => { inflight++; return of(...a).finally(() => inflight--); };
// ссылки (WhatsApp, скачать Excel, копия базы) — обработчик программы срабатывает, но новая вкладка не открывается
window.addEventListener('click', e => { const a = e.target.closest && e.target.closest('a[href]'); if (a) e.preventDefault(); });
const SPLIT = {key:'n', size:'n', term:'n', ptype:'v', 'adm-tab':'v', 'leave-reason':'v', 'staff-role':'v', 'rp-preset':'v', fl:'v', fa:'v', 'iss-goto':'n'};
const visible = el => { if (el.disabled) return false; if (el.closest('[hidden]')) return false; const r = el.getClientRects(); return r.length > 0; };
const keyOf = el => {
  if (el.tagName === 'SELECT') return 'select:' + (el.id || (el.dataset.staffDept ? 'staff-dept' : 'other'));
  if (el.dataset.view) return 'view:' + el.dataset.view;
  if (el.dataset.lang) return 'lang:' + el.dataset.lang;
  const act = el.dataset.act;
  if (act) { const s = SPLIT[act]; return act + (s && el.dataset[s] !== undefined ? ':' + el.dataset[s] : ''); }
  if (el.type === 'submit') { const f = el.closest('form'); return 'submit:' + (f ? (f.id || (f.dataset.deptForm ? 'dept-edit' : 'form')) : 'x'); }
  return null;
};
const rowName = el => { const r = el.closest('.lrow'); const b = r && r.querySelector('b'); return b ? b.textContent : ''; };
const tempRow = el => rowName(el).startsWith('Монки');
const rnd = a => a[Math.floor(Math.random() * a.length)];
const QUERIES = ['', 'а', 'ас', 'Асанова', 'Айтматов', '0045', '2581', '0555', 'манас', 'ак кеме', 'zz', "x'); DROP", '<b>', '7', '00', 'жамийла', 'Каримова', 'Пушкин'];
const setVal = (id, v) => { const e = document.getElementById(id); if (!e || !visible(e)) return; e.value = v; e.dispatchEvent(new Event('input', {bubbles: true})); };
let made = {dept: 0, n: 0};
function fillForm(f) {
  const id = f.id, n = ++made.n, ok = Math.random() < 0.8;
  if (id === 'fReader') {
    setVal('fLast', ok ? rnd(['Монкиева', 'Асанова', 'Тестов', 'Бекова']) : '');
    setVal('fFirst', ok ? rnd(['Айгерим', 'Нурлан', 'Алия']) : '');
    setVal('fPhone', Math.random() < 0.25 ? '0555 00 11 21' : '07' + String(10000000 + Math.floor(Math.random() * 89999999)));
    const r = document.getElementById('fRules'); if (r && visible(r) && Math.random() < 0.85) r.checked = true;
  } else if (id === 'fStaff') {
    setVal('sName', ok ? 'Монки ' + n : '');
    setVal('sPin', String(100000 + Math.floor(Math.random() * 899999)));
    const s = document.getElementById('sRole'); if (s) { s.value = Math.random() < 0.2 ? 'admin' : 'lib'; s.dispatchEvent(new Event('change', {bubbles: true})); }
    const d = document.getElementById('sDept'); if (d) { const o = [...d.options].filter(x => !x.disabled); if (o.length) d.value = rnd(o).value; }
  } else if (id === 'fBook') {
    setVal('bInv', ok ? 'M' + Date.now() % 1000000 + n : '');
    setVal('bTitle', ok ? 'Монки китеп ' + n : '');
    setVal('bAuthor', 'Тест А.'); setVal('bYear', String(1990 + n % 30));
  } else if (id === 'fDept') {
    setVal('dName', 'Монки бөлүм ' + n);
  }
}
async function settle() {
  await sleep(0);
  const t0 = performance.now();
  while (inflight > 0) { if (performance.now() - t0 > 8000) return false; await sleep(4); }
  await new Promise(r => requestAnimationFrame(() => r()));
  return true;
}
async function login(code) {
  for (let g = 0; g < 3 && document.getElementById('pinbox') && visible(document.getElementById('pinbox')); g++) {
    const key = n => document.querySelector(`#pinbox [data-act="key"][data-n="${n}"]`);
    const del = () => document.querySelector('#pinbox [data-act="key-del"]');
    if (Math.random() < 0.5) {     // человек ошибся цифрой и стёр (неверный код целиком не набираем: защита от перебора)
      const k = 1 + Math.floor(Math.random() * 5);
      for (let i = 0; i < k; i++) { const n = Math.floor(Math.random() * 10); key(n).click(); C['key:' + n] = (C['key:' + n] || 0) + 1; }
      for (let i = 0; i < k + 1; i++) { del().click(); C['key-del'] = (C['key-del'] || 0) + 1; }
    }
    for (const ch of code) { key(ch).click(); C['key:' + ch] = (C['key:' + ch] || 0) + 1; }
    for (let i = 0; i < 400 && !(typeof S!=='undefined' && S.me); i++) await sleep(10);
    await settle();
  }
}
// ---- сценарии: дойти до глубоких кнопок (выдача до конца, приём, должники), как это делает библиотекарь
const waitFor = async (sel, ms = 3000) => { const t = performance.now(); while (performance.now() - t < ms) { const e = [...document.querySelectorAll(sel)].find(visible); if (e) return e; await sleep(15); } return null; };
async function press(sel, ms) { const e = await waitFor(sel, ms); if (!e) return null; const k = keyOf(e); try { e.click(); } catch (x) { return null; } if (k) C[k] = (C[k] || 0) + 1; await settle(); return e; }
async function flowIssue() {
  if (!(await press('#v-home [data-act="start-issue"]'))) { if (window.go) go('home'); await settle(); if (!(await press('#v-home [data-act="start-issue"]'))) return 'нет плитки'; }
  setVal('iq', Math.random() < 0.5 ? '' : rnd(['ас', 'кар', 'то', '25']));
  if (!(await press('#iRes [data-act="iss-reader"]'))) return 'нет читателя';
  const scope = S.dept && S.dept !== 'all' ? S.dept : '';
  const r = await (await fetch('/api/books?limit=60' + (scope ? '&dept=' + scope : ''))).json();
  const free = (r.items || []).filter(b => !b.out && (!S.me || S.me.role === 'admin' || b.dept === S.me.dept));
  if (!free.length) return 'нет свободных книг';
  setVal('ib', rnd(free).inv);
  if (!(await press('#bRes [data-act="iss-book"]'))) return 'книга не нашлась';
  if (Math.random() < 0.3) await press('[data-act="iss-next"]');                     // забыли залог — должна быть подсказка
  await press('#idocs [data-act="ptype"]:nth-child(' + (1 + Math.floor(Math.random() * 6)) + ')');
  const terms = [...document.querySelectorAll('#v-issue [data-act="term"]')].filter(visible); if (terms.length) { const e = rnd(terms); C[keyOf(e)] = (C[keyOf(e)] || 0) + 1; e.click(); await settle(); }
  setVal('icell', String(1 + Math.floor(Math.random() * 60)));
  if (Math.random() < 0.2) await press('#v-issue [data-act="iss-goto"]');
  if (!(await press('[data-act="iss-next"]'))) return 'нет «Далее»';
  if (Math.random() < 0.15) { await press('[data-act="iss-back"]'); await press('[data-act="iss-next"]'); }
  if (!(await press('[data-act="iss-confirm"]'))) return 'нет «Выдать»';
  if (!(await waitFor('#v-issue .done'))) return 'нет экрана «выдано»';
  const x = Math.random();
  if (x < 0.25) await press('#v-issue [data-act="iss-undo"]');
  else if (x < 0.55) await press('#v-issue [data-act="iss-more"]');
  else await press('#v-issue [data-act="home"]');
  return 'ok';
}
async function flowReturn() {
  if (!(await press('#v-home [data-act="start-return"]'))) { if (window.go) go('home'); await settle(); if (!(await press('#v-home [data-act="start-return"]'))) return 'нет плитки'; }
  if (!(await press('#rRes [data-act="ret-pick"]'))) return 'нечего принимать';
  if (Math.random() < 0.2) { await press('[data-act="ret-back"]'); if (!(await press('#rRes [data-act="ret-pick"]'))) return 'нечего принимать'; }
  if (!(await press('[data-act="ret-confirm"]'))) return 'нет «Принять»';
  if (!(await waitFor('#v-return .done'))) return 'нет экрана «принято»';
  await press(Math.random() < 0.5 ? '#v-return [data-act="start-return"]' : '#v-return [data-act="home"]');
  return 'ok';
}
async function flowDebt() {
  go('debtors'); await settle();
  const k = rnd(['remind', 'extend', 'ret-pick']);
  if (!(await press('#v-debtors [data-act="' + k + '"]', 1500))) return 'нет должников';
  if (k === 'ret-pick') { await press('[data-act="ret-confirm"]'); }
  return 'ok';
}
const FLOW = {};
const BLOCK = new Set(['staff-close', 'staff-del-ask', 'staff-del-yes', 'staff-role', 'name-save', 'pin-save', 'staff-restore', 'select:staff-dept']);
window.__monkey = {
  counts: () => C,
  flows: () => FLOW,
  async run(n, code, global) {
    const errs = [], acts = [];
    let stuck = 0;
    for (let i = 0; i < n; i++) {
      if (!(typeof S!=='undefined' && S.me)) { await login(code); if (!(typeof S!=='undefined' && S.me)) { errs.push('не удалось войти'); await sleep(500); continue; } }
      // сценарий целиком, пока его кнопки нажаты реже других
      const fk = ['iss-confirm', 'ret-confirm', 'extend'].map(k => (global[k] || 0) + (C[k] || 0));
      const issues = S.me && (S.me.role === 'admin' || (dept(S.me.dept) || {}).issues);
      if (issues && Math.random() < (Math.min(...fk) < TGT ? 0.45 : 0.08)) {
        const f = Math.random(); const name = f < 0.5 ? 'выдача' : f < 0.85 ? 'приём' : 'должники';
        const res = await (name === 'выдача' ? flowIssue() : name === 'приём' ? flowReturn() : flowDebt());
        FLOW[name + ': ' + res] = (FLOW[name + ': ' + res] || 0) + 1; acts.push('сценарий ' + name);
        continue;
      }
      // иногда что-то печатаем в поиске или в поле
      if (Math.random() < 0.3) { const ins = [...document.querySelectorAll('#iq,#ib,#rq,#qr,#qc,#icell,#ilast')].filter(visible); if (ins.length) { const e = rnd(ins); setVal(e.id, e.id === 'icell' ? rnd(['', '3', '12', 'A1']) : e.id === 'ilast' ? rnd(['', '12', '1234']) : rnd(QUERIES)); await sleep(Math.random() < 0.3 ? 230 : 0); await settle(); } }
      const cands = [];
      for (const el of document.querySelectorAll('[data-act],[data-view],[data-lang],button[type="submit"],select')) {
        if (!visible(el)) continue;
        if (el.closest('#pinbox')) continue;
        const k = keyOf(el); if (!k) continue;
        if (k === 'logout' && Math.random() < 0.9) continue;          // выход реже, иначе тест в основном входит
        if ((BLOCK.has(k) || BLOCK.has(k.split(':')[0])) && !tempRow(el)) continue;
        if (k === 'submit:fDept' && made.dept >= 3) continue;
        if (k === 'submit:fImport' || k === 'submit:fSetup') continue;
        if (k.startsWith('select:') && el.id === 'impDept') continue;
        cands.push([el, k]);
      }
      if (!cands.length) { stuck++; if (window.go) go('home'); await settle(); continue; }
      // реже нажатые кнопки выбираются чаще: так до каждой доходит очередь
      const w = cands.map(([, k]) => 1 / Math.pow(1 + (global[k] || 0) + (C[k] || 0), 1.6));
      let r = Math.random() * w.reduce((a, b) => a + b, 0), pick = cands[0];
      for (let j = 0; j < cands.length; j++) { r -= w[j]; if (r <= 0) { pick = cands[j]; break; } }
      const [el, k] = pick;
      try {
        if (el.tagName === 'SELECT') {
          const o = [...el.options].filter(x => !x.disabled); if (!o.length) continue;
          el.value = rnd(o).value; el.dispatchEvent(new Event('change', {bubbles: true}));
        } else {
          if (k === 'name-save') setVal('eName', 'Монки ' + (++made.n));
          if (k === 'pin-save') setVal('npin', String(100000 + Math.floor(Math.random() * 899999)));
          if (k.startsWith('submit:')) { const f = el.closest('form'); if (f) fillForm(f); if (k === 'submit:fDept') made.dept++; }
          el.click();
        }
      } catch (e) { errs.push('клик ' + k + ': ' + e.message); }
      C[k] = (C[k] || 0) + 1; acts.push(k);
      if (!(await settle())) errs.push('завис после ' + k);
    }
    return {errs, stuck, acts: acts.slice(-5)};
  }
};
return 'ok';
}
"""


class Api:
    def __init__(self, base, code):
        self.base = base
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.get("/api/login", {"code": code})

    def get(self, path, body=None):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode() if body else None,
                                     headers={"Content-Type": "application/json"} if body else {})
        with self.op.open(req, timeout=30) as r:
            return json.loads(r.read() or b"null")


def check_db(path, api):
    """Проверка, что база цела и цифры сходятся."""
    problems = []
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        problems.append("integrity_check не ok")
    if con.execute("PRAGMA foreign_key_check").fetchall():
        problems.append("нарушены связи между таблицами")
    if con.execute("SELECT COUNT(*) FROM loans WHERE returned IS NOT NULL AND returned < issued").fetchone()[0]:
        problems.append("книга принята раньше, чем выдана")
    if con.execute("SELECT inv FROM loans WHERE returned IS NULL GROUP BY inv HAVING COUNT(*)>1").fetchall():
        problems.append("одна книга выдана дважды")
    if con.execute("SELECT ticket FROM readers GROUP BY ticket HAVING COUNT(*)>1").fetchall():
        problems.append("повторяются номера билетов")
    if not con.execute("SELECT COUNT(*) FROM staff WHERE role='admin' AND active=1 AND deleted IS NULL").fetchone()[0]:
        problems.append("не осталось администратора")
    active = con.execute("SELECT COUNT(*) FROM loans WHERE returned IS NULL").fetchone()[0]
    con.close()
    st = api.get("/api/stats")
    if st["on_hands"] != active:
        problems.append(f"счётчик «на руках» {st['on_hands']} ≠ в базе {active}")
    h = api.get("/api/admin/health")
    if h.get("integrity") != "ok":
        problems.append("проверка базы в программе не ok")
    return problems, active


def log(msg):
    print(msg, flush=True)
    if LOG:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(msg + "\n")


async def main():
    from playwright.async_api import async_playwright
    proc, port, data = start_server()
    base = f"http://127.0.0.1:{port}"
    dbpath = os.path.join(data, "okurman.db")
    log(f"Сервер запущен, цель: каждая кнопка ≥ {TARGET} нажатий, не дольше {MAX_MIN:.0f} мин, сотрудников одновременно: {len(WORKERS)}")
    total = {}
    bugs = []          # (что, где)
    server_err = []
    stuck_total = 0
    t0 = time.time()
    api = Api(base, "482615")
    async with async_playwright() as pw:
        br = await pw.chromium.launch()
        pages = []
        for i, (code, who) in enumerate(WORKERS):
            ctx = await br.new_context(viewport={"width": 1366 if i % 2 == 0 else 390, "height": 900}, reduced_motion="reduce",
                                       accept_downloads=False)
            await ctx.add_init_script(f"try{{localStorage.setItem('okurman-prefs',JSON.stringify({{lang:'{'kg' if i % 3 == 1 else 'ru'}',size:1}}))}}catch(e){{}}")
            await ctx.route("https://**", lambda r: r.abort())       # WhatsApp и прочий интернет не нужен
            pg = await ctx.new_page()
            last = {"k": "-"}
            pg.on("pageerror", lambda e, who=who, last=last: bugs.append((f"JS: {e} | {(e.stack or '').splitlines()[1:4]}", f"{who}, после «{last['k']}»")))
            pg.on("response", lambda r, who=who, last=last: server_err.append((r.status, r.url.replace(base, ""), who, last["k"])) if r.status >= 500 else None)
            pg.on("popup", lambda p: asyncio.ensure_future(p.close()))
            await pg.goto(base + "/")
            await pg.wait_for_selector("#pinbox")
            await pg.evaluate(MONKEY_JS.replace("__TARGET__", str(TARGET)))
            pages.append((pg, code, who, last))

        async def worker(pg, code, who, last):
            nonlocal stuck_total
            while True:
                if time.time() - t0 > MAX_MIN * 60:
                    return
                if total and min(total.values()) >= TARGET:
                    return
                try:
                    res = await pg.evaluate("([n,c,g]) => __monkey.run(n,c,g)", [60, code, total])
                except Exception as e:  # noqa: BLE001  страница перезагрузилась или упала
                    bugs.append((f"сбой страницы: {str(e)[:200]}", who))
                    await pg.goto(base + "/")
                    await pg.wait_for_selector("#pinbox")
                    await pg.evaluate(MONKEY_JS.replace("__TARGET__", str(TARGET)))
                    continue
                if res["acts"]:
                    last["k"] = res["acts"][-1]
                for e in res["errs"]:
                    bugs.append((e, who))
                stuck_total += res["stuck"]
                c = await pg.evaluate("__monkey.counts()")
                pg_counts[who] = c
                pg_flows[who] = await pg.evaluate("__monkey.flows()")
                agg = {}
                for cc in pg_counts.values():
                    for k, v in cc.items():
                        agg[k] = agg.get(k, 0) + v
                total.clear(); total.update(agg)

        pg_counts = {}
        pg_flows = {}

        async def watcher():
            nxt = time.time() + 60
            while True:
                await asyncio.sleep(5)
                done = all(t.done() for t in tasks)
                if time.time() >= nxt or done:
                    nxt = time.time() + 60
                    probs, active = await asyncio.to_thread(check_db, dbpath, api)
                    for p in probs:
                        bugs.append((f"БАЗА: {p}", "проверка"))
                    low = sorted(total.items(), key=lambda kv: kv[1])[:4]
                    log(f"[{(time.time() - t0) / 60:5.1f} мин] нажатий {sum(total.values()):>7}, кнопок {len(total)}, "
                        f"меньше всего: {', '.join(f'{k}={v}' for k, v in low)} | на руках {active} | ошибок JS/сервера/базы: "
                        f"{len(bugs)}/{len(server_err)}")
                if done:
                    return

        tasks = [asyncio.ensure_future(worker(*p)) for p in pages]
        await asyncio.gather(*tasks, watcher())
        await br.close()
    flows = {}
    for ff in pg_flows.values():
        for k, v in ff.items():
            flows[k] = flows.get(k, 0) + v
    probs, active = check_db(dbpath, api)
    proc.terminate()
    proc.wait()
    mins = (time.time() - t0) / 60
    ok_keys = sum(1 for v in total.values() if v >= TARGET)
    log("\n================ ИТОГ ================")
    log(f"Время: {mins:.1f} мин. Всего нажатий: {sum(total.values())}. Разных кнопок: {len(total)}. "
        f"Нажаты ≥ {TARGET} раз: {ok_keys} из {len(total)}.")
    log(f"Ошибки JavaScript и зависания: {len(bugs)}. Ответы сервера 5xx: {len(server_err)}. Пустых экранов (некуда нажать): {stuck_total}.")
    log(f"База в конце: {'цела' if not probs else '; '.join(probs)}. Книг на руках: {active}.")
    log("Сценарии: " + ", ".join(f"{k} — {v}" for k, v in sorted(flows.items())))
    for (b, w) in bugs[:40]:
        log(f"  ОШИБКА: {b} — {w}")
    for s in server_err[:40]:
        log(f"  СЕРВЕР {s[0]}: {s[1]} — {s[2]}, после «{s[3]}»")
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "monkey-result.json"), "w", encoding="utf-8") as f:
        json.dump({"minutes": round(mins, 1), "target": TARGET, "counts": dict(sorted(total.items())), "bugs": bugs,
                   "server_errors": server_err, "db_problems": probs, "stuck": stuck_total, "flows": flows}, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    asyncio.run(main())
