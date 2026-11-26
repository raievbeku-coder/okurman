"""Собирает демо-версию для показа в браузере (без сервера) из static/ и tools/mock.js.
Запуск: python tools/build_demo.py <папка-вывода>"""
import os, re, shutil, sys
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, "demo-build")
os.makedirs(out, exist_ok=True)
src = open(os.path.join(BASE, "static/index.html"), encoding="utf-8").read()
css = re.search(r"<style>\n(.*?)</style>", src, re.S).group(1).replace("url(/static/fonts/", "url(fonts/")
body = src[src.index("<body>") + 6:src.index("<script src=")].replace("/static/logo.svg", "logo.svg")
body = body.replace("</header>\n", '</header>\n<div class="proto"><span data-i18n="demo"></span> <button type="button" class="lnk demoreset" id="demoReset" data-i18n="demo_reset"></button></div>\n', 1)
page = f'<title>Окурман</title>\n<meta name="claude:viewport-fit-sides" content="cover">\n<style>\n{css}</style>\n{body.strip()}\n<script src="mock.js"></script>\n<script src="app.js"></script>\n'
open(os.path.join(out, "okurman-demo.html"), "w", encoding="utf-8").write(page)
js = open(os.path.join(BASE, "static/app.js"), encoding="utf-8").read().replace("/static/logo.svg", "logo.svg")
js = js.replace("ru:{proto:'',", "ru:{proto:'',demo:'Демо-версия: читатели и книги вымышленные. Записи сохраняются на этом устройстве.',demo_reset:'Начать демо заново',err_demo_xlsx:'В демо-версии загрузка работает только с CSV. Настоящая программа принимает и Excel.',", 1)
js = js.replace("kg:{proto:'',", "kg:{proto:'',demo:'Демо-версия: окурмандар жана китептер ойдон чыгарылган. Жазуулар ушул түзмөктө сакталат.',demo_reset:'Демону башынан баштоо',err_demo_xlsx:'Демо-версияда CSV гана жүктөлөт. Чыныгы программа Excel файлын да кабыл алат.',", 1)
open(os.path.join(out, "app.js"), "w", encoding="utf-8").write(js)
shutil.copy(os.path.join(BASE, "tools/mock.js"), os.path.join(out, "mock.js"))
shutil.copy(os.path.join(BASE, "static/logo.svg"), os.path.join(out, "logo.svg"))
shutil.rmtree(os.path.join(out, "fonts"), ignore_errors=True)
shutil.copytree(os.path.join(BASE, "static/fonts"), os.path.join(out, "fonts"))
print("Демо собрано:", out)
