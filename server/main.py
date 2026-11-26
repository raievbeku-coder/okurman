"""Окурман — программа выдачи книг для библиотеки.

Запуск:  python -m server.main        (из папки программы)
Открыть: http://<адрес-сервера>:8080   на любом компьютере библиотеки
"""
import csv
import datetime as dt
import io
import os
import re
import secrets
import shutil
import sqlite3
import tempfile
import threading
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.background import BackgroundTask

from . import db

VERSION = "1.7.0"
STATIC = os.path.join(db.BASE, "static")
COOKIE = "okurman_session"
SESSION_HOURS = 12
MAX_FAILS, LOCK_MIN = 5, 5
UNDO_MIN = 15
PLEDGE_TYPES = {"passport", "birth", "student", "pension", "ticket", "other"}
CATS = {"worker", "pupil", "student", "pens", "other"}
EDU = {"", "high", "mid", "spec"}

@asynccontextmanager
async def lifespan(app):
    db.init()
    threading.Thread(target=backup_loop, daemon=True).start()
    yield


app = FastAPI(title="Окурман", version=VERSION, docs_url=None, redoc_url=None, lifespan=lifespan)


class In(BaseModel):
    """Все входные данные: строки не длиннее 500 символов (защита от мусора и переполнения)."""
    model_config = ConfigDict(str_max_length=500)


def err(code, status=400):
    raise HTTPException(status_code=status, detail=code)


# ---------- подключение и вход ----------------------------------------
def get_con():
    con = db.connect()
    try:
        yield con
    finally:
        con.close()


def current_user(request: Request, con=Depends(get_con)):
    token = request.cookies.get(COOKIE)
    if not token:
        err("auth", 401)
    row = con.execute(
        "SELECT s.*, d.issues dept_issues FROM sessions x JOIN staff s ON s.id=x.staff_id LEFT JOIN depts d ON d.id=s.dept WHERE x.token=? AND x.expires>?",
        (token, db.now().isoformat(sep=" ")),
    ).fetchone()
    if not row or not row["active"]:
        err("auth", 401)
    return dict(row)


def admin_user(user=Depends(current_user)):
    if user["role"] != "admin":
        err("forbidden", 403)
    return user


def scope_for(user, requested):
    """Библиотекарь видит только свой отдел; администратор — любой или все."""
    if user["role"] == "admin" or user.get("dept_issues") == 0:  # каталогизация видит весь фонд, но не выдаёт
        return None if requested in (None, "", "all") else requested
    return user["dept"]


LEFT_REASONS = {"quit", "retired", "leave", "other"}


def staff_public(r):
    keys = r.keys()
    return {"id": r["id"], "name": r["name"], "role": r["role"], "dept": r["dept"], "active": bool(r["active"]),
            "left_reason": r["left_reason"] if "left_reason" in keys else None,
            "left_date": r["left_date"] if "left_date" in keys else None}


def start_session(con, staff_id, response):
    token = secrets.token_urlsafe(32)
    exp = db.now() + dt.timedelta(hours=SESSION_HOURS)
    con.execute("INSERT INTO sessions(token,staff_id,expires) VALUES(?,?,?)", (token, staff_id, exp.isoformat(sep=" ")))
    con.execute("DELETE FROM sessions WHERE expires<?", (db.now().isoformat(sep=" "),))
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=SESSION_HOURS * 3600)


CODE_LEN = 6


def valid_pin(pin):
    return bool(re.fullmatch(r"\d{%d}" % CODE_LEN, pin or ""))


def code_fields(con, code, staff_id=None):
    """Хэш для проверки и метка для поиска. Два сотрудника не могут иметь один код."""
    if not valid_pin(code):
        err("pin_format")
    key = db.code_key(con, code)
    other = con.execute("SELECT id FROM staff WHERE code_key=?", (key,)).fetchone()
    if other and other["id"] != staff_id:
        err("code_taken", 409)
    h, salt = db.hash_pin(code)
    return h, salt, key


@app.get("/api/setup")
def setup_state(con=Depends(get_con)):
    has_admin = con.execute("SELECT 1 FROM staff WHERE role='admin' LIMIT 1").fetchone()
    return {"needs_setup": not has_admin, "library_name": db.get_setting(con, "library_name"), "version": VERSION}


class SetupIn(In):
    name: str
    pin: str


@app.post("/api/setup")
def do_setup(body: SetupIn, response: Response, con=Depends(get_con)):
    if con.execute("SELECT 1 FROM staff WHERE role='admin' LIMIT 1").fetchone():
        err("already_setup")
    name = body.name.strip()
    if not name:
        err("name_required")
    h, s, key = code_fields(con, body.pin)
    with con:
        cur = con.execute("INSERT INTO staff(name,role,dept,pin_hash,pin_salt,code_key) VALUES(?,?,?,?,?,?)", (name, "admin", None, h, s, key))
        db.log(con, cur.lastrowid, "setup")
        start_session(con, cur.lastrowid, response)
    return {"ok": True}


class LoginIn(In):
    code: str


_fails = {}  # адрес компьютера -> время неудачных попыток входа
IP_FAILS, IP_WINDOW = 10, 900  # 10 неверных кодов за 15 минут — вход с этого компьютера закрывается


def ip_blocked(ip):
    now = time.time()
    lst = [x for x in _fails.get(ip, []) if now - x < IP_WINDOW]
    _fails[ip] = lst
    return len(lst) >= IP_FAILS


@app.post("/api/login")
def login(body: LoginIn, response: Response, request: Request, con=Depends(get_con)):
    ip = request.client.host if request.client else "?"
    if ip_blocked(ip):
        err("locked", 429)
    code = (body.code or "").strip()
    r = None
    if valid_pin(code):
        r = con.execute("SELECT * FROM staff WHERE code_key=? AND active=1", (db.code_key(con, code),)).fetchone()
    if not r or not db.check_pin(code, r["pin_hash"], r["pin_salt"]):
        _fails.setdefault(ip, []).append(time.time())
        if ip_blocked(ip):
            with con:
                db.log(con, None, "locked", text=ip)
            err("locked", 429)
        err("wrong_pin", 401)
    _fails.pop(ip, None)
    with con:
        start_session(con, r["id"], response)
        db.log(con, r["id"], "login")
    return {"ok": True}


@app.post("/api/logout")
def logout(request: Request, response: Response, con=Depends(get_con)):
    token = request.cookies.get(COOKIE)
    if token:
        with con:
            con.execute("DELETE FROM sessions WHERE token=?", (token,))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(current_user), con=Depends(get_con)):
    return {
        "user": staff_public(user),
        "library_name": db.get_setting(con, "library_name"),
        "hall_close": db.get_setting(con, "hall_close"),
        "remind_text": db.get_setting(con, "remind_text", db.REMIND_TEXT),
        "today": db.today().isoformat(),
        "version": VERSION,
    }


# ---------- отделы и сводка --------------------------------------------
def dept_row(r):
    return {k: r[k] for k in r.keys()} | {"issues": bool(r["issues"])}


@app.get("/api/depts")
def depts(user=Depends(current_user), con=Depends(get_con)):
    t = db.today().isoformat()
    rows = con.execute("SELECT * FROM depts ORDER BY sort, name_ru").fetchall()
    out = []
    for r in rows:
        d = dept_row(r)
        d["books"] = con.execute("SELECT COUNT(*) FROM books WHERE dept=?", (r["id"],)).fetchone()[0]
        d["on_hands"] = con.execute(
            "SELECT COUNT(*) FROM loans l JOIN books b ON b.inv=l.inv WHERE b.dept=? AND l.returned IS NULL", (r["id"],)
        ).fetchone()[0]
        d["overdue"] = con.execute(
            "SELECT COUNT(*) FROM loans l JOIN books b ON b.inv=l.inv WHERE b.dept=? AND l.returned IS NULL AND l.due<?", (r["id"], t)
        ).fetchone()[0]
        out.append(d)
    return out


@app.get("/api/stats")
def stats(dept: str = "all", user=Depends(current_user), con=Depends(get_con)):
    sc = scope_for(user, dept)
    t = db.today().isoformat()
    where, args = ("AND b.dept=?", [sc]) if sc else ("", [])
    onh = con.execute(f"SELECT COUNT(*) FROM loans l JOIN books b ON b.inv=l.inv WHERE l.returned IS NULL {where}", args).fetchone()[0]
    over = con.execute(f"SELECT COUNT(*) FROM loans l JOIN books b ON b.inv=l.inv WHERE l.returned IS NULL AND l.due<? {where}", [t] + args).fetchone()[0]
    bk = con.execute("SELECT COUNT(*) FROM books" + (" WHERE dept=?" if sc else ""), [sc] if sc else []).fetchone()[0]
    rd = con.execute("SELECT COUNT(*) FROM readers").fetchone()[0]
    return {"on_hands": onh, "overdue": over, "books": bk, "readers": rd}


# ---------- читатели ---------------------------------------------------
def reader_out(r):
    d = {k: r[k] for k in r.keys() if k not in ("search", "phone_digits")}
    return d


def reader_where(q):
    q = db.norm(q)
    dg = db.digits(q)
    conds, args = [], []
    for w in q.split():
        if w.isdigit():
            continue
        conds.append("search LIKE ?")
        args.append(f"%{w}%")
    if dg:
        sub = ["ticket LIKE ?"]
        a2 = [f"{dg}%"]
        if len(dg) >= 3:
            sub.append("phone_digits LIKE ?")
            a2.append(f"%{dg}%")
        conds.append("(" + " OR ".join(sub) + ")")
        args += a2
    return (" AND ".join(conds) or "1"), args


@app.get("/api/readers")
def readers(q: str = "", recent: int = 0, limit: int = 30, offset: int = 0, user=Depends(current_user), con=Depends(get_con)):
    limit = max(1, min(limit, 200))
    if recent:
        rows = con.execute(
            """SELECT r.*, MAX(l.created_at) AS last_seen FROM readers r JOIN loans l ON l.reader_id=r.id
               GROUP BY r.id ORDER BY last_seen DESC LIMIT ?""", (limit,)
        ).fetchall()
        return {"items": [reader_out(r) | reader_visits(con, r["id"]) for r in rows], "total": len(rows)}
    where, args = reader_where(q)
    total = con.execute(f"SELECT COUNT(*) FROM readers WHERE {where}", args).fetchone()[0]
    rows = con.execute(f"SELECT * FROM readers WHERE {where} ORDER BY last, first LIMIT ? OFFSET ?", args + [limit, offset]).fetchall()
    t = db.today().isoformat()
    items = []
    for r in rows:
        d = reader_out(r)
        a = con.execute("SELECT COUNT(*) n, SUM(due<?) late FROM loans WHERE reader_id=? AND returned IS NULL", (t, r["id"])).fetchone()
        d["on_hands"], d["late"] = a["n"], bool(a["late"])
        d |= reader_visits(con, r["id"])
        items.append(d)
    return {"items": items, "total": total}


class ReaderIn(In):
    last: str
    first: str
    patr: str = ""
    nationality: str = ""
    birth: str | None = None
    place: str = ""
    profession: str = ""
    cat: str = "other"
    edu: str = ""
    address: str = ""
    phone: str
    rules_ok: bool
    force: bool = False  # «это другой человек», записать несмотря на похожего читателя


def find_same_reader(con, d):
    """Ищет уже записанного читателя: тот же телефон, или те же фамилия и имя с той же датой рождения.
    Так ученик, пришедший второй раз, не получит второй билет."""
    ph = db.digits(d["phone"])
    out, seen = [], set()
    if len(ph) >= 6:
        for r in con.execute("SELECT * FROM readers WHERE phone_digits=? LIMIT 5", (ph,)):
            seen.add(r["id"]); out.append(r)
    name = db.norm(d["last"] + " " + d["first"])
    for r in con.execute("SELECT * FROM readers WHERE search LIKE ? LIMIT 20", (db.norm(d["last"]) + "%",)):
        if r["id"] in seen or db.norm(r["last"] + " " + r["first"]) != name:
            continue
        if (d.get("birth") and r["birth"] == d["birth"]) or not d.get("birth") or not r["birth"]:
            seen.add(r["id"]); out.append(r)
    return [reader_out(r) | reader_visits(con, r["id"]) for r in out[:5]]


def reader_visits(con, rid):
    v = con.execute("SELECT COUNT(*) n, MAX(issued) last FROM loans WHERE reader_id=?", (rid,)).fetchone()
    return {"visits": v["n"], "last_visit": v["last"]}


@app.post("/api/readers")
def add_reader(body: ReaderIn, user=Depends(current_user), con=Depends(get_con)):
    d = {k: (v.strip() if isinstance(v, str) else v) for k, v in body.model_dump().items()}
    if not d["last"] or not d["first"] or not d["phone"]:
        err("reader_required")
    if not d["rules_ok"]:
        err("rules_required")
    if d["cat"] not in CATS or d["edu"] not in EDU:
        err("bad_value")
    if d["birth"]:
        try:
            dt.date.fromisoformat(d["birth"])
        except ValueError:
            err("bad_date")
    else:
        d["birth"] = None
    if not d.pop("force"):
        same = find_same_reader(con, d)
        if same:
            return JSONResponse({"error": "reader_exists", "matches": same}, status_code=409)
    year = db.today().year
    for attempt in range(5):  # два компьютера могут записывать читателей одновременно
        try:
            return _insert_reader(con, d, user, year)
        except sqlite3.IntegrityError:
            time.sleep(0.05)
    err("busy", 503)


def _insert_reader(con, d, user, year):
    d = dict(d)
    with con:
        con.execute("BEGIN IMMEDIATE")
        n = int(db.get_setting(con, "ticket_next", "1"))
        while con.execute("SELECT 1 FROM readers WHERE ticket_no=?", (n,)).fetchone():
            n += 1
        d.update(ticket=f"{n}/{year}", ticket_no=n, registered=db.today().isoformat(), created_by=user["id"],
                 phone_digits=db.digits(d["phone"]))
        d["search"] = db.reader_search_text(d)
        cols = list(d.keys())
        cur = con.execute(f"INSERT INTO readers({','.join(cols)}) VALUES({','.join('?' * len(cols))})", [d[c] for c in cols])
        db.set_setting(con, "ticket_next", n + 1)
        db.log(con, user["id"], "reader", reader_id=cur.lastrowid)
    return reader_out(con.execute("SELECT * FROM readers WHERE id=?", (cur.lastrowid,)).fetchone())


def loan_out(r):
    return {
        "id": r["id"], "issued": r["issued"], "due": r["due"], "returned": r["returned"],
        "pledge_type": r["pledge_type"], "pledge_last4": r["pledge_last4"], "cell": r["cell"],
        "issued_by": r["issued_by"], "created_at": r["created_at"], "extended": r["extended"] if "extended" in r.keys() else 0,
        "reminded": r["reminded"] if "reminded" in r.keys() else None,
        "book": {"inv": r["inv"], "title": r["b_title"], "author": r["b_author"], "dept": r["b_dept"], "year": r["b_year"],
                 "lang": r["b_lang"], "aud": r["b_aud"]},
        "reader": {"id": r["reader_id"], "ticket": r["r_ticket"], "last": r["r_last"], "first": r["r_first"],
                   "patr": r["r_patr"], "phone": r["r_phone"]},
    }


LOAN_SELECT = """SELECT l.*, b.title b_title, b.author b_author, b.dept b_dept, b.year b_year, b.lang b_lang, b.aud b_aud,
  r.ticket r_ticket, r.last r_last, r.first r_first, r.patr r_patr, r.phone r_phone
  FROM loans l JOIN books b ON b.inv=l.inv JOIN readers r ON r.id=l.reader_id"""


@app.get("/api/readers/{rid}")
def reader_detail(rid: int, user=Depends(current_user), con=Depends(get_con)):
    r = con.execute("SELECT * FROM readers WHERE id=?", (rid,)).fetchone()
    if not r:
        err("not_found", 404)
    loans = con.execute(LOAN_SELECT + " WHERE l.reader_id=? ORDER BY l.returned IS NOT NULL, l.issued DESC", (rid,)).fetchall()
    out = reader_out(r)
    out["loans"] = [loan_out(x) for x in loans]
    return out


# ---------- книги ------------------------------------------------------
@app.get("/api/books")
def books(q: str = "", dept: str = "all", lang: str = "all", aud: str = "all", limit: int = 30, offset: int = 0,
          user=Depends(current_user), con=Depends(get_con)):
    limit = max(1, min(limit, 200))
    conds, args = [], []
    for w in db.norm(q).split():
        conds.append("b.search LIKE ?")
        args.append(f"%{w}%")
    if dept != "all":
        conds.append("b.dept=?"); args.append(dept)
    if lang != "all":
        conds.append("b.lang=?"); args.append(lang)
    if aud != "all":
        conds.append("b.aud=?"); args.append(aud)
    where = " AND ".join(conds) or "1"
    total = con.execute(f"SELECT COUNT(*) FROM books b WHERE {where}", args).fetchone()[0]
    rows = con.execute(
        f"""SELECT b.*, l.id loan_id, l.due loan_due FROM books b
            LEFT JOIN loans l ON l.inv=b.inv AND l.returned IS NULL
            WHERE {where} ORDER BY b.title LIMIT ? OFFSET ?""", args + [limit, offset]
    ).fetchall()
    items = [{"inv": r["inv"], "title": r["title"], "author": r["author"], "year": r["year"], "lang": r["lang"], "aud": r["aud"],
              "dept": r["dept"], "bbk": r["bbk"], "out": bool(r["loan_id"]), "due": r["loan_due"]} for r in rows]
    return {"items": items, "total": total}


# ---------- выдача и приём ---------------------------------------------
class LoanIn(In):
    reader_id: int
    inv: str
    pledge_type: str
    pledge_last4: str = ""
    cell: str
    term: int = Field(ge=0, le=90)


@app.post("/api/loans")
def issue(body: LoanIn, user=Depends(current_user), con=Depends(get_con)):
    b = con.execute("SELECT b.*, d.issues, d.term dterm FROM books b LEFT JOIN depts d ON d.id=b.dept WHERE b.inv=?", (body.inv,)).fetchone()
    if not b:
        err("book_not_found", 404)
    if not con.execute("SELECT 1 FROM readers WHERE id=?", (body.reader_id,)).fetchone():
        err("reader_not_found", 404)
    if user["role"] != "admin" and b["dept"] != user["dept"]:
        err("other_dept", 403)
    if b["dept"] and not b["issues"]:
        err("dept_no_issue", 403)
    if body.pledge_type not in PLEDGE_TYPES:
        err("bad_value")
    cell = body.cell.strip()
    last4 = db.digits(body.pledge_last4)[:4]
    if not cell:
        err("cell_required")
    term = 0 if b["dterm"] == 0 else body.term  # читальный зал: только сегодня
    issued = db.today()
    due = issued + dt.timedelta(days=term)
    try:
        with con:
            cur = con.execute(
                """INSERT INTO loans(reader_id,inv,issued,due,pledge_type,pledge_last4,cell,issued_by,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (body.reader_id, body.inv, issued.isoformat(), due.isoformat(), body.pledge_type, last4, cell, user["id"],
                 db.now().isoformat(sep=" ")),
            )
            db.log(con, user["id"], "issue", inv=body.inv, reader_id=body.reader_id)
    except sqlite3.IntegrityError:
        err("book_out", 409)
    return loan_out(con.execute(LOAN_SELECT + " WHERE l.id=?", (cur.lastrowid,)).fetchone())


def get_loan(con, lid):
    r = con.execute(LOAN_SELECT + " WHERE l.id=?", (lid,)).fetchone()
    if not r:
        err("not_found", 404)
    return r


@app.post("/api/loans/{lid}/return")
def do_return(lid: int, user=Depends(current_user), con=Depends(get_con)):
    r = get_loan(con, lid)
    if r["returned"]:
        err("already_returned", 409)
    if user["role"] != "admin" and r["b_dept"] != user["dept"]:
        err("other_dept", 403)
    with con:
        cur = con.execute("UPDATE loans SET returned=?, returned_by=? WHERE id=? AND returned IS NULL", (db.today().isoformat(), user["id"], lid))
        if cur.rowcount == 0:  # другой сотрудник успел принять эту книгу секундой раньше
            err("already_returned", 409)
        db.log(con, user["id"], "return", inv=r["inv"], reader_id=r["reader_id"])
    return loan_out(get_loan(con, lid))


@app.post("/api/loans/{lid}/undo")
def undo(lid: int, user=Depends(current_user), con=Depends(get_con)):
    r = get_loan(con, lid)
    made = dt.datetime.fromisoformat(r["created_at"])
    if r["returned"] or r["issued_by"] != user["id"] or db.now() - made > dt.timedelta(minutes=UNDO_MIN):
        err("undo_expired", 409)
    with con:
        if con.execute("DELETE FROM loans WHERE id=? AND returned IS NULL", (lid,)).rowcount == 0:
            err("undo_expired", 409)
        db.log(con, user["id"], "undo", inv=r["inv"], reader_id=r["reader_id"])
    return {"ok": True}


@app.get("/api/loans/active")
def active_loans(q: str = "", dept: str = "all", overdue: int = 0, limit: int = 50,
                 user=Depends(current_user), con=Depends(get_con)):
    sc = scope_for(user, dept)
    conds, args = ["l.returned IS NULL"], []
    if sc:
        conds.append("b.dept=?"); args.append(sc)
    if overdue:
        conds.append("l.due<?"); args.append(db.today().isoformat())
    for w in db.norm(q).split():
        conds.append("(b.search LIKE ? OR r.search LIKE ?" + (" OR r.phone_digits LIKE ?" if w.isdigit() and len(w) >= 3 else "") + ")")
        args += [f"%{w}%", f"%{w}%"] + ([f"%{w}%"] if w.isdigit() and len(w) >= 3 else [])
    rows = con.execute(LOAN_SELECT + " WHERE " + " AND ".join(conds) + " ORDER BY l.due LIMIT ?", args + [max(1, min(limit, 500))]).fetchall()
    return [loan_out(r) for r in rows]


# ---------- управление (только главный администратор) -------------------
@app.get("/api/admin/staff")
def admin_staff(user=Depends(admin_user), con=Depends(get_con)):
    return [staff_public(r) for r in con.execute("SELECT * FROM staff WHERE deleted IS NULL ORDER BY active DESC, role='lib', name").fetchall()]


class StaffIn(In):
    name: str
    role: str = "lib"
    dept: str | None = None
    pin: str


def check_dept(con, dept):
    if not dept or not con.execute("SELECT 1 FROM depts WHERE id=?", (dept,)).fetchone():
        err("bad_dept")


@app.post("/api/admin/staff")
def admin_add_staff(body: StaffIn, user=Depends(admin_user), con=Depends(get_con)):
    name = body.name.strip()
    if not name:
        err("name_required")
    if body.role not in ("admin", "lib"):
        err("bad_value")
    dept = body.dept or None  # у администратора отдел — его рабочее место (можно не указывать)
    if body.role == "lib" or dept:
        check_dept(con, dept)
    h, s, key = code_fields(con, body.pin)
    with con:
        cur = con.execute("INSERT INTO staff(name,role,dept,pin_hash,pin_salt,code_key) VALUES(?,?,?,?,?,?)", (name, body.role, dept, h, s, key))
        db.log(con, user["id"], "staff", text=name)
    return staff_public(con.execute("SELECT * FROM staff WHERE id=?", (cur.lastrowid,)).fetchone())


class StaffPatch(In):
    dept: str | None = None
    active: bool | None = None
    left_reason: str | None = None
    pin: str | None = None
    name: str | None = None
    role: str | None = None


def other_admins(con, sid):
    return con.execute("SELECT COUNT(*) FROM staff WHERE role='admin' AND active=1 AND deleted IS NULL AND id<>?", (sid,)).fetchone()[0]


@app.patch("/api/admin/staff/{sid}")
def admin_patch_staff(sid: int, body: StaffPatch, user=Depends(admin_user), con=Depends(get_con)):
    s = con.execute("SELECT * FROM staff WHERE id=? AND deleted IS NULL", (sid,)).fetchone()
    if not s:
        err("not_found", 404)
    with con:
        if body.role is not None and body.role != s["role"]:
            if body.role not in ("admin", "lib"):
                err("bad_value")
            if body.role == "lib":
                if sid == user["id"]:
                    err("self_demote")
                if not other_admins(con, sid):
                    err("last_admin")
                newdept = body.dept or s["dept"]
                check_dept(con, newdept)
                con.execute("UPDATE staff SET role='lib', dept=? WHERE id=?", (newdept, sid))
            else:
                con.execute("UPDATE staff SET role='admin' WHERE id=?", (sid,))
            db.log(con, user["id"], "staff_role_" + body.role, text=s["name"])
            s = con.execute("SELECT * FROM staff WHERE id=?", (sid,)).fetchone()
        if body.active is not None:
            if sid == user["id"] and not body.active:
                err("self_disable")
            reason = None if body.active else (body.left_reason if body.left_reason in LEFT_REASONS else "other")
            con.execute("UPDATE staff SET active=?, left_reason=?, left_date=? WHERE id=?",
                        (int(body.active), reason, None if body.active else db.today().isoformat(), sid))
            if not body.active:
                con.execute("DELETE FROM sessions WHERE staff_id=?", (sid,))
            db.log(con, user["id"], "staff_on" if body.active else "staff_off_" + reason, text=s["name"])
        if body.dept is not None and body.dept != (s["dept"] or ""):
            if s["role"] == "lib" or body.dept:
                check_dept(con, body.dept)
            con.execute("UPDATE staff SET dept=? WHERE id=?", (body.dept or None, sid))
            db.log(con, user["id"], "staff_dept", text=s["name"])
        if body.pin is not None:
            h, salt, key = code_fields(con, body.pin, sid)
            con.execute("UPDATE staff SET pin_hash=?, pin_salt=?, code_key=?, failed=0, locked_until=NULL WHERE id=?", (h, salt, key, sid))
            db.log(con, user["id"], "staff_pin", text=s["name"])
        if body.name is not None:
            new = body.name.strip()
            if not new:
                err("name_required")
            if new != s["name"]:
                con.execute("UPDATE staff SET name=? WHERE id=?", (new, sid))
                db.log(con, user["id"], "staff_name", text=f"{s['name']} → {new}")
    return staff_public(con.execute("SELECT * FROM staff WHERE id=?", (sid,)).fetchone())


@app.delete("/api/admin/staff/{sid}")
def admin_delete_staff(sid: int, user=Depends(admin_user), con=Depends(get_con)):
    """Удаление учётной записи: человек больше не входит, его код освобождается.
    Строка остаётся скрытой, чтобы в журнале и выдачах было видно, кто что делал."""
    s = con.execute("SELECT * FROM staff WHERE id=? AND deleted IS NULL", (sid,)).fetchone()
    if not s:
        err("not_found", 404)
    if sid == user["id"]:
        err("self_delete")
    if s["role"] == "admin" and s["active"] and not other_admins(con, sid):
        err("last_admin")
    with con:
        con.execute("UPDATE staff SET active=0, deleted=?, code_key=NULL WHERE id=?", (db.today().isoformat(), sid))
        con.execute("DELETE FROM sessions WHERE staff_id=?", (sid,))
        db.log(con, user["id"], "staff_deleted", text=s["name"])
    return {"ok": True}


class DeptIn(In):
    name: str
    desc: str = ""
    term: int | None = 14
    issues: bool = True


@app.post("/api/admin/depts")
def admin_add_dept(body: DeptIn, user=Depends(admin_user), con=Depends(get_con)):
    name = body.name.strip()
    if not name:
        err("name_required")
    with con:
        n = con.execute("SELECT COUNT(*) FROM depts").fetchone()[0] + 1
        did = f"d{n}"
        while con.execute("SELECT 1 FROM depts WHERE id=?", (did,)).fetchone():
            n += 1
            did = f"d{n}"
        con.execute(
            "INSERT INTO depts(id,name_ru,name_kg,desc_ru,desc_kg,term,issues,icon,color,sort) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (did, name, name, body.desc.strip(), body.desc.strip(), body.term if body.issues else None, int(body.issues), "book", "new", n),
        )
        db.log(con, user["id"], "dept", text=name)
    return {"id": did}


class DeptPatch(In):
    term: int | None = Field(default=None, ge=1, le=90)
    name_ru: str | None = None
    name_kg: str | None = None
    desc_ru: str | None = None
    desc_kg: str | None = None


@app.patch("/api/admin/depts/{did}")
def admin_patch_dept(did: str, body: DeptPatch, user=Depends(admin_user), con=Depends(get_con)):
    d = con.execute("SELECT * FROM depts WHERE id=?", (did,)).fetchone()
    if not d:
        err("not_found", 404)
    with con:
        if body.term is not None:
            if not d["issues"] or d["term"] == 0:
                err("bad_value")
            con.execute("UPDATE depts SET term=? WHERE id=?", (body.term, did))
        for k in ("name_ru", "name_kg"):
            v = getattr(body, k)
            if v is not None:
                if not v.strip():
                    err("name_required")
                con.execute(f"UPDATE depts SET {k}=? WHERE id=?", (v.strip(), did))
        for k in ("desc_ru", "desc_kg"):
            v = getattr(body, k)
            if v is not None:
                con.execute(f"UPDATE depts SET {k}=? WHERE id=?", (v.strip(), did))
        db.log(con, user["id"], "dept_edit", text=d["name_ru"])
    return {"ok": True}


@app.get("/api/admin/logs")
def admin_logs(limit: int = 200, user=Depends(admin_user), con=Depends(get_con)):
    rows = con.execute(
        """SELECT g.*, s.name staff_name, b.title b_title, r.last r_last, r.first r_first FROM logs g
           LEFT JOIN staff s ON s.id=g.staff_id LEFT JOIN books b ON b.inv=g.inv LEFT JOIN readers r ON r.id=g.reader_id
           ORDER BY g.id DESC LIMIT ?""", (max(1, min(limit, 1000)),)
    ).fetchall()
    return [{"at": r["at"], "staff": r["staff_name"], "type": r["type"], "book": r["b_title"],
             "reader": f"{r['r_last']} {r['r_first']}" if r["r_last"] else None, "text": r["text"]} for r in rows]


class SettingsIn(In):
    model_config = ConfigDict(str_max_length=2000)  # текст напоминания длиннее обычных полей
    library_name: str | None = Field(default=None, max_length=200)
    remind_text: str | None = None
    ticket_next: int | None = Field(default=None, ge=1)
    hall_close: str | None = None


@app.get("/api/admin/settings")
def get_settings(user=Depends(admin_user), con=Depends(get_con)):
    return {k: db.get_setting(con, k) for k in ("library_name", "ticket_next", "hall_close", "remind_text")} | {
        "remind_default": db.REMIND_TEXT,
        "db_path": db.DB_PATH, "backups": db.BACKUPS, "version": VERSION}


@app.patch("/api/admin/settings")
def patch_settings(body: SettingsIn, user=Depends(admin_user), con=Depends(get_con)):
    with con:
        if body.library_name and body.library_name.strip():
            db.set_setting(con, "library_name", body.library_name.strip())
        if body.ticket_next:
            db.set_setting(con, "ticket_next", body.ticket_next)
        if body.hall_close and re.fullmatch(r"\d{1,2}:\d{2}", body.hall_close):
            db.set_setting(con, "hall_close", body.hall_close)
        if body.remind_text is not None:
            if "{книги}" not in body.remind_text:
                err("remind_need_books")
            db.set_setting(con, "remind_text", body.remind_text.strip())
        db.log(con, user["id"], "settings")
    return {"ok": True}


# ---------- импорт каталога (выгрузка из КАБИС в Excel/CSV) -------------
HEADERS = {
    "inv": ["inv", "инв", "инв.", "инв. номер", "инвентарный номер", "инвентарный №", "инв №", "инв. №", "номер", "инвентардык номер"],
    "title": ["title", "название", "заглавие", "аталышы"],
    "author": ["author", "автор", "автору"],
    "year": ["year", "год", "год издания", "жылы"],
    "lang": ["lang", "язык", "тили"],
    "aud": ["aud", "для кого", "аудитория", "кимге"],
    "dept": ["dept", "отдел", "бөлүм", "фонд"],
    "bbk": ["bbk", "ббк", "шифр"],
}
LANG_MAP = {"kg": "kg", "ky": "kg", "кыргызча": "kg", "кыргызский": "kg", "киргизский": "kg", "кырг": "kg", "кыр": "kg",
            "ru": "ru", "русский": "ru", "орусча": "ru", "рус": "ru",
            "uz": "uz", "узбекский": "uz", "өзбекче": "uz", "узб": "uz", "en": "en", "английский": "en", "англисче": "en"}
AUD_MAP = {"kid": "kid", "детская": "kid", "детский": "kid", "дети": "kid", "балдар": "kid", "балдар үчүн": "kid",
           "adult": "adult", "взрослая": "adult", "взрослый": "adult", "чоңдор": "adult", "чоңдор үчүн": "adult"}


def read_table(name, data):
    if name.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        ws = wb.active
        return [["" if c is None else str(c) for c in row] for row in ws.iter_rows(values_only=True)]
    for enc in ("utf-8-sig", "cp1251"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        err("bad_file")
    dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t") if text.strip() else csv.excel
    return list(csv.reader(io.StringIO(text), dialect))


@app.post("/api/admin/import")
async def import_books(file: UploadFile = File(...), default_dept: str = Form("abon"), user=Depends(admin_user), con=Depends(get_con)):
    limit = 30 * 1024 * 1024
    data = await file.read(limit + 1)  # не читаем в память больше 30 МБ
    if len(data) > limit:
        err("file_too_big")
    rows = [r for r in read_table(file.filename or "", data) if any(str(c).strip() for c in r)]
    if not rows:
        err("empty_file")
    head = [db.norm(str(c)) for c in rows[0]]
    col = {}
    for key, names in HEADERS.items():
        for i, h in enumerate(head):
            if h in names:
                col[key] = i
                break
    if "inv" not in col or "title" not in col:
        err("need_columns")
    depts = {r["id"]: r["id"] for r in con.execute("SELECT id FROM depts")}
    for r in con.execute("SELECT id,name_ru,name_kg FROM depts"):
        depts[db.norm(r["name_ru"])] = r["id"]
        depts[db.norm(r["name_kg"])] = r["id"]
    if default_dept not in depts:
        err("bad_dept")
    added = updated = 0
    errors = []
    stamp = db.now().isoformat(sep=" ")
    with con:
        for n, r in enumerate(rows[1:], start=2):
            g = lambda k: str(r[col[k]]).strip() if k in col and col[k] < len(r) and r[col[k]] is not None else ""
            inv, title = g("inv"), g("title")
            if inv.endswith(".0"):
                inv = inv[:-2]
            if not inv or not title:
                errors.append({"row": n, "error": "no_inv_title"})
                continue
            year = g("year")
            year = int(float(year)) if re.fullmatch(r"\d{3,4}(\.0)?", year) else None
            lang = LANG_MAP.get(db.norm(g("lang")), db.norm(g("lang"))[:10])
            aud = AUD_MAP.get(db.norm(g("aud")), "adult")
            dept = depts.get(db.norm(g("dept")), default_dept) if g("dept") else default_dept
            b = {"inv": inv, "title": title, "author": g("author"), "year": year, "lang": lang, "aud": aud, "dept": dept,
                 "bbk": g("bbk"), "source": "import", "updated": stamp}
            b["search"] = db.book_search_text(b)
            exists = con.execute("SELECT 1 FROM books WHERE inv=?", (inv,)).fetchone()
            cols = list(b.keys())
            con.execute(
                f"INSERT INTO books({','.join(cols)}) VALUES({','.join('?' * len(cols))}) "
                f"ON CONFLICT(inv) DO UPDATE SET " + ",".join(f"{c}=excluded.{c}" for c in cols if c != "inv"),
                [b[c] for c in cols],
            )
            if exists:
                updated += 1
            else:
                added += 1
        db.log(con, user["id"], "import", text=f"{file.filename}: +{added}, ~{updated}")
    return {"added": added, "updated": updated, "errors": errors[:50], "error_count": len(errors)}


@app.get("/api/admin/import-template")
def import_template(user=Depends(admin_user)):
    text = "Инв. номер;Название;Автор;Год;Язык;Для кого;Отдел;ББК\n004514;Ак кеме;Айтматов Ч.;2019;кыргызча;взрослая;Абонемент;84(2Ки)6\n"
    return Response(content=("﻿" + text).encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="okurman-katalog-shablon.csv"'})


@app.get("/api/admin/backup")
def download_backup(user=Depends(admin_user), con=Depends(get_con)):
    tmp = os.path.join(tempfile.gettempdir(), f"okurman-{secrets.token_hex(4)}.db")
    db.backup_to(tmp)
    with con:
        db.log(con, user["id"], "backup")
    name = f"okurman-{db.now().strftime('%Y-%m-%d_%H-%M')}.db"
    return FileResponse(tmp, filename=name, media_type="application/octet-stream", background=BackgroundTask(os.remove, tmp))



# ---------- версия 1.1: правка читателя, продление, книги вручную, отчёты ----
class ReaderPatch(In):
    last: str | None = None
    first: str | None = None
    patr: str | None = None
    nationality: str | None = None
    birth: str | None = None
    place: str | None = None
    profession: str | None = None
    cat: str | None = None
    edu: str | None = None
    address: str | None = None
    phone: str | None = None


@app.patch("/api/readers/{rid}")
def edit_reader(rid: int, body: ReaderPatch, user=Depends(current_user), con=Depends(get_con)):
    r = con.execute("SELECT * FROM readers WHERE id=?", (rid,)).fetchone()
    if not r:
        err("not_found", 404)
    d = dict(r)
    ch = {k: (v.strip() if isinstance(v, str) else v) for k, v in body.model_dump(exclude_unset=True).items()}
    for k in ("last", "first", "phone"):
        if k in ch and not ch[k]:
            err("reader_required")
    if "cat" in ch and ch["cat"] not in CATS or "edu" in ch and ch["edu"] not in EDU:
        err("bad_value")
    if ch.get("birth"):
        try:
            dt.date.fromisoformat(ch["birth"])
        except ValueError:
            err("bad_date")
    elif "birth" in ch:
        ch["birth"] = None
    d.update(ch)
    d["phone_digits"] = db.digits(d["phone"])
    d["search"] = db.reader_search_text(d)
    cols = list(ch.keys()) + ["phone_digits", "search"]
    with con:
        con.execute(f"UPDATE readers SET {', '.join(c + '=?' for c in cols)} WHERE id=?", [d[c] for c in cols] + [rid])
        db.log(con, user["id"], "reader_edit", reader_id=rid)
    return reader_out(con.execute("SELECT * FROM readers WHERE id=?", (rid,)).fetchone())


class ExtendIn(In):
    days: int = Field(ge=1, le=30)


MAX_EXTEND = 2


@app.post("/api/loans/{lid}/extend")
def extend(lid: int, body: ExtendIn, user=Depends(current_user), con=Depends(get_con)):
    r = get_loan(con, lid)
    if r["returned"]:
        err("already_returned", 409)
    if user["role"] != "admin" and r["b_dept"] != user["dept"]:
        err("other_dept", 403)
    d = con.execute("SELECT term FROM depts WHERE id=?", (r["b_dept"],)).fetchone()
    if d and d["term"] == 0:
        err("hall_no_extend")
    if r["extended"] >= MAX_EXTEND:
        err("extend_limit", 409)
    base = max(dt.date.fromisoformat(r["due"]), db.today())
    due = base + dt.timedelta(days=body.days)
    with con:
        cur = con.execute("UPDATE loans SET due=?, extended=extended+1 WHERE id=? AND extended=? AND returned IS NULL",
                          (due.isoformat(), lid, r["extended"]))
        if cur.rowcount == 0:
            err("busy", 409)
        db.log(con, user["id"], "extend", inv=r["inv"], reader_id=r["reader_id"], text=due.isoformat())
    return loan_out(get_loan(con, lid))


def can_edit_books(con, user):
    if user["role"] == "admin":
        return True
    d = con.execute("SELECT issues FROM depts WHERE id=?", (user["dept"],)).fetchone()
    return bool(d) and not d["issues"]


class BookIn(In):
    inv: str
    title: str
    author: str = ""
    year: int | None = Field(default=None, ge=1000, le=2100)
    lang: str = ""
    aud: str = "adult"
    dept: str
    bbk: str = ""


def save_book(con, user, d, new):
    if not d["inv"] or not d["title"]:
        err("book_required")
    if d["aud"] not in ("adult", "kid"):
        err("bad_value")
    check_dept(con, d["dept"])
    d["search"] = db.book_search_text(d)
    d["updated"] = db.now().isoformat(sep=" ")
    cols = list(d.keys())
    with con:
        if new:
            if con.execute("SELECT 1 FROM books WHERE inv=?", (d["inv"],)).fetchone():
                err("inv_exists", 409)
            d["source"] = "manual"
            cols = list(d.keys())
            con.execute(f"INSERT INTO books({','.join(cols)}) VALUES({','.join('?' * len(cols))})", [d[c] for c in cols])
        else:
            con.execute(f"UPDATE books SET {', '.join(c + '=?' for c in cols if c != 'inv')} WHERE inv=?",
                        [d[c] for c in cols if c != "inv"] + [d["inv"]])
        db.log(con, user["id"], "book_add" if new else "book_edit", inv=d["inv"])


@app.post("/api/books")
def add_book(body: BookIn, user=Depends(current_user), con=Depends(get_con)):
    if not can_edit_books(con, user):
        err("forbidden", 403)
    d = {k: (v.strip() if isinstance(v, str) else v) for k, v in body.model_dump().items()}
    save_book(con, user, d, True)
    return {"ok": True, "inv": d["inv"]}


@app.patch("/api/books/{inv:path}")
def edit_book(inv: str, body: BookIn, user=Depends(current_user), con=Depends(get_con)):
    if not can_edit_books(con, user):
        err("forbidden", 403)
    if not con.execute("SELECT 1 FROM books WHERE inv=?", (inv,)).fetchone():
        err("not_found", 404)
    d = {k: (v.strip() if isinstance(v, str) else v) for k, v in body.model_dump().items()}
    d["inv"] = inv  # инвентарный номер не меняется: на нём держится история выдач
    save_book(con, user, d, False)
    return {"ok": True}


def period(frm, to):
    try:
        a = dt.date.fromisoformat(frm) if frm else db.today().replace(day=1)
        b = dt.date.fromisoformat(to) if to else db.today()
    except ValueError:
        err("bad_date")
    if b < a:
        a, b = b, a
    if (b - a).days > 3700:
        err("bad_date")
    return a, b


def build_report(con, frm, to, dept):
    """Один проход по выдачам за период, подсчёт в памяти: на 100 000+ выдач отчёт строится быстро."""
    a, b = period(frm, to)
    A, B = a.isoformat(), b.isoformat()
    one_dept = dept if dept and dept != "all" else None
    dw, da = ("AND bk.dept=?", [one_dept]) if one_dept else ("", [])
    rows = con.execute(
        f"""SELECT l.inv, l.reader_id, l.issued, l.issued_by, bk.dept, bk.lang, r.cat
            FROM loans l JOIN books bk ON bk.inv=l.inv JOIN readers r ON r.id=l.reader_id
            WHERE l.issued BETWEEN ? AND ? {dw}""", [A, B] + da).fetchall()
    rets = con.execute(
        f"""SELECT bk.dept, l.returned>l.due late FROM loans l JOIN books bk ON bk.inv=l.inv
            WHERE l.returned BETWEEN ? AND ? {dw}""", [A, B] + da).fetchall()
    from collections import Counter, defaultdict
    by_inv, by_lang, by_staff, days = Counter(), Counter(), Counter(), Counter()
    dept_iss, dept_readers, cat_readers = Counter(), defaultdict(set), defaultdict(set)
    for x in rows:
        by_inv[x["inv"]] += 1
        by_lang[x["lang"] or ""] += 1
        by_staff[x["issued_by"]] += 1
        days[x["issued"]] += 1
        dept_iss[x["dept"]] += 1
        dept_readers[x["dept"]].add(x["reader_id"])
        cat_readers[x["cat"]].add(x["reader_id"])
    dept_ret = Counter(x["dept"] for x in rets)
    t = db.today().isoformat()
    overdue_now = con.execute(f"SELECT COUNT(*) FROM loans l JOIN books bk ON bk.inv=l.inv WHERE l.returned IS NULL AND l.due<? {dw}",
                              [t] + da).fetchone()[0]
    new_readers = con.execute("SELECT COUNT(*) FROM readers WHERE registered BETWEEN ? AND ?", [A, B]).fetchone()[0]
    by_dept = [{"id": d["id"], "name_ru": d["name_ru"], "name_kg": d["name_kg"], "issues": dept_iss[d["id"]],
                "returns": dept_ret[d["id"]], "readers": len(dept_readers[d["id"]])}
               for d in con.execute("SELECT * FROM depts WHERE issues=1" + (" AND id=?" if one_dept else "") + " ORDER BY sort", da)]
    top = []
    for inv, n in sorted(by_inv.items(), key=lambda kv: (-kv[1], kv[0]))[:10]:
        bk = con.execute("SELECT inv, title, author, dept FROM books WHERE inv=?", (inv,)).fetchone()
        top.append(dict(bk) | {"n": n})
    names = {r["id"]: r["name"] for r in con.execute("SELECT id, name FROM staff")}
    span = (b - a).days + 1
    if span <= 62:
        series = [{"label": (a + dt.timedelta(days=i)).isoformat(), "n": days.get((a + dt.timedelta(days=i)).isoformat(), 0)} for i in range(span)]
        step = "day"
    else:
        months = Counter()
        for k, v in days.items():
            months[k[:7]] += v
        series, cur = [], a.replace(day=1)
        while cur <= b:
            key = cur.strftime("%Y-%m")
            series.append({"label": key, "n": months.get(key, 0)})
            cur = (cur.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        step = "month"
    debtors = [loan_out(x) for x in con.execute(
        LOAN_SELECT + f" WHERE l.returned IS NULL AND l.due<? {'AND b.dept=?' if one_dept else ''} ORDER BY l.due", [t] + da)]
    return {"from": A, "to": B, "dept": dept or "all", "issues": len(rows), "returns": len(rets),
            "visitors": len({x["reader_id"] for x in rows}), "late_returns": sum(1 for x in rets if x["late"]),
            "new_readers": new_readers, "overdue_now": overdue_now, "by_dept": by_dept, "top": top,
            "by_cat": sorted(({"cat": k, "n": len(v)} for k, v in cat_readers.items()), key=lambda x: -x["n"]),
            "by_lang": sorted(({"lang": k, "n": v} for k, v in by_lang.items()), key=lambda x: -x["n"]),
            "by_staff": sorted(({"name": names.get(k, ""), "n": v} for k, v in by_staff.items()), key=lambda x: -x["n"]),
            "series": series, "step": step, "debtors": debtors}


@app.get("/api/reports")
def report(frm: str = "", to: str = "", dept: str = "all", user=Depends(admin_user), con=Depends(get_con)):
    return build_report(con, frm, to, dept)


CAT_RU = {"worker": "Работает", "pupil": "Школьник", "student": "Студент", "pens": "Пенсионер", "other": "Другое"}
LANG_RU = {"kg": "кыргызский", "ru": "русский", "uz": "узбекский", "en": "английский", "": "не указан"}
PT_RU = {"passport": "Паспорт", "birth": "Свидетельство о рождении", "student": "Студенческий билет", "pension": "Пенсионное удостоверение",
         "ticket": "Читательский билет", "other": "Другой документ"}


@app.get("/api/reports.xlsx")
def report_xlsx(frm: str = "", to: str = "", dept: str = "all", user=Depends(admin_user), con=Depends(get_con)):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    r = build_report(con, frm, to, dept)
    dname = {x["id"]: x["name_ru"] for x in con.execute("SELECT id, name_ru FROM depts")}
    fa, fb = dt.date.fromisoformat(r["from"]).strftime("%d.%m.%Y"), dt.date.fromisoformat(r["to"]).strftime("%d.%m.%Y")
    wb = Workbook()
    head_fill, bold = PatternFill("solid", fgColor="D8EAEC"), Font(bold=True)

    def sheet(ws, title, header, rows, widths):
        ws.title = title
        ws.append([f"{db.get_setting(con, 'library_name')}. {title}, {fa} – {fb}" + (f", {dname.get(dept, dept)}" if dept != "all" else "")])
        ws["A1"].font = Font(bold=True, size=12)
        ws.append([])
        ws.append(header)
        for c in ws[3]:
            c.font, c.fill = bold, head_fill
        for row in rows:
            ws.append(row)
        for i, w in enumerate(widths):
            ws.column_dimensions[chr(65 + i)].width = w
        ws.freeze_panes = "A4"

    sheet(wb.active, "Сводка", ["Показатель", "Значение"], [
        ["Выдано книг", r["issues"]], ["Возвращено книг", r["returns"]], ["Читателей брали книги", r["visitors"]],
        ["Новых читателей записано", r["new_readers"]], ["Вернули позже срока", r["late_returns"]],
        ["Просрочено сейчас", r["overdue_now"]]], [34, 14])
    sheet(wb.create_sheet(), "По отделам", ["Отдел", "Выдано", "Возвращено", "Читателей"],
          [[x["name_ru"], x["issues"], x["returns"], x["readers"]] for x in r["by_dept"]], [28, 12, 12, 12])
    sheet(wb.create_sheet(), "Популярные книги", ["Место", "Инв. номер", "Название", "Автор", "Отдел", "Выдач"],
          [[i + 1, x["inv"], x["title"], x["author"], dname.get(x["dept"], ""), x["n"]] for i, x in enumerate(r["top"])], [8, 12, 40, 24, 22, 8])
    sheet(wb.create_sheet(), "Читатели", ["Кто читатель", "Человек"], [[CAT_RU.get(x["cat"], x["cat"]), x["n"]] for x in r["by_cat"]], [24, 12])
    sheet(wb.create_sheet(), "Языки", ["Язык книги", "Выдач"], [[LANG_RU.get(x["lang"], x["lang"]), x["n"]] for x in r["by_lang"]], [20, 10])
    sheet(wb.create_sheet(), "По дням" if r["step"] == "day" else "По месяцам", ["Дата" if r["step"] == "day" else "Месяц", "Выдано"],
          [[dt.date.fromisoformat(x["label"]).strftime("%d.%m.%Y") if r["step"] == "day" else x["label"], x["n"]] for x in r["series"]], [14, 10])
    sheet(wb.create_sheet(), "Сотрудники", ["Сотрудник", "Выдал(а) книг"], [[x["name"], x["n"]] for x in r["by_staff"]], [30, 14])
    t = db.today()
    sheet(wb.create_sheet(), "Должники", ["Читатель", "Билет", "Телефон", "Книга", "Инв. номер", "Отдел", "Вернуть до", "Дней просрочки", "Залог", "Ячейка"],
          [[f"{x['reader']['last']} {x['reader']['first']} {x['reader']['patr']}".strip(), x["reader"]["ticket"], x["reader"]["phone"], x["book"]["title"],
            x["book"]["inv"], dname.get(x["book"]["dept"], ""), dt.date.fromisoformat(x["due"]).strftime("%d.%m.%Y"),
            (t - dt.date.fromisoformat(x["due"])).days, PT_RU.get(x["pledge_type"], ""), x["cell"]] for x in r["debtors"]],
          [30, 12, 16, 34, 12, 20, 12, 10, 24, 8])
    for ws in wb.worksheets:
        for row in ws.iter_rows(min_row=1):
            for c in row:
                if isinstance(c.value, str) and c.value[:1] in ("=", "+", "-", "@"):
                    c.data_type = "s"  # текст вроде «=HYPERLINK(...)» не станет формулой в Excel
                if c.row >= 4:
                    c.alignment = Alignment(vertical="top", wrap_text=True)
    buf = io.BytesIO()
    wb.save(buf)
    with con:
        db.log(con, user["id"], "report", text=f"{fa} – {fb}")
    name = f"okurman-otchet-{r['from']}_{r['to']}.xlsx"
    return Response(content=buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------- напоминание в WhatsApp ----------------------------------------
@app.post("/api/readers/{rid}/remind")
def remind(rid: int, user=Depends(current_user), con=Depends(get_con)):
    """Отмечает, что читателю напомнили (само сообщение отправляет библиотекарь в WhatsApp)."""
    if not con.execute("SELECT 1 FROM readers WHERE id=?", (rid,)).fetchone():
        err("not_found", 404)
    sc = scope_for(user, None)
    args = [db.today().isoformat(), rid, db.today().isoformat()] + ([sc] if sc else [])
    with con:
        n = con.execute(f"""UPDATE loans SET reminded=? WHERE reader_id=? AND returned IS NULL AND due<?
                            {"AND inv IN (SELECT inv FROM books WHERE dept=?)" if sc else ""}""", args).rowcount
        db.log(con, user["id"], "remind", reader_id=rid, text=str(n))
    return {"ok": True, "marked": n}


# ---------- связь и состояние базы ---------------------------------------
@app.get("/api/ping")
def ping(con=Depends(get_con)):
    """Компьютеры спрашивают раз в 30 секунд: жив ли сервер и что изменилось."""
    last = con.execute("SELECT MAX(id) FROM logs").fetchone()[0] or 0
    return {"ok": True, "rev": last, "time": db.now().isoformat(sep=" ")}


@app.get("/api/admin/health")
def health(user=Depends(admin_user), con=Depends(get_con)):
    integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
    fk = con.execute("PRAGMA foreign_key_check").fetchall()
    size = os.path.getsize(db.DB_PATH) + (os.path.getsize(db.DB_PATH + "-wal") if os.path.exists(db.DB_PATH + "-wal") else 0)
    backups = sorted(f for f in os.listdir(db.BACKUPS) if f.endswith(".db")) if os.path.isdir(db.BACKUPS) else []
    free = shutil.disk_usage(db.DATA).free
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("readers", "books", "loans", "staff", "logs")}
    active_sessions = con.execute("SELECT COUNT(*) FROM sessions WHERE expires>?", (db.now().isoformat(sep=" "),)).fetchone()[0]
    return {"ok": integrity == "ok" and not fk, "integrity": integrity, "fk_errors": len(fk), "size_mb": round(size / 1048576, 2),
            "free_gb": round(free / 1073741824, 1), "backups": len(backups), "last_backup": backups[-1][8:18] if backups else None,
            "counts": counts, "sessions": active_sessions}


# ---------- страницы ---------------------------------------------------
@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    if request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


@app.exception_handler(HTTPException)
async def http_err(request, exc):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC, "index.html"), headers={"Cache-Control": "no-cache"})


app.mount("/static", StaticFiles(directory=STATIC), name="static")


def backup_loop():
    while True:
        try:
            db.backup()
        except Exception as e:  # копия не должна ронять программу
            print("Резервная копия не создана:", e)
        time.sleep(6 * 3600)




def run():
    import socket
    import uvicorn
    port = int(os.environ.get("OKURMAN_PORT", "8080"))
    try:
        ip = socket.gethostbyname(socket.gethostname())
    except OSError:
        ip = "127.0.0.1"
    print("\n  Окурман запущен.")
    print(f"  На этом компьютере:      http://localhost:{port}")
    print(f"  На других компьютерах:   http://{ip}:{port}")
    print("  Не закрывайте это окно, пока библиотека работает.\n")
    uvicorn.run(app, host=os.environ.get("OKURMAN_HOST", "0.0.0.0"), port=port, log_level="warning")


if __name__ == "__main__":
    run()
