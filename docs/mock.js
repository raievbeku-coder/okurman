/* Демо: имитация сервера Окурман прямо в браузере.
   Повторяет правила настоящего сервера (server/main.py). Данные вымышленные и живут до перезагрузки страницы. */
(function(){
const DAY=864e5,T=new Date();T.setHours(0,0,0,0);
const iso=d=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
const addD=n=>iso(new Date(T.getTime()+n*DAY));
const nowS=()=>{const d=new Date();return iso(d)+' '+d.toTimeString().slice(0,8)};
const at=(h,m)=>iso(T)+` ${String(h).padStart(2,'0')}:${String(m).padStart(2,'0')}:00`;
const norm=s=>String(s||'').toLowerCase().replace(/ё/g,'е').trim();
const digits=s=>String(s||'').replace(/\D/g,'');

const REMIND="Саламатсызбы, {имя}!\nБул китепканадан эскертүү. Китепти кайтаруу мөөнөтү өтүп кетти:\n{книги}\nСураныч, жакын арада китепканага келиңиз. Рахмат!\n\nЗдравствуйте, {имя}!\nЭто напоминание из библиотеки. Срок возврата книги прошёл:\n{книги}\nПожалуйста, зайдите в библиотеку в ближайшее время. Спасибо!\n\n{библиотека}";
const db={settings:{library_name:'Областная библиотека, Манас',ticket_next:'2593',hall_close:'18:00',remind_text:REMIND},token:null,
 depts:[{"id": "abon", "name_ru": "Абонемент", "name_kg": "Абонемент", "desc_ru": "Книги на дом для взрослых читателей", "desc_kg": "Чоң окурмандарга үйгө китеп", "term": 14, "issues": true, "icon": "home", "color": "abon", "sort": 1}, {"id": "hall", "name_ru": "Читальный зал", "name_kg": "Окуу залы", "desc_ru": "Словари, энциклопедии и редкие книги. Читают только в зале", "desc_kg": "Сөздүктөр, энциклопедиялар жана сейрек китептер. Залда гана окулат", "term": 0, "issues": true, "icon": "lamp", "color": "hall", "sort": 2}, {"id": "nur", "name_ru": "Филиал «Нур Келечек»", "name_kg": "«Нур Келечек» филиалы", "desc_ru": "Филиал библиотеки", "desc_kg": "Китепкананын филиалы", "term": 14, "issues": true, "icon": "pin", "color": "nur", "sort": 3}, {"id": "smu", "name_ru": "Филиал СМУ", "name_kg": "СМУ филиалы", "desc_ru": "Филиал библиотеки", "desc_kg": "Китепкананын филиалы", "term": 14, "issues": true, "icon": "pin", "color": "smu", "sort": 4}, {"id": "hosp", "name_ru": "Библиотека в городской больнице", "name_kg": "Шаардык оорукананын китепканасы", "desc_ru": "Книги для пациентов и сотрудников больницы", "desc_kg": "Бейтаптар жана оорукананын кызматкерлери үчүн китептер", "term": 14, "issues": true, "icon": "cross", "color": "hosp", "sort": 5}, {"id": "village", "name_ru": "Филиал в селе Кыргызстан", "name_kg": "Кыргызстан айылындагы филиал", "desc_ru": "Сельский филиал библиотеки", "desc_kg": "Китепкананын айылдык филиалы", "term": 14, "issues": true, "icon": "mountain", "color": "village", "sort": 6}, {"id": "youth", "name_ru": "Молодёжная библиотека", "name_kg": "Жаштар китепканасы", "desc_ru": "Книги для молодёжи и студентов", "desc_kg": "Жаштар жана студенттер үчүн китептер", "term": 14, "issues": true, "icon": "users", "color": "youth", "sort": 7}, {"id": "kids", "name_ru": "Детская библиотека", "name_kg": "Балдар китепканасы", "desc_ru": "Книги для детей и подростков", "desc_kg": "Балдар жана өспүрүмдөр үчүн китептер", "term": 14, "issues": true, "icon": "star", "color": "kids", "sort": 8}, {"id": "mobile", "name_ru": "Передвижная библиотека, техникум «Маданият»", "name_kg": "Көчмө китепкана, «Маданият» техникуму", "desc_ru": "Выездная библиотека для студентов техникума", "desc_kg": "Техникумдун студенттери үчүн көчмө китепкана", "term": 14, "issues": true, "icon": "bus", "color": "mobile", "sort": 9}, {"id": "cat", "name_ru": "Отдел каталогизации", "name_kg": "Каталогдоо бөлүмү", "desc_ru": "Описывает новые книги и сверяет каталог с КАБИС", "desc_kg": "Жаңы китептерди сүрөттөп, каталогду КАБИС менен салыштырат", "term": null, "issues": false, "icon": "cards", "color": "cat", "sort": 10}],
 staff:[[1,'Алиева Бермет','admin',null],[2,'Жумабаева Асель','admin','abon'],[3,'Ниязова Айнура','lib','kids'],[4,'Сатаров Бакыт','lib','hall'],[5,'Каримова Динара','lib','cat'],[6,'Токтогулова Айнагүл','lib','nur'],[7,'Бекова Айпери','lib','abon']]
   .map(([id,name,role,dept])=>({id,name,role,dept,pin:({1:'482615',2:'735142',3:'300303',4:'400404',5:'500505',6:'600606',7:'710710'})[id],active:true,failed:0,locked:0,left_reason:null,left_date:null})),
 books:[
  ['004512','Жамийла','Айтматов Ч.',2018,'kg','adult','abon'],['004513','Джамиля','Айтматов Ч.',2016,'ru','adult','abon'],['004514','Ак кеме','Айтматов Ч.',2019,'kg','adult','abon'],
  ['004515','Белый пароход','Айтматов Ч.',2015,'ru','adult','abon'],['004602','Ырлар','Тоголок Молдо',2012,'kg','adult','abon'],['004700','Ажар','Баялинов К.',2011,'kg','adult','abon'],
  ['004701','Кең-Суу','Сыдыкбеков Т.',2013,'kg','adult','abon'],['005120','Война и мир. Том 1','Толстой Л. Н.',2014,'ru','adult','abon'],['005300','Ўтган кунлар','Абдулла Қодирий',2017,'uz','adult','abon'],
  ['004702','Кыргыз эл жомоктору','Эл оозунан',2022,'kg','kid','kids'],['005121','Сказки','Пушкин А. С.',2020,'ru','kid','kids'],['005122','Приключения Незнайки и его друзей','Носов Н. Н.',2021,'ru','kid','kids'],
  ['005123','Конёк-Горбунок','Ершов П. П.',2019,'ru','kid','kids'],['005301','Сариқ девни миниб','Худойберди Тўхтабоев',2019,'uz','kid','kids'],
  ['004601','Манас эпосу. 1-китеп','Каралаев С. (айтуучу)',2010,'kg','adult','hall'],['006001','Кыргыз тилинин түшүндүрмө сөздүгү','Түзгөн: Абдулдаев Э.',2010,'kg','adult','hall'],
  ['006002','Кыргызстан. 1-том','Улуттук энциклопедия',2008,'kg','adult','hall'],['006003','Большой толковый словарь русского языка','Кузнецов С. А. (ред.)',2014,'ru','adult','hall'],
  ['007001','Сынган кылыч','Касымбеков Т.',2015,'kg','adult','nur'],['007002','Делбирим','Жусупов К.',2018,'kg','adult','smu'],['007003','Записки врача','Вересаев В. В.',2012,'ru','adult','hosp'],
  ['007004','Чолпонбай','Абылкасымова А.',2019,'kg','kid','village'],['007005','Жаштык','Токомбаев А.',2020,'kg','adult','youth'],['007006','Маданият тарыхы','Окуу китеби',2021,'kg','adult','mobile']]
   .map(([inv,title,author,year,lang,aud,dept])=>({inv,title,author,year,lang,aud,dept,bbk:''})),
 readers:[['Асанова','Айгерим','Бакытовна','pupil','№ 5 мектеп, 9-класс','0555 00 11 21',-81],['Токтосунов','Нурлан','Эрматович','worker','Шаардык оорукана','0700 00 22 31',-74],
  ['Каримова','Зарина','Шавкатовна','student','ЖАМУ, 2-курс','0772 00 33 41',-60],['Мамытов','Эрлан','Сатыбалдиевич','pens','','0554 00 44 51',-52],
  ['Юсупов','Алишер','Рустамович','pupil','№ 14 мектеп, 7-класс','0708 00 55 61',-30],['Осмонова','Гүлнара','Канатбековна','worker','№ 1 бала бакча','0777 00 66 71',-12]]
   .map(([last,first,patr,cat,place,phone,reg],i)=>({id:i+1,ticket:`${2581+i*2}/${T.getFullYear()}`,ticket_no:2581+i*2,last,first,patr,cat,place,profession:'',nationality:'',birth:null,edu:'',address:'',phone,registered:addD(reg)})),
 loans:[[1,'004514',10,14,null,'birth','0417','12',2],[2,'005120',25,14,null,'passport','2290','3',2],[3,'005300',20,14,null,'student','7781','7',2],[5,'005122',5,14,null,'birth','1102','15',3],
  [4,'004701',40,14,null,'pension','5530','1',2],[1,'005121',40,14,28,'birth','0417','12',3],[1,'004512',70,14,58,'birth','0417','9',2],[2,'004602',60,14,50,'passport','2290','4',2],
  [6,'004700',1,14,null,'passport','9034','20',2],[3,'006001',0,0,null,'ticket','','4',4],[6,'007001',3,14,null,'passport','9034','2',6]]
   .map(([rid,inv,ago,term,back,pt,l4,cell,sid],i)=>({id:i+1,reader_id:rid,inv,issued:addD(-ago),due:addD(-ago+term),returned:back==null?null:addD(-back),pledge_type:pt,pledge_last4:l4,cell,issued_by:sid,created_at:addD(-ago)+' 10:00:00'})),
 logs:[{at:at(8,52),staff_id:1,type:'login'},{at:at(9,4),staff_id:2,type:'login'},{at:at(9,11),staff_id:4,type:'login'},{at:at(10,26),staff_id:4,type:'issue',inv:'006001',reader_id:3}]
};
let nextId=1000,FAILS=[];
const codeOk=(c,selfId)=>{if(!/^\d{6}$/.test(c||''))fail('pin_format');if(db.staff.some(x=>x.pin===c&&x.id!==selfId))fail('code_taken',409)};
/* Демо помнит записи на этом устройстве (как настоящая база на сервере помнит их для всех компьютеров). */
const KEY='okurman-demo-v5';
try{const saved=JSON.parse(localStorage.getItem(KEY)||'null');if(saved&&saved.db&&saved.db.readers){Object.assign(db,saved.db);nextId=saved.nextId||nextId}}catch(e){}
const save=()=>{try{localStorage.setItem(KEY,JSON.stringify({db,nextId,saved:Date.now()}))}catch(e){}};
const otherAdmins=id=>db.staff.filter(s=>s.role==='admin'&&s.active&&!s.deleted&&s.id!==id).length;
const user=()=>db.token&&db.staff.find(s=>s.id===db.token&&s.active);
const log=(type,x={})=>db.logs.push({at:nowS(),staff_id:user()?.id,type,...x});
const book=inv=>db.books.find(b=>b.inv===inv);
const reader=id=>db.readers.find(r=>r.id===id);
const dept=id=>db.depts.find(d=>d.id===id);
const active=inv=>db.loans.find(l=>l.inv===inv&&!l.returned);
const pub=s=>({id:s.id,name:s.name,role:s.role,dept:s.dept,active:s.active,left_reason:s.left_reason,left_date:s.left_date});
const rsearch=r=>norm([r.last,r.first,r.patr,r.ticket].join(' '));
const bsearch=b=>norm([b.inv,b.title,b.author].join(' '));
const scope=(u,d)=>(u.role==='admin'||dept(u.dept)?.issues===false)?(!d||d==='all'?null:d):u.dept;
const today=iso(T);
class E{constructor(code,status=400,extra){this.code=code;this.status=status;this.extra=extra}}
const fail=(c,s,x)=>{throw new E(c,s,x)};
const visits=r=>{const ls=db.loans.filter(l=>l.reader_id===r.id);return {visits:ls.length,last_visit:ls.length?ls.map(l=>l.issued).sort().pop():null}};
function sameReaders(d){const ph=digits(d.phone),nm=norm(d.last+' '+d.first);
  return db.readers.filter(r=>(ph.length>=6&&digits(r.phone)===ph)||(norm(r.last+' '+r.first)===nm&&(!d.birth||!r.birth||r.birth===d.birth))).slice(0,5).map(r=>({...r,...visits(r)}))}
const loanOut=l=>{const b=book(l.inv),r=reader(l.reader_id);return {id:l.id,issued:l.issued,due:l.due,returned:l.returned,pledge_type:l.pledge_type,pledge_last4:l.pledge_last4,cell:l.cell,issued_by:l.issued_by,created_at:l.created_at,extended:l.extended||0,reminded:l.reminded||null,
  book:{inv:b.inv,title:b.title,author:b.author,dept:b.dept,year:b.year,lang:b.lang,aud:b.aud},reader:{id:r.id,ticket:r.ticket,last:r.last,first:r.first,patr:r.patr,phone:r.phone}}};
function readerMatch(r,q){q=norm(q);const dg=digits(q),s=rsearch(r);
  for(const w of q.split(/\s+/).filter(Boolean)){if(/^\d+$/.test(w))continue;if(!s.includes(w))return false}
  if(dg){const ok=r.ticket.startsWith(dg)||(dg.length>=3&&digits(r.phone).includes(dg));if(!ok)return false}
  return true}
const bookMatch=(b,q)=>norm(q).split(/\s+/).filter(Boolean).every(w=>bsearch(b).includes(w));
const needUser=()=>user()||fail('auth',401);
const needAdmin=()=>{const u=needUser();if(u.role!=='admin')fail('forbidden',403);return u};
function deptStats(id){const inv=new Set(db.books.filter(b=>b.dept===id).map(b=>b.inv));const ls=db.loans.filter(l=>inv.has(l.inv)&&!l.returned);
  return {books:inv.size,on_hands:ls.length,overdue:ls.filter(l=>l.due<today).length}}


const canBooks=u=>u.role==='admin'||dept(u.dept)?.issues===false;
function report(frm,to,dp){
  let A=frm||iso(new Date(T.getFullYear(),T.getMonth(),1)),B=to||today;if(B<A)[A,B]=[B,A];
  const inD=b=>!dp||dp==='all'||b.dept===dp;
  const L=db.loans.filter(l=>inD(book(l.inv)));
  const iss=L.filter(l=>l.issued>=A&&l.issued<=B),ret=L.filter(l=>l.returned&&l.returned>=A&&l.returned<=B);
  const cnt=(arr,key)=>{const m={};arr.forEach(x=>{const k=key(x);m[k]=(m[k]||0)+1});return m};
  const uniq=(arr,key)=>{const m={};arr.forEach(x=>{const k=key(x);(m[k]=m[k]||new Set()).add(x.reader_id)});return m};
  const days=cnt(iss,l=>l.issued);const a=new Date(A+'T00:00:00'),b=new Date(B+'T00:00:00');const span=Math.round((b-a)/DAY)+1;let series=[],step;
  if(span<=62){step='day';for(let i=0;i<span;i++){const d=iso(new Date(a.getTime()+i*DAY));series.push({label:d,n:days[d]||0})}}
  else{step='month';const mm=cnt(iss,l=>l.issued.slice(0,7));let c=new Date(a.getFullYear(),a.getMonth(),1);while(c<=b){const k=iso(c).slice(0,7);series.push({label:k,n:mm[k]||0});c=new Date(c.getFullYear(),c.getMonth()+1,1)}}
  const top=Object.entries(cnt(iss,l=>l.inv)).sort((x,y)=>y[1]-x[1]).slice(0,10).map(([inv,n])=>({...book(inv),n}));
  const cats=uniq(iss,l=>reader(l.reader_id).cat);const langs=cnt(iss,l=>book(l.inv).lang);const stf=cnt(iss,l=>l.issued_by);
  return {from:A,to:B,dept:dp||'all',issues:iss.length,returns:ret.length,visitors:new Set(iss.map(l=>l.reader_id)).size,late_returns:ret.filter(l=>l.returned>l.due).length,
    new_readers:db.readers.filter(r=>r.registered>=A&&r.registered<=B).length,overdue_now:L.filter(l=>!l.returned&&l.due<today).length,
    by_dept:db.depts.filter(d=>d.issues&&inD({dept:d.id})).map(d=>{const di=iss.filter(l=>book(l.inv).dept===d.id);return {id:d.id,name_ru:d.name_ru,name_kg:d.name_kg,issues:di.length,returns:ret.filter(l=>book(l.inv).dept===d.id).length,readers:new Set(di.map(l=>l.reader_id)).size}}),
    top,by_cat:Object.entries(cats).map(([cat,s])=>({cat,n:s.size})).sort((x,y)=>y.n-x.n),by_lang:Object.entries(langs).map(([lang,n])=>({lang,n})).sort((x,y)=>y.n-x.n),
    by_staff:Object.entries(stf).map(([id,n])=>({name:(db.staff.find(s=>s.id===+id)||{}).name||'',n})).sort((x,y)=>y.n-x.n),series,step,debtors:[]};
}
const routes=[
 ['POST',/^\/api\/readers\/(\d+)\/remind$/,(m)=>{const u=needUser();const r=reader(+m[1])||fail('not_found',404);const sc=scope(u,null);let n=0;
   db.loans.forEach(l=>{if(l.reader_id===r.id&&!l.returned&&l.due<today&&(!sc||book(l.inv).dept===sc)){l.reminded=today;n++}});log('remind',{reader_id:r.id,text:String(n)});return {ok:true,marked:n}}],
 ['GET',/^\/api\/ping$/,()=>({ok:true,rev:db.logs.length,time:nowS()})],
 ['GET',/^\/api\/admin\/health$/,()=>{needAdmin();return {ok:true,integrity:'ok',fk_errors:0,size_mb:0.1,free_gb:50,backups:1,last_backup:today,
   counts:{readers:db.readers.length,books:db.books.length,loans:db.loans.length,staff:db.staff.length,logs:db.logs.length},sessions:1}}],

 ['PATCH',/^\/api\/readers\/(\d+)$/,(m,q,b)=>{const u=needUser();const r=reader(+m[1])||fail('not_found',404);
   for(const k of ['last','first','phone'])if(k in b&&!String(b[k]||'').trim())fail('reader_required');
   for(const k in b)r[k]=typeof b[k]==='string'?b[k].trim():b[k];log('reader_edit',{reader_id:r.id});return r}],
 ['POST',/^\/api\/loans\/(\d+)\/extend$/,(m,q,b)=>{const u=needUser();const l=db.loans.find(x=>x.id===+m[1])||fail('not_found',404);
   if(l.returned)fail('already_returned',409);const bk=book(l.inv);if(u.role!=='admin'&&bk.dept!==u.dept)fail('other_dept',403);
   if(dept(bk.dept)?.term===0)fail('hall_no_extend');if((l.extended||0)>=2)fail('extend_limit',409);
   const base=l.due>today?l.due:today;const d=new Date(base+'T00:00:00');d.setDate(d.getDate()+(+b.days||7));l.due=iso(d);l.extended=(l.extended||0)+1;
   log('extend',{inv:l.inv,reader_id:l.reader_id});return {...loanOut(l),extended:l.extended}}],
 ['POST',/^\/api\/books$/,(m,q,b)=>{const u=needUser();if(!canBooks(u))fail('forbidden',403);if(!b.inv||!b.title)fail('book_required');if(book(b.inv))fail('inv_exists',409);
   db.books.push({inv:b.inv,title:b.title,author:b.author||'',year:b.year||null,lang:b.lang||'',aud:b.aud||'adult',dept:b.dept,bbk:b.bbk||''});log('book_add',{inv:b.inv});return {ok:true,inv:b.inv}}],
 ['PATCH',/^\/api\/books\/(.+)$/,(m,q,b)=>{const u=needUser();if(!canBooks(u))fail('forbidden',403);const bk=book(decodeURIComponent(m[1]))||fail('not_found',404);if(!b.title)fail('book_required');
   Object.assign(bk,{title:b.title,author:b.author||'',year:b.year||null,lang:b.lang||'',aud:b.aud||'adult',dept:b.dept,bbk:b.bbk||''});log('book_edit',{inv:bk.inv});return {ok:true}}],
 ['GET',/^\/api\/reports$/,(m,q)=>{needAdmin();return report(q.get('frm'),q.get('to'),q.get('dept'))}],
 ['GET',/^\/api\/setup$/,()=>({needs_setup:!db.staff.some(s=>s.role==='admin'),library_name:db.settings.library_name,version:'1.7.0-demo'})],
 ['POST',/^\/api\/login$/,(m,q,b)=>{const now=Date.now();FAILS=FAILS.filter(x=>now-x<15*6e4);if(FAILS.length>=10)fail('locked',429);
   const code=String(b.code||'').trim(),s=/^\d{6}$/.test(code)?db.staff.find(x=>x.active&&x.pin===code):null;
   if(!s){FAILS.push(now);fail(FAILS.length>=10?'locked':'wrong_pin',FAILS.length>=10?429:401)}
   FAILS=[];db.token=s.id;log('login');return {ok:true}}],
 ['POST',/^\/api\/logout$/,()=>{db.token=null;return {ok:true}}],
 ['GET',/^\/api\/me$/,()=>{const u=needUser();return {user:pub(u),library_name:db.settings.library_name,hall_close:db.settings.hall_close,remind_text:db.settings.remind_text||REMIND,today,version:'1.7.0-demo'}}],
 ['GET',/^\/api\/depts$/,()=>{needUser();return db.depts.map(d=>({...d,...deptStats(d.id)}))}],
 ['GET',/^\/api\/stats$/,(m,q)=>{const u=needUser(),sc=scope(u,q.get('dept'));const inv=new Set(db.books.filter(b=>!sc||b.dept===sc).map(b=>b.inv));
   const ls=db.loans.filter(l=>!l.returned&&inv.has(l.inv));return {on_hands:ls.length,overdue:ls.filter(l=>l.due<today).length,books:inv.size,readers:db.readers.length}}],
 ['GET',/^\/api\/readers$/,(m,q)=>{needUser();const lim=+(q.get('limit')||30);
   if(q.get('recent')){const last=r=>Math.max(0,...db.loans.filter(l=>l.reader_id===r.id).map(l=>+new Date(l.created_at.replace(' ','T'))));
     const items=db.readers.filter(r=>db.loans.some(l=>l.reader_id===r.id)).sort((a,b)=>last(b)-last(a)).slice(0,lim).map(r=>({...r,...visits(r)}));return {items,total:items.length}}
   const all=db.readers.filter(r=>readerMatch(r,q.get('q')||'')).sort((a,b)=>a.last.localeCompare(b.last));
   const off=+(q.get('offset')||0);
   return {total:all.length,items:all.slice(off,off+lim).map(r=>{const a=db.loans.filter(l=>l.reader_id===r.id&&!l.returned);return {...r,...visits(r),on_hands:a.length,late:a.some(l=>l.due<today)}})}}],
 ['POST',/^\/api\/readers$/,(m,q,b)=>{const u=needUser();const d={};for(const k in b)d[k]=typeof b[k]==='string'?b[k].trim():b[k];
   if(!d.last||!d.first||!d.phone)fail('reader_required');if(!d.rules_ok)fail('rules_required');
   if(!d.force){const same=sameReaders(d);if(same.length)fail('reader_exists',409,{matches:same})}
   let n=+db.settings.ticket_next;while(db.readers.some(r=>r.ticket_no===n))n++;
   const r={id:++nextId,ticket:`${n}/${T.getFullYear()}`,ticket_no:n,last:d.last,first:d.first,patr:d.patr||'',nationality:d.nationality||'',birth:d.birth||null,place:d.place||'',profession:d.profession||'',
     cat:d.cat||'other',edu:d.edu||'',address:d.address||'',phone:d.phone,registered:today,created_by:u.id};
   db.readers.push(r);db.settings.ticket_next=String(n+1);log('reader',{reader_id:r.id});return r}],
 ['GET',/^\/api\/readers\/(\d+)$/,(m)=>{needUser();const r=reader(+m[1])||fail('not_found',404);
   const ls=db.loans.filter(l=>l.reader_id===r.id).sort((a,b)=>(!!a.returned)-(!!b.returned)||b.issued.localeCompare(a.issued));return {...r,loans:ls.map(loanOut)}}],
 ['GET',/^\/api\/books$/,(m,q)=>{needUser();const f=k=>q.get(k)||'all';
   const all=db.books.filter(b=>bookMatch(b,q.get('q')||'')&&(f('dept')==='all'||b.dept===f('dept'))&&(f('lang')==='all'||b.lang===f('lang'))&&(f('aud')==='all'||b.aud===f('aud'))).sort((a,b)=>a.title.localeCompare(b.title));
   const lim=+(q.get('limit')||30),off=+(q.get('offset')||0);
   return {total:all.length,items:all.slice(off,off+lim).map(b=>{const l=active(b.inv);return {...b,out:!!l,due:l?l.due:null}})}}],
 ['POST',/^\/api\/loans$/,(m,q,b)=>{const u=needUser();const bk=book(b.inv)||fail('book_not_found',404);reader(b.reader_id)||fail('reader_not_found',404);
   const d=dept(bk.dept);if(u.role!=='admin'&&bk.dept!==u.dept)fail('other_dept',403);if(d&&!d.issues)fail('dept_no_issue',403);
   const cell=String(b.cell||'').trim();if(!cell)fail('cell_required');if(active(bk.inv))fail('book_out',409);
   const term=d&&d.term===0?0:+b.term;
   const l={id:++nextId,reader_id:b.reader_id,inv:bk.inv,issued:today,due:addD(term),returned:null,pledge_type:b.pledge_type,pledge_last4:digits(b.pledge_last4).slice(0,4),cell,issued_by:u.id,created_at:nowS(),made:Date.now()};
   db.loans.push(l);log('issue',{inv:l.inv,reader_id:l.reader_id});return loanOut(l)}],
 ['POST',/^\/api\/loans\/(\d+)\/return$/,(m)=>{const u=needUser();const l=db.loans.find(x=>x.id===+m[1])||fail('not_found',404);
   if(l.returned)fail('already_returned',409);if(u.role!=='admin'&&book(l.inv).dept!==u.dept)fail('other_dept',403);
   l.returned=today;l.returned_by=u.id;log('return',{inv:l.inv,reader_id:l.reader_id});return loanOut(l)}],
 ['POST',/^\/api\/loans\/(\d+)\/undo$/,(m)=>{const u=needUser();const i=db.loans.findIndex(x=>x.id===+m[1]);if(i<0)fail('not_found',404);const l=db.loans[i];
   if(l.returned||l.issued_by!==u.id||!l.made||Date.now()-l.made>15*6e4)fail('undo_expired',409);
   db.loans.splice(i,1);log('undo',{inv:l.inv,reader_id:l.reader_id});return {ok:true}}],
 ['GET',/^\/api\/loans\/active$/,(m,q)=>{const u=needUser(),sc=scope(u,q.get('dept'));const qq=norm(q.get('q')||'');
   let ls=db.loans.filter(l=>!l.returned&&(!sc||book(l.inv).dept===sc));
   if(q.get('overdue'))ls=ls.filter(l=>l.due<today);
   for(const w of qq.split(/\s+/).filter(Boolean))ls=ls.filter(l=>bsearch(book(l.inv)).includes(w)||rsearch(reader(l.reader_id)).includes(w)||(/^\d{3,}$/.test(w)&&digits(reader(l.reader_id).phone).includes(w)));
   return ls.sort((a,b)=>a.due.localeCompare(b.due)).slice(0,+(q.get('limit')||50)).map(loanOut)}],
 ['GET',/^\/api\/admin\/staff$/,()=>{needAdmin();return db.staff.filter(s=>!s.deleted).sort((a,b)=>(b.active-a.active)||((a.role==='lib')-(b.role==='lib'))||a.name.localeCompare(b.name)).map(pub)}],
 ['POST',/^\/api\/admin\/staff$/,(m,q,b)=>{needAdmin();const name=String(b.name||'').trim();if(!name)fail('name_required');codeOk(b.pin);
   if((b.role==='lib'||b.dept)&&!dept(b.dept))fail('bad_dept');
   const s={id:++nextId,name,role:b.role,dept:b.dept||null,pin:b.pin,active:true,failed:0,locked:0,left_reason:null,left_date:null};db.staff.push(s);log('staff',{text:name});return pub(s)}],
 ['PATCH',/^\/api\/admin\/staff\/(\d+)$/,(m,q,b)=>{const u=needAdmin();const s=db.staff.find(x=>x.id===+m[1]&&!x.deleted)||fail('not_found',404);
   if(b.role&&b.role!==s.role){if(b.role==='lib'){if(s.id===u.id)fail('self_demote');if(!otherAdmins(s.id))fail('last_admin');const nd=b.dept||s.dept;dept(nd)||fail('bad_dept');s.dept=nd}
     s.role=b.role;log('staff_role_'+b.role,{text:s.name})}
   if(b.name!==undefined){const nn=String(b.name).trim();if(!nn)fail('name_required');if(nn!==s.name){log('staff_name',{text:`${s.name} → ${nn}`});s.name=nn}}
   if(b.active!==undefined&&b.active!==null){if(s.id===u.id&&!b.active)fail('self_disable');
     const r=b.active?null:(['quit','retired','leave','other'].includes(b.left_reason)?b.left_reason:'other');
     s.active=!!b.active;s.left_reason=r;s.left_date=b.active?null:today;log(b.active?'staff_on':'staff_off_'+r,{text:s.name})}
   if(b.dept!==undefined&&b.dept!==null&&!b.role&&b.dept!==(s.dept||'')){if(s.role==='lib'||b.dept)dept(b.dept)||fail('bad_dept');s.dept=b.dept||null;log('staff_dept',{text:s.name})}
   if(b.pin!==undefined){codeOk(b.pin,s.id);s.pin=b.pin;s.locked=0;log('staff_pin',{text:s.name})}
   return pub(s)}],
 ['DELETE',/^\/api\/admin\/staff\/(\d+)$/,(m)=>{const u=needAdmin();const s=db.staff.find(x=>x.id===+m[1]&&!x.deleted)||fail('not_found',404);
   if(s.id===u.id)fail('self_delete');if(s.role==='admin'&&s.active&&!otherAdmins(s.id))fail('last_admin');
   s.active=false;s.deleted=today;s.pin=null;log('staff_deleted',{text:s.name});return {ok:true}}],
 ['POST',/^\/api\/admin\/depts$/,(m,q,b)=>{needAdmin();const name=String(b.name||'').trim();if(!name)fail('name_required');
   const id='d'+(db.depts.length+1)+'x'+(++nextId);db.depts.push({id,name_ru:name,name_kg:name,desc_ru:b.desc||'',desc_kg:b.desc||'',term:14,issues:true,icon:'book',color:'new',sort:db.depts.length+1});log('dept',{text:name});return {id}}],
 ['PATCH',/^\/api\/admin\/depts\/([\w-]+)$/,(m,q,b)=>{needAdmin();const d=dept(m[1])||fail('not_found',404);if(b.term){if(!d.issues||d.term===0)fail('bad_value');d.term=+b.term}for(const k of ['name_ru','name_kg']){if(b[k]!=null){if(!String(b[k]).trim())fail('name_required');d[k]=String(b[k]).trim()}}for(const k of ['desc_ru','desc_kg'])if(b[k]!=null)d[k]=String(b[k]).trim();log('dept_edit',{text:d.name_ru});return {ok:true}}],
 ['GET',/^\/api\/admin\/logs$/,()=>{needAdmin();return db.logs.slice().reverse().map(g=>{const s=db.staff.find(x=>x.id===g.staff_id),bk=g.inv&&book(g.inv),r=g.reader_id&&reader(g.reader_id);
   return {at:g.at,staff:s?s.name:'',type:g.type,book:bk?bk.title:null,reader:r?`${r.last} ${r.first}`:null,text:g.text||''}})}],
 ['GET',/^\/api\/admin\/settings$/,()=>{needAdmin();return {...db.settings,remind_text:db.settings.remind_text||REMIND,remind_default:REMIND,db_path:'data\\okurman.db',backups:'data\\backups',version:'1.7.0-demo'}}],
 ['PATCH',/^\/api\/admin\/settings$/,(m,q,b)=>{needAdmin();if(b.library_name&&b.library_name.trim())db.settings.library_name=b.library_name.trim();if(b.ticket_next)db.settings.ticket_next=String(b.ticket_next);if(b.hall_close)db.settings.hall_close=b.hall_close;if(b.remind_text!=null){if(!b.remind_text.includes('{книги}'))fail('remind_need_books');db.settings.remind_text=b.remind_text.trim()}log('settings');return {ok:true}}],
];
const LANG={'kg':'kg','ky':'kg','кыргызча':'kg','кыргызский':'kg','киргизский':'kg','ru':'ru','русский':'ru','орусча':'ru','uz':'uz','узбекский':'uz','өзбекче':'uz'};
const AUD={'kid':'kid','детская':'kid','детский':'kid','балдар үчүн':'kid','adult':'adult','взрослая':'adult','чоңдор үчүн':'adult'};
async function importCsv(fd){
  needAdmin();const f=fd.get('file');if(!f)fail('empty_file');
  if(/\.xlsx?m?$/i.test(f.name))fail('demo_xlsx');
  const buf=await f.arrayBuffer();let text=new TextDecoder('utf-8').decode(buf);if(text.includes(String.fromCharCode(0xFFFD)))text=new TextDecoder('windows-1251').decode(buf);
  text=text.replace(/^﻿/,'');const lines=text.split(/\r?\n/).filter(l=>l.trim());if(!lines.length)fail('empty_file');
  const sep=[';','\t',','].map(s=>[s,lines[0].split(s).length]).sort((a,b)=>b[1]-a[1])[0][0];
  const head=lines[0].split(sep).map(norm);
  const find=names=>head.findIndex(h=>names.includes(h));
  const col={inv:find(['inv','инв','инв.','инв. номер','инвентарный номер','инв. №','номер']),title:find(['title','название','заглавие','аталышы']),author:find(['author','автор']),
    year:find(['year','год','год издания','жылы']),lang:find(['lang','язык','тили']),aud:find(['aud','для кого','кимге']),dept:find(['dept','отдел','бөлүм'])};
  if(col.inv<0||col.title<0)fail('need_columns');
  const dmap={};for(const d of db.depts){dmap[d.id]=d.id;dmap[norm(d.name_ru)]=d.id;dmap[norm(d.name_kg)]=d.id}
  const def=fd.get('default_dept');let added=0,updated=0;const errors=[];
  lines.slice(1).forEach((ln,i)=>{const c=ln.split(sep).map(x=>x.trim());const g=k=>col[k]>=0?(c[col[k]]||''):'';
    const inv=g('inv'),title=g('title');if(!inv||!title){errors.push({row:i+2,error:'no_inv_title'});return}
    const b={inv,title,author:g('author'),year:/^\d{3,4}$/.test(g('year'))?+g('year'):null,lang:LANG[norm(g('lang'))]||norm(g('lang')),aud:AUD[norm(g('aud'))]||'adult',dept:dmap[norm(g('dept'))]||def,bbk:''};
    const ex=book(inv);if(ex){Object.assign(ex,b);updated++}else{db.books.push(b);added++}});
  log('import',{text:`${f.name}: +${added}, ~${updated}`});
  return {added,updated,errors:errors.slice(0,50),error_count:errors.length};
}
const realFetch=window.fetch.bind(window);
window.fetch=async(input,opt={})=>{
  const url=new URL(typeof input==='string'?input:input.url,location.href);
  if(!url.pathname.startsWith('/api/'))return realFetch(input,opt);
  const method=(opt.method||'GET').toUpperCase();
  const json=(o,s=200)=>new Response(JSON.stringify(o),{status:s,headers:{'Content-Type':'application/json'}});
  await new Promise(r=>setTimeout(r,60));
  try{
    if(method==='POST'&&url.pathname==='/api/admin/import'){const r=json(await importCsv(opt.body));save();return r}
    for(const [m,re,fn] of routes){if(m!==method)continue;const mt=url.pathname.match(re);if(!mt)continue;
      const body=opt.body&&typeof opt.body==='string'?JSON.parse(opt.body):{};const out=fn(mt,url.searchParams,body);if(method!=='GET')save();return json(out)}
    return json({error:'not_found'},404);
  }catch(e){if(e instanceof E){if(method!=='GET')save();return json({error:e.code,...(e.extra||{})},e.status)}console.error(e);return json({error:'other'},500)}
};
/* «Начать демо заново»: два нажатия, чтобы не стереть случайно */
document.addEventListener('click',e=>{const b=e.target.closest('#demoReset');if(!b)return;
  if(!b.dataset.sure){b.dataset.sure='1';b.dataset.label=b.textContent;b.textContent=document.documentElement.lang==='ky'?'Дагы бир жолу басыңыз: баары өчөт':'Нажмите ещё раз: всё записанное сотрётся';setTimeout(()=>{delete b.dataset.sure;b.textContent=b.dataset.label||b.textContent},4000);return}
  try{localStorage.removeItem(KEY)}catch(x){}location.reload()},true);
/* скачивание файлов в демо недоступно */
document.addEventListener('click',e=>{const a=e.target.closest('a[href^="/api/"]');if(!a)return;e.preventDefault();
  const tEl=document.getElementById('toast');tEl.textContent=document.documentElement.lang==='ky'?'Демо-версияда файлдарды жүктөп алууга болбойт. Чыныгы программада бул баскыч иштейт.':'В демо-версии скачивание файлов недоступно. В настоящей программе эта кнопка работает.';
  tEl.hidden=false;setTimeout(()=>tEl.hidden=true,4500)},true);
})();
