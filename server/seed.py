"""Демо-данные для показа программы. Запуск: python -m server.seed
Пишет в отдельную папку data-demo, рабочую базу не трогает (если OKURMAN_DATA задан как data-demo).
Читатели и книги вымышленные. Коды входа сотрудников — в словаре CODES ниже.
"""
import datetime as dt
import os

from . import db

BOOKS = [
    ("004512", "Жамийла", "Айтматов Ч.", 2018, "kg", "adult", "abon"),
    ("004513", "Джамиля", "Айтматов Ч.", 2016, "ru", "adult", "abon"),
    ("004514", "Ак кеме", "Айтматов Ч.", 2019, "kg", "adult", "abon"),
    ("004515", "Белый пароход", "Айтматов Ч.", 2015, "ru", "adult", "abon"),
    ("004602", "Ырлар", "Тоголок Молдо", 2012, "kg", "adult", "abon"),
    ("004700", "Ажар", "Баялинов К.", 2011, "kg", "adult", "abon"),
    ("004701", "Кең-Суу", "Сыдыкбеков Т.", 2013, "kg", "adult", "abon"),
    ("005120", "Война и мир. Том 1", "Толстой Л. Н.", 2014, "ru", "adult", "abon"),
    ("005300", "Ўтган кунлар", "Абдулла Қодирий", 2017, "uz", "adult", "abon"),
    ("004702", "Кыргыз эл жомоктору", "Эл оозунан", 2022, "kg", "kid", "kids"),
    ("005121", "Сказки", "Пушкин А. С.", 2020, "ru", "kid", "kids"),
    ("005122", "Приключения Незнайки и его друзей", "Носов Н. Н.", 2021, "ru", "kid", "kids"),
    ("005123", "Конёк-Горбунок", "Ершов П. П.", 2019, "ru", "kid", "kids"),
    ("005301", "Сариқ девни миниб", "Худойберди Тўхтабоев", 2019, "uz", "kid", "kids"),
    ("004601", "Манас эпосу. 1-китеп", "Каралаев С. (айтуучу)", 2010, "kg", "adult", "hall"),
    ("006001", "Кыргыз тилинин түшүндүрмө сөздүгү", "Түзгөн: Абдулдаев Э.", 2010, "kg", "adult", "hall"),
    ("006002", "Кыргызстан. 1-том", "Улуттук энциклопедия", 2008, "kg", "adult", "hall"),
    ("006003", "Большой толковый словарь русского языка", "Кузнецов С. А. (ред.)", 2014, "ru", "adult", "hall"),
    ("007001", "Сынган кылыч", "Касымбеков Т.", 2015, "kg", "adult", "nur"),
    ("007002", "Делбирим", "Жусупов К.", 2018, "kg", "adult", "smu"),
    ("007003", "Записки врача", "Вересаев В. В.", 2012, "ru", "adult", "hosp"),
    ("007004", "Чолпонбай", "Абылкасымова А.", 2019, "kg", "kid", "village"),
    ("007005", "Жаштык", "Токомбаев А.", 2020, "kg", "adult", "youth"),
    ("007006", "Маданият тарыхы", "Окуу китеби", 2021, "kg", "adult", "mobile"),
]
# Коды входа демо-сотрудников (6 цифр). В настоящей программе коды задаёт главный администратор.
CODES = {"Алиева Бермет": "482615", "Жумабаева Асель": "735142", "Ниязова Айнура": "300303",
         "Сатаров Бакыт": "400404", "Каримова Динара": "500505", "Токтогулова Айнагүл": "600606",
         "Бекова Айпери": "710710"}
# Жумабаева Асель работает на абонементе и имеет полный доступ: добавляет сотрудников и выдаёт им коды.
STAFF = [("Алиева Бермет", "admin", None), ("Жумабаева Асель", "admin", "abon"), ("Ниязова Айнура", "lib", "kids"),
         ("Сатаров Бакыт", "lib", "hall"), ("Каримова Динара", "lib", "cat"),
         ("Токтогулова Айнагүл", "lib", "nur"), ("Бекова Айпери", "lib", "abon")]
READERS = [
    ("Асанова", "Айгерим", "Бакытовна", "pupil", "№ 5 мектеп, 9-класс", "0555 00 11 21", -81),
    ("Токтосунов", "Нурлан", "Эрматович", "worker", "Шаардык оорукана", "0700 00 22 31", -74),
    ("Каримова", "Зарина", "Шавкатовна", "student", "ЖАМУ, 2-курс", "0772 00 33 41", -60),
    ("Мамытов", "Эрлан", "Сатыбалдиевич", "pens", "", "0554 00 44 51", -52),
    ("Юсупов", "Алишер", "Рустамович", "pupil", "№ 14 мектеп, 7-класс", "0708 00 55 61", -30),
    ("Осмонова", "Гүлнара", "Канатбековна", "worker", "№ 1 бала бакча", "0777 00 66 71", -12),
]
# (читатель, книга, выдана дней назад, срок дней, вернули дней назад или None, документ, 4 цифры, ячейка, сотрудник)
LOANS = [
    (1, "004514", 10, 14, None, "birth", "0417", "12", 2), (2, "005120", 25, 14, None, "passport", "2290", "3", 2),
    (3, "005300", 20, 14, None, "student", "7781", "7", 2), (5, "005122", 5, 14, None, "birth", "1102", "15", 3),
    (4, "004701", 40, 14, None, "pension", "5530", "1", 2), (1, "005121", 40, 14, 28, "birth", "0417", "12", 3),
    (1, "004512", 70, 14, 58, "birth", "0417", "9", 2), (2, "004602", 60, 14, 50, "passport", "2290", "4", 2),
    (6, "004700", 1, 14, None, "passport", "9034", "20", 2), (3, "006001", 0, 0, None, "ticket", "", "4", 4), (6, "007001", 3, 14, None, "passport", "9034", "2", 6),
]


def seed():
    db.init()
    con = db.connect()
    if con.execute("SELECT 1 FROM staff LIMIT 1").fetchone():
        print("В базе уже есть данные, демо не добавлено:", db.DB_PATH)
        return
    t = db.today()
    with con:
        for name, role, dept in STAFF:
            code = CODES[name]
            h, s = db.hash_pin(code)
            con.execute("INSERT INTO staff(name,role,dept,pin_hash,pin_salt,code_key) VALUES(?,?,?,?,?,?)",
                        (name, role, dept, h, s, db.code_key(con, code)))
        for inv, title, author, year, lang, aud, dept in BOOKS:
            b = dict(inv=inv, title=title, author=author, year=year, lang=lang, aud=aud, dept=dept, source="demo")
            b["search"] = db.book_search_text(b)
            con.execute("INSERT INTO books(inv,title,author,year,lang,aud,dept,source,search) VALUES(:inv,:title,:author,:year,:lang,:aud,:dept,:source,:search)", b)
        for i, (last, first, patr, cat, place, phone, reg) in enumerate(READERS):
            n = 2581 + i * 2
            r = dict(ticket=f"{n}/{t.year}", ticket_no=n, last=last, first=first, patr=patr, cat=cat, place=place, phone=phone,
                     phone_digits=db.digits(phone), registered=(t + dt.timedelta(days=reg)).isoformat())
            r["search"] = db.reader_search_text(r)
            con.execute("""INSERT INTO readers(ticket,ticket_no,last,first,patr,cat,place,phone,phone_digits,registered,search)
                           VALUES(:ticket,:ticket_no,:last,:first,:patr,:cat,:place,:phone,:phone_digits,:registered,:search)""", r)
        db.set_setting(con, "ticket_next", 2593)
        for rid, inv, ago, term, back, pt, l4, cell, sid in LOANS:
            issued = t - dt.timedelta(days=ago)
            con.execute("""INSERT INTO loans(reader_id,inv,issued,due,returned,pledge_type,pledge_last4,cell,issued_by,returned_by,created_at)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                        (rid, inv, issued.isoformat(), (issued + dt.timedelta(days=term)).isoformat(),
                         (t - dt.timedelta(days=back)).isoformat() if back is not None else None, pt, l4, cell, sid,
                         sid if back is not None else None, f"{issued.isoformat()} 10:00:00"))
    con.close()
    print("Демо-данные добавлены:", db.DB_PATH)


if __name__ == "__main__":
    seed()
