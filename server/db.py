"""База данных Окурман (SQLite).

Одна база на сервере библиотеки. Все рабочие места открывают программу через браузер,
сервер — единственный, кто пишет в файл, поэтому SQLite здесь безопасен.
"""
import datetime as dt
import hashlib
import hmac
import os
import secrets
import sqlite3
import threading

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.environ.get("OKURMAN_DATA", os.path.join(BASE, "data"))
DB_PATH = os.path.join(DATA, "okurman.db")
BACKUPS = os.path.join(DATA, "backups")

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(
  key TEXT PRIMARY KEY,
  value TEXT
);
CREATE TABLE IF NOT EXISTS depts(
  id TEXT PRIMARY KEY,
  name_ru TEXT NOT NULL,
  name_kg TEXT NOT NULL,
  desc_ru TEXT NOT NULL DEFAULT '',
  desc_kg TEXT NOT NULL DEFAULT '',
  term INTEGER,                         -- дней по умолчанию; 0 = только в зале; NULL = не выдаёт
  issues INTEGER NOT NULL DEFAULT 1,
  icon TEXT NOT NULL DEFAULT 'book',
  color TEXT NOT NULL DEFAULT 'new',
  sort INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS staff(
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('admin','lib')),
  dept TEXT REFERENCES depts(id),
  pin_hash TEXT NOT NULL,
  pin_salt TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1,
  failed INTEGER NOT NULL DEFAULT 0,
  locked_until TEXT
);
CREATE TABLE IF NOT EXISTS sessions(
  token TEXT PRIMARY KEY,
  staff_id INTEGER NOT NULL REFERENCES staff(id),
  expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS readers(
  id INTEGER PRIMARY KEY,
  ticket TEXT NOT NULL UNIQUE,
  ticket_no INTEGER NOT NULL,
  last TEXT NOT NULL,
  first TEXT NOT NULL,
  patr TEXT NOT NULL DEFAULT '',
  nationality TEXT NOT NULL DEFAULT '',
  birth TEXT,
  place TEXT NOT NULL DEFAULT '',
  profession TEXT NOT NULL DEFAULT '',
  cat TEXT NOT NULL DEFAULT 'other',
  edu TEXT NOT NULL DEFAULT '',
  address TEXT NOT NULL DEFAULT '',
  phone TEXT NOT NULL,
  phone_digits TEXT NOT NULL DEFAULT '',
  rules_ok INTEGER NOT NULL DEFAULT 1,
  registered TEXT NOT NULL,
  created_by INTEGER REFERENCES staff(id),
  search TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS readers_search ON readers(search);
CREATE TABLE IF NOT EXISTS books(
  inv TEXT PRIMARY KEY,                 -- инвентарный номер (как в КАБИС)
  title TEXT NOT NULL,
  author TEXT NOT NULL DEFAULT '',
  year INTEGER,
  lang TEXT NOT NULL DEFAULT '',
  aud TEXT NOT NULL DEFAULT 'adult',
  dept TEXT REFERENCES depts(id),
  bbk TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT 'manual',
  updated TEXT,
  search TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS books_dept ON books(dept);
CREATE TABLE IF NOT EXISTS loans(
  id INTEGER PRIMARY KEY,
  reader_id INTEGER NOT NULL REFERENCES readers(id),
  inv TEXT NOT NULL REFERENCES books(inv),
  issued TEXT NOT NULL,
  due TEXT NOT NULL,
  returned TEXT,
  pledge_type TEXT NOT NULL,
  pledge_last4 TEXT NOT NULL DEFAULT '',
  cell TEXT NOT NULL,
  issued_by INTEGER REFERENCES staff(id),
  returned_by INTEGER REFERENCES staff(id),
  created_at TEXT NOT NULL
);
-- одна книга не может быть выдана два раза одновременно
CREATE UNIQUE INDEX IF NOT EXISTS loans_one_active ON loans(inv) WHERE returned IS NULL;
CREATE INDEX IF NOT EXISTS loans_reader ON loans(reader_id);
CREATE TABLE IF NOT EXISTS logs(
  id INTEGER PRIMARY KEY,
  at TEXT NOT NULL,
  staff_id INTEGER REFERENCES staff(id),
  type TEXT NOT NULL,
  inv TEXT,
  reader_id INTEGER,
  text TEXT NOT NULL DEFAULT ''
);
"""

REMIND_TEXT = """Саламатсызбы, {имя}!
Бул китепканадан эскертүү. Китепти кайтаруу мөөнөтү өтүп кетти:
{книги}
Сураныч, жакын арада китепканага келиңиз. Рахмат!

Здравствуйте, {имя}!
Это напоминание из библиотеки. Срок возврата книги прошёл:
{книги}
Пожалуйста, зайдите в библиотеку в ближайшее время. Спасибо!

{библиотека}"""

DEFAULT_DEPTS = [
    # id, название RU, название KG, описание RU, описание KG, срок (0 = только в зале, None = не выдаёт), выдаёт?, значок, цвет, порядок
    ("abon", "Абонемент", "Абонемент", "Книги на дом для взрослых читателей", "Чоң окурмандарга үйгө китеп", 14, 1, "home", "abon", 1),
    ("hall", "Читальный зал", "Окуу залы", "Словари, энциклопедии и редкие книги. Читают только в зале",
     "Сөздүктөр, энциклопедиялар жана сейрек китептер. Залда гана окулат", 0, 1, "lamp", "hall", 2),
    ("nur", "Филиал «Нур Келечек»", "«Нур Келечек» филиалы", "Филиал библиотеки", "Китепкананын филиалы", 14, 1, "pin", "nur", 3),
    ("smu", "Филиал СМУ", "СМУ филиалы", "Филиал библиотеки", "Китепкананын филиалы", 14, 1, "pin", "smu", 4),
    ("hosp", "Библиотека в городской больнице", "Шаардык оорукананын китепканасы", "Книги для пациентов и сотрудников больницы",
     "Бейтаптар жана оорукананын кызматкерлери үчүн китептер", 14, 1, "cross", "hosp", 5),
    ("village", "Филиал в селе Кыргызстан", "Кыргызстан айылындагы филиал", "Сельский филиал библиотеки", "Китепкананын айылдык филиалы",
     14, 1, "mountain", "village", 6),
    ("youth", "Молодёжная библиотека", "Жаштар китепканасы", "Книги для молодёжи и студентов", "Жаштар жана студенттер үчүн китептер",
     14, 1, "users", "youth", 7),
    ("kids", "Детская библиотека", "Балдар китепканасы", "Книги для детей и подростков", "Балдар жана өспүрүмдөр үчүн китептер", 14, 1, "star", "kids", 8),
    ("mobile", "Передвижная библиотека, техникум «Маданият»", "Көчмө китепкана, «Маданият» техникуму",
     "Выездная библиотека для студентов техникума", "Техникумдун студенттери үчүн көчмө китепкана", 14, 1, "bus", "mobile", 9),
    ("cat", "Отдел каталогизации", "Каталогдоо бөлүмү", "Описывает новые книги и сверяет каталог с КАБИС",
     "Жаңы китептерди сүрөттөп, каталогду КАБИС менен салыштырат", None, 0, "cards", "cat", 10),
]

_lock = threading.Lock()


def now():
    return dt.datetime.now().replace(microsecond=0)


def today():
    return dt.date.today()


def connect():
    os.makedirs(DATA, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=15, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA journal_mode=WAL")
    return con


def init():
    con = connect()
    with con:
        con.executescript(SCHEMA)
        cols = {r["name"] for r in con.execute("PRAGMA table_info(staff)")}
        if "code_key" not in cols:  # вход по личному коду без выбора имени
            con.execute("ALTER TABLE staff ADD COLUMN code_key TEXT")
        con.execute("CREATE UNIQUE INDEX IF NOT EXISTS staff_code ON staff(code_key) WHERE code_key IS NOT NULL")
        con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('code_secret',?)", (secrets.token_hex(32),))
        for c in ("left_reason", "left_date", "deleted"):  # deleted = дата удаления учётной записи (строка остаётся для журнала)  # уволен / на пенсии / отпуск — сотрудник не удаляется
            if c not in cols:
                con.execute(f"ALTER TABLE staff ADD COLUMN {c} TEXT")
        if "extended" not in {r["name"] for r in con.execute("PRAGMA table_info(loans)")}:
            con.execute("ALTER TABLE loans ADD COLUMN extended INTEGER NOT NULL DEFAULT 0")
        if "reminded" not in {r["name"] for r in con.execute("PRAGMA table_info(loans)")}:
            con.execute("ALTER TABLE loans ADD COLUMN reminded TEXT")  # когда последний раз напомнили читателю
        con.execute("CREATE INDEX IF NOT EXISTS loans_issued ON loans(issued)")
        if not con.execute("SELECT 1 FROM depts LIMIT 1").fetchone():
            con.executemany(
                "INSERT INTO depts(id,name_ru,name_kg,desc_ru,desc_kg,term,issues,icon,color,sort) VALUES(?,?,?,?,?,?,?,?,?,?)",
                DEFAULT_DEPTS,
            )
        for k, v in (("library_name", "Областная библиотека, Манас"), ("ticket_next", "1"), ("hall_close", "18:00"),
                     ("remind_text", REMIND_TEXT)):
            con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
    con.close()


def get_setting(con, key, default=None):
    r = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r else default


def set_setting(con, key, value):
    con.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


# --- PIN ---------------------------------------------------------------
def hash_pin(pin, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), 120_000).hex()
    return h, salt


def check_pin(pin, h, salt):
    return secrets.compare_digest(hash_pin(pin, salt)[0], h)


def code_key(con, code):
    """Метка для поиска сотрудника по коду входа: сам код в базе не хранится."""
    secret = get_setting(con, "code_secret")
    return hmac.new(bytes.fromhex(secret), code.encode(), hashlib.sha256).hexdigest()


# --- поиск -------------------------------------------------------------
def norm(s):
    """Нижний регистр, ё→е: поиск не зависит от регистра (SQLite LOWER не знает кириллицу)."""
    return (s or "").lower().replace("ё", "е").strip()


def reader_search_text(r):
    return norm(" ".join([r.get("last", ""), r.get("first", ""), r.get("patr", ""), r.get("ticket", "")]))


def book_search_text(b):
    return norm(" ".join([str(b.get("inv", "")), b.get("title", ""), b.get("author", "")]))


def digits(s):
    return "".join(ch for ch in (s or "") if ch.isdigit())


# --- журнал ------------------------------------------------------------
def log(con, staff_id, type_, inv=None, reader_id=None, text=""):
    con.execute(
        "INSERT INTO logs(at,staff_id,type,inv,reader_id,text) VALUES(?,?,?,?,?,?)",
        (now().isoformat(sep=" "), staff_id, type_, inv, reader_id, text),
    )


# --- резервные копии ---------------------------------------------------
def backup(keep=30):
    """Копия базы в data/backups раз в день. Хранит последние 30 копий."""
    with _lock:
        os.makedirs(BACKUPS, exist_ok=True)
        path = os.path.join(BACKUPS, f"okurman-{today().isoformat()}.db")
        if not os.path.exists(path):
            src = connect()
            dst = sqlite3.connect(path)
            with dst:
                src.backup(dst)
            dst.close()
            src.close()
        files = sorted(f for f in os.listdir(BACKUPS) if f.startswith("okurman-") and f.endswith(".db"))
        for f in files[:-keep]:
            os.remove(os.path.join(BACKUPS, f))
        return path


def backup_to(path):
    src = connect()
    dst = sqlite3.connect(path)
    with dst:
        src.backup(dst)
    dst.close()
    src.close()
