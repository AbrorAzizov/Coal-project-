"""Mock agent: no AI key needed. It understands the example questions from the project
description (employee count, director lookup/update, Argus prices) in Uzbek, Russian
and English and runs the SAME tools against the mock Postgres data."""
import json
import re

APOS = re.compile(r"[ʻʼ’`‘´']")

ORG_ALIASES_RU = {
    "навоиазот": 1, "навоийазот": 1, "максам-чирчик": 2, "максам": 2, "аммофос": 3,
    "кызылкум": 5, "кунгират": 6, "ферганаазот": 7, "индорама": 8, "узкимёсаноат": 10,
}
ORGS = {  # id -> normalized first word of the Uzbek name
    1: "navoiyazot", 2: "maxamchirchiq", 3: "ammofosmaxam", 4: "dehqonobod", 5: "qizilqum",
    6: "qongirot", 7: "fargonaazot", 8: "indorama", 9: "birinchi", 10: "ozkimyosanoat",
}
ORG_NAMES = {
    1: "Navoiyazot", 2: "Maxam-Chirchiq", 3: "Ammofos-Maxam", 4: "Dehqonobod kaliy zavodi",
    5: "Qizilqum fosforit kompleksi", 6: "Qo'ng'irot soda zavodi", 7: "Farg'onaazot",
    8: "Indorama Kokand Fertilizers and Chemicals", 9: "BIRINCHI REZINOTEXNIKA ZAVODI",
    10: "O'zkimyosanoat",
}

UPDATE_WORDS = re.compile(
    r"yangila|o'zgar|ozgar|almashti|tuzat|поправ|обнов|измен|поменя|исправ|update|change|correct", re.I)
EMP_WORDS = re.compile(
    r"odam|xodim|hodim|ishchi|ishlovchi|сотрудник|работник|рабоч|employee|people|staff|worker|headcount", re.I)
COUNT_WORDS = re.compile(r"nechta|necha|qancha|сколько|how many|number of|count", re.I)
DIRECTOR_WORDS = re.compile(r"direktor|director|директор|rahbar", re.I)
PRICE_WORDS = re.compile(r"narx|price|цен|стоимост|qancha tur", re.I)


def detect_language(text: str) -> str:
    letters = [c for c in text if c.isalpha()]
    if letters and sum("а" <= c.lower() <= "я" or c.lower() == "ё" for c in letters) / len(letters) > 0.4:
        return "ru"
    if re.search(r"[oOgG][ʻʼ’`'‘]|nechta|qancha|kim\b|direktor|yangila|xodim|hodim|korxona|ishlay|ishlayd|endi|narx|karbamid|ammiak|\bbor\b", text, re.I):
        return "uz"
    return "en"


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9а-яё]", "", APOS.sub("", s.lower()))


def find_org(text: str):
    t = norm(text)
    for key, oid in ORG_ALIASES_RU.items():
        if norm(key) in t:
            return oid
    for oid, key in ORGS.items():
        if key in t:
            return oid
    return None


def fmt(n) -> str:
    return f"{int(n):,}".replace(",", " ")


T = {  # answer templates
    "count": {
        "uz": "{org} korxonasida hozirda {n} nafar xodim {state}.",
        "ru": "В {org} сейчас {n} сотрудников {state}.",
        "en": "{org} currently has {n} employees {state}.",
    },
    "count_all": {
        "uz": "Barcha davlat korxonalarida jami {n} nafar xodim {state}.",
        "ru": "Во всех госпредприятиях всего {n} сотрудников {state}.",
        "en": "Across all state organizations there are {n} employees {state}.",
    },
    "director": {
        "uz": "{org} direktori — {d}.",
        "ru": "Директор {org} — {d}.",
        "en": "The director of {org} is {d}.",
    },
    "updated": {
        "uz": "{org} direktori ma'lumoti yangilandi: endi direktor — {d} (avval: {old}).",
        "ru": "Данные о директоре {org} обновлены: теперь директор — {d} (было: {old}).",
        "en": "The director of {org} was updated: now {d} (was: {old}).",
    },
    "price": {
        "uz": "{product} narxi (Argus) {date} holatiga {v} $ ni tashkil etadi.",
        "ru": "Цена {product} (Argus) на {date} составляет {v} $.",
        "en": "The Argus price of {product} on {date} is ${v}.",
    },
    "ask_name": {
        "uz": "Yangi direktor ismini aniqroq yozing, masalan: «Navoiyazot direktori endi Aliyev Akmal».",
        "ru": "Уточните имя нового директора, например: «Директор Navoiyazot теперь Алиев Акмал».",
        "en": "Please state the new director's name, e.g. “The director of Navoiyazot is now Akmal Aliyev”.",
    },
    "ask_org": {
        "uz": "Qaysi korxona haqida so'rayapsiz? Korxona nomini yozing.",
        "ru": "О каком предприятии идёт речь? Укажите название.",
        "en": "Which organization do you mean? Please include its name.",
    },
    "none": {
        "uz": "Bu savol bo'yicha mos ma'lumot topilmadi yoki so'rov ma'lumotlarga oid emas. Mock rejimda faqat xodimlar soni, direktor va Argus narxlari bo'yicha savollar ishlaydi.",
        "ru": "Подходящих данных не нашлось, либо запрос не про данные. В mock-режиме работают вопросы про число сотрудников, директоров и цены Argus.",
        "en": "No matching data was found, or the request is not about data. Mock mode supports headcount, director and Argus price questions.",
    },
}
STATE = {
    "WORKING": {"uz": "faol ishlamoqda", "ru": "работают", "en": "working"},
    "FIRED": {"uz": "ishdan bo'shatilgan", "ru": "уволены", "en": "fired"},
    "DEKRET": {"uz": "dekretda", "ru": "в декрете", "en": "on maternity leave"},
}


def _rows(out: str):
    data = json.loads(out)
    if "error" in data:
        raise RuntimeError(data["error"])
    return data["rows"]


def run_mock(message: str, tables: dict, execute) -> tuple[str, list]:
    """execute(name, args) -> str runs a real tool (same as the Claude agent uses)."""
    lang = detect_language(message)
    trace = []

    def call(name, args):
        out = execute(name, args)
        trace.append({"tool": name, "input": args, "output": out[:1500]})
        return out

    org = find_org(message)
    quoted = lambda s: s.replace("'", "''")

    # 1) correction: change the director
    if UPDATE_WORDS.search(message) and DIRECTOR_WORDS.search(message):
        if org is None:
            return T["ask_org"][lang], trace
        m = (re.search(r"(?:endi u|endi direktor|yangi direktor[:\s]+)\s+([^.,!?\n]+)", message, re.I)
             or re.search(r"(?:теперь|новый директор[:\s]*)\s+([^.,!?\n]+)", message, re.I)
             or re.search(r"(?:is now|to be|changed to|set to|new director[:\s]+)\s+([^.,!?\n]+)", message, re.I))
        if not m:
            return T["ask_name"][lang], trace
        new_name = m.group(1).strip()
        call("get_table_schema", {"tables": ["organization"]})
        rows = _rows(call("run_select", {"sql": f"SELECT id, name, organization_director FROM public.organization WHERE id = {org}"}))
        if len(rows) != 1:
            return T["none"][lang], trace
        old = rows[0][2] or "—"
        res = json.loads(call("update_record", {"table": "organization", "id": org,
                                                "column": "organization_director", "value": new_name}))
        if res.get("error") or res.get("updated") != 1:
            return f"Error: {res.get('error', 'update failed')}", trace
        return T["updated"][lang].format(org=ORG_NAMES[org], d=new_name, old=old), trace

    # 2) price question (Argus)
    if PRICE_WORDS.search(message) and re.search(r"karbamid|urea|мочевин|карбамид|ammiak|ammonia|аммиак", message, re.I):
        urea = re.search(r"karbamid|urea|мочевин|карбамид", message, re.I)
        like = "karbamid" if urea else "ammiak"
        label = {"karbamid": {"uz": "karbamid", "ru": "карбамида", "en": "urea"},
                 "ammiak": {"uz": "ammiak", "ru": "аммиака", "en": "ammonia"}}[like][lang]
        call("get_table_schema", {"tables": ["argus"]})
        rows = _rows(call("run_select", {"sql": f"SELECT date, value FROM public.argus WHERE description ILIKE '%{like}%' ORDER BY date DESC LIMIT 1"}))
        if not rows:
            return T["none"][lang], trace
        return T["price"][lang].format(product=label, date=rows[0][0], v=f"{float(rows[0][1]):.2f}"), trace

    # 3) director lookup
    if DIRECTOR_WORDS.search(message):
        if org is None:
            return T["ask_org"][lang], trace
        call("get_table_schema", {"tables": ["organization"]})
        rows = _rows(call("run_select", {"sql": f"SELECT organization_director FROM public.organization WHERE id = {org}"}))
        if not rows:
            return T["none"][lang], trace
        return T["director"][lang].format(org=ORG_NAMES[org], d=rows[0][0]), trace

    # 4) employee counts
    if EMP_WORDS.search(message) and COUNT_WORDS.search(message):
        status = "WORKING"
        if re.search(r"dekret|декрет|maternity", message, re.I):
            status = "DEKRET"
        elif re.search(r"bo'shat|boshat|ishdan|уволен|fired|dismiss", APOS.sub("'", message), re.I):
            status = "FIRED"
        call("get_table_schema", {"tables": ["personal_check", "organization"]})
        where = f"status = '{quoted(status)}'" + (f" AND organization_id = {org}" if org else "")
        rows = _rows(call("run_select", {"sql": f"SELECT COUNT(*) AS n FROM public.personal_check WHERE {where}"}))
        n = fmt(rows[0][0])
        key = "count" if org else "count_all"
        return T[key][lang].format(org=ORG_NAMES.get(org, ""), n=n, state=STATE[status][lang]), trace

    return T["none"][lang], trace
