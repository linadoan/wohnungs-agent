"""Wohnungs-Agent: scannt WG-Gesucht + Kleinanzeigen, filtert, schickt Treffer per Telegram."""
import html
import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlencode

import requests
from bs4 import BeautifulSoup

import config as C

STATE_FILE = Path(__file__).with_name("seen.json")
TEMPLATE_FILE = Path(__file__).with_name("vorlage.txt")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
S = requests.Session()
S.headers.update({"User-Agent": UA, "Accept-Language": "de-DE,de;q=0.9"})
MONATE = {m: i for i, m in enumerate(["januar", "februar", "märz", "april", "mai", "juni", "juli", "august",
                                      "september", "oktober", "november", "dezember"], 1)}


@dataclass
class Inserat:
    quelle: str
    id: str
    url: str
    titel: str = ""
    preis: int | None = None
    groesse: str = ""
    art: str = ""                 # "1-Zimmer-Wohnung" | "WG-Zimmer"
    wg_personen: int | None = None
    ort: str = ""
    von: date | None = None
    bis: date | None = None
    kontakt: str = ""
    hinweise: list = field(default_factory=list)
    beschreibung: str = ""
    bis_nur_monat: bool = False
    adresse: str = ""             # Straße, falls bekannt
    plz: str = ""


# ---------- Helfer ----------
def get(url):
    time.sleep(C.PAUSE_SEKUNDEN)
    r = S.get(url, timeout=30)
    if r.status_code in (403, 429, 500, 502, 503):  # kurz gebremst: einmal abwarten und wiederholen
        time.sleep(15)
        r = S.get(url, timeout=30)
    r.raise_for_status()
    return r.text


def txt(el):
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)) if el else ""


def d(s):
    return datetime.strptime(s, "%d.%m.%Y").date()


def ort_ok(ort, plz=None):
    if plz and plz in C.PLZ:
        return True
    o = ort.lower()
    return any(re.search(rf"(^|[\s\-/]){re.escape(s)}($|[\s\-/,])", o) for s in C.STADTTEILE)


def hat_ort(text, namen):
    return any(re.search(rf"(^|[\s\-/]){re.escape(n)}($|[\s\-/,])", text) for n in namen)


def ort_profil(i: Inserat, p):
    """(ok, hinweise): liegt das Inserat im Umkreis des Profils?"""
    plz = i.plz or (i.ort[:5] if i.ort[:5].isdigit() else "")
    u = C.UMKREIS.get(p.get("umkreis"))
    if not u:                              # grober Umkreis (Suche B)
        return not i.ort or ort_ok(i.ort, plz or None), []
    if plz:
        if plz in u["plz_nah"]:
            return True, []
        return plz in u["plz_grenze"], ["🚇 Fahrzeit prüfen"]
    if not i.ort:
        return True, ["🚇 Ort unbekannt, Fahrzeit prüfen"]
    o = i.ort.split(" · ")[0].lower()
    if o.strip() != "schwabing-freimann" and hat_ort(o, u["raus"]):
        return False, []
    if hat_ort(o, u["grenze"]):
        return True, ["🚇 Fahrzeit prüfen"]
    return hat_ort(o, u["nah"]), []


def route(i: Inserat, ziel):
    start = ", ".join(x for x in (i.adresse, f"{i.plz} München".strip()) if x)
    if not i.adresse and not i.plz:
        start = i.ort.replace(" · ", ", ") + ", München"
    return "https://www.google.com/maps/dir/?" + urlencode(
        {"api": 1, "origin": start, "destination": ziel, "travelmode": "transit"})


def monatsende(x: date):
    n = date(x.year + (x.month == 12), x.month % 12 + 1, 1)
    return date.fromordinal(n.toordinal() - 1)


def profil_zeitraum(i: Inserat, p):
    """(ok, hinweise) für ein Profil."""
    h = []
    if i.von is None:
        h.append("⚠️ Einzugsdatum prüfen")
    elif not (p["frei_ab_fruehestens"] <= i.von <= p["einzug_spaetestens"]):
        return False, h
    elif i.von < p["einzug_fruehestens"]:
        h.append(f"frei schon ab {i.von:%d.%m.} – Einzug zum {p['einzug_fruehestens']:%d.%m.} anfragen")
    if i.bis is None:
        if any("Enddatum im Text" in x for x in i.hinweise):
            return True, h            # befristet, Ende unbekannt -> prüfen
        if not p["unbefristet_ok"]:
            return False, h
        h.append("2. Wahl, oder Enddatum prüfen")
        return True, h
    lo, hi = (i.bis.replace(day=1), monatsende(i.bis)) if i.bis_nur_monat else (i.bis, i.bis)
    if hi < p.get("auszug_fruehestens_knapp", p["auszug_fruehestens"]):
        return False, h
    if p["auszug_spaetestens"] and lo > p.get("auszug_spaetestens_knapp", p["auszug_spaetestens"]):
        return False, h
    if hi < p["auszug_fruehestens"] or (p["auszug_spaetestens"] and lo > p["auszug_spaetestens"]):
        h.append(f"Enddatum anfragen (gesucht bis {p['auszug_fruehestens']:%d.%m.})")
    if i.bis_nur_monat:
        h.append("Auszug nur als Monat angegeben")
    return True, h


def profile_fuer(i: Inserat, text=None, nur=None):
    """Liste (profil, hinweise) aller passenden Profile. text=None -> nur Vorfilter."""
    out = []
    for p in (nur or C.PROFILE):
        if i.preis and i.preis > p["max_warmmiete"]:
            continue
        nah, ort_h = ort_profil(i, p)
        if not nah:
            continue
        if i.von is None and i.bis is None and text is None and i.quelle == "Kleinanzeigen":
            out.append((p, [])); continue    # KA-Daten erst auf der Detailseite
        ok, h = profil_zeitraum(i, p)
        if not ok:
            continue
        h += ort_h
        if text is not None and i.art == "WG-Zimmer":
            if p["wg_max_personen"] and i.wg_personen and i.wg_personen > p["wg_max_personen"]:
                continue
            if p["wg_max_personen"] and not i.wg_personen:
                h.append("WG-Größe prüfen")
            if p["wg_stil_pflicht"] and not any(k in text for k in C.WG_STIL_KEYWORDS):
                continue
        out.append((p, h))
    return out


def ende_aus_text(text, von):
    """Spätestes im Text genanntes Enddatum ("bis 31.3.27", "bis Ende Februar", "01.12 - 15.01") oder None."""
    if not von:
        return None
    t, funde = text.lower(), []

    def merke(tag, monat, jahr):
        if not 1 <= monat <= 12:
            return
        if jahr is None:
            jahr = von.year + (monat < von.month)
        elif jahr < 100:
            jahr += 2000
        letzter = monatsende(date(jahr, monat, 1))
        ende = letzter if tag is None else date(jahr, monat, max(1, min(tag, letzter.day)))
        if 0 < (ende - von).days < 1100:
            funde.append(ende)

    bis = r"(?:\bbis\s+(?:zum\s+|max(?:imal|\.)?\s+)*|\d\.?\s*[-–]\s*)"
    for m in re.finditer(bis + r"(\d{1,2})\.\s?(\d{1,2})(?:\.\s?(20\d\d|\d\d)?)?(?!\d|\s*(?:€|uhr|qm|m²))", t):
        merke(int(m[1]), int(m[2]), int(m[3]) if m[3] else None)
    monate = "|".join(MONATE)
    for m in re.finditer(r"(?:\bbis|[-–])\s*(?:zum\s+|einschließlich\s+)?(?:(\d{1,2})\.\s*|ende\s+|mitte\s+|anfang\s+)?("
                         + monate + r")\b(?:\s+(20\d\d))?", t):
        merke(int(m[1]) if m[1] else None, MONATE[m[2]], int(m[3]) if m[3] else None)
    return max(funde, default=None)


def vorname(kontakt):
    k = (kontakt or "").strip()
    if not k or re.search(r"gmbh|ug\b|ag\b|immobil|team|the |verwaltung|wohnen|living|apartment", k, re.I):
        return ""
    first = k.split()[0].strip(".")
    return first if len(first) > 1 else ""


# ---------- WG-Gesucht ----------
WGG_LISTEN = {
    "1-Zimmer-Wohnung": "https://www.wg-gesucht.de/1-zimmer-wohnungen-in-Muenchen.90.1.1.0.html"
                        "?offer_filter=1&city_id=90&noDeact=1&categories%5B0%5D=1&rMax={max}&fur=1&sort_column=0&sort_order=0",
    "WG-Zimmer": "https://www.wg-gesucht.de/wg-zimmer-in-Muenchen.90.0.1.0.html"
                 "?offer_filter=1&city_id=90&noDeact=1&categories%5B0%5D=0&rMax={max}&fur=1&sort_column=0&sort_order=0",
}


def wgg_seite(art, seite=0):
    """Inserate einer Ergebnisseite (ab 0). Leere Liste = hinter der letzten Seite."""
    out = []
    url = WGG_LISTEN[art].format(max=C.MAX_WARMMIETE)
    if seite:
        # mit offer_filter liefert WG-Gesucht immer wieder Seite 1
        url = url.replace(".0.html?offer_filter=1&", f".{seite}.html?")
    soup = BeautifulSoup(get(url), "html.parser")
    for c in soup.select(".offer_list_item[data-id]"):
        t = txt(c)
        href = c.get("href") or (c.select_one("a[href*='.html']") or {}).get("href", "")
        i = Inserat("WG-Gesucht", "wgg-" + c["data-id"], "https://www.wg-gesucht.de" + href if href.startswith("/") else href, art=art)
        i.titel = txt(c.select_one(".card-offer-title-text")) or c.get("aria-label", "")
        if m := re.search(r"(\d[\d.]*)\s*€\s*/\s*Monat", t):
            i.preis = int(m.group(1).replace(".", ""))
        if m := re.search(r"([\d,]+)\s*m²", t):
            i.groesse = m.group(1) + " m²"
        if m := re.search(r"(\d+)er WG", t):
            i.wg_personen = int(m.group(1))
        if m := re.search(r"\bmap\s+(.+?)\s+location_on\s+(.+?)\s+calendar_today", t):
            i.ort = m.group(1).replace("München ", "") + " · " + m.group(2)
        if m := re.search(r"calendar_today\s+(\d\d\.\d\d\.\d{4})(?:\s*-\s*(\d\d\.\d\d\.\d{4}))?", t):
            i.von = d(m.group(1))
            i.bis = d(m.group(2)) if m.group(2) else None
        i.kontakt = txt(c.select_one(".user-name"))
        if re.search(r"Freier Platz\s+man\b", t):  # WG sucht nur Männer
            continue
        out.append(i)
    if not soup.select(".offer_list_item[data-id]") and (seite == 0 or "München" not in txt(soup.h1)):
        raise RuntimeError(f"0 Inserate für {art} – evtl. blockiert/Captcha")
    return out


def wgg_liste():
    return [i for art in WGG_LISTEN for i in wgg_seite(art)]


def wgg_detail(i: Inserat):
    soup = BeautifulSoup(get(i.url), "html.parser")
    i.beschreibung = " ".join(txt(x) for x in soup.select("#ad_description_text, [id^=freitext], .freitext"))
    t = txt(soup.body).lower()
    if m := re.search(r"gesamtmiete\s*:?\s*(\d[\d.]*)\s*€", t):
        i.preis = int(m.group(1).replace(".", ""))
    if m := re.search(r"\badresse\s+(.{0,60}?)\s*\b(8\d{4})\s+münchen", t):
        i.adresse, i.plz = m[1].strip().title(), m[2]
    return t


# ---------- Kleinanzeigen ----------
KA_LISTE = "https://www.kleinanzeigen.de/s-auf-zeit-wg/muenchen/anzeige:angebote/preis::{max}/{seite}c199l6411"


def ka_liste(seite=1):
    """Inserate einer Ergebnisseite (ab 1). Leere Liste = hinter der letzten Seite."""
    soup = BeautifulSoup(get(KA_LISTE.format(max=C.MAX_WARMMIETE, seite=f"seite:{seite}/" if seite > 1 else "")), "html.parser")
    out = []
    kopf = re.search(r"([\d.]+)\s*-\s*[\d.]+\s+von\s+([\d.]+)", txt(soup.h1))
    if seite > 1 and not kopf:
        raise RuntimeError(f"Seite {seite} ohne Trefferzahl – evtl. blockiert")
    if kopf and int(kopf[1].replace(".", "")) > int(kopf[2].replace(".", "")):
        return out
    for a in soup.select("article[data-adid]"):
        t = txt(a)
        href = a.get("data-href") or (a.select_one("a[href*='/s-anzeige/']") or {}).get("href", "")
        i = Inserat("Kleinanzeigen", "ka-" + a["data-adid"], "https://www.kleinanzeigen.de" + href)
        i.titel = txt(a.select_one("h2")) or href.split("/")[-2].replace("-", " ")
        if m := re.search(r"\b(\d{5})\s+([A-ZÄÖÜ][\wäöüß\-]+(?:\s[a-z]{2,3}\s[A-ZÄÖÜ][\wäöüß]+)?)", t):
            i.ort = f"{m.group(1)} {m.group(2)}"
        prices = re.findall(r"(\d[\d.]*)\s*€", t)
        if prices:
            i.preis = int(prices[-1].replace(".", ""))
        if m := re.search(r"([\d,]+)\s*m²", t):
            i.groesse = m.group(1) + " m²"
        out.append(i)
    return out


def ka_monat(s):
    s = s.lower()
    if m := re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s):
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    if m := re.search(r"(" + "|".join(MONATE) + r")\s+(\d{4})", s):
        return date(int(m.group(2)), MONATE[m.group(1)], 1)
    return None


def ka_detail(i: Inserat):
    soup = BeautifulSoup(get(i.url), "html.parser")
    details = {}
    keys = ["Art der Unterkunft", "Mietart", "Verfügbar ab", "Verfügbar bis", "Zimmer", "Wohnfläche",
            "Warmmiete", "Kaltmiete", "Nebenkosten"]
    lis = [txt(li) for li in soup.find_all("li")]
    for t in lis:
        for k in keys:
            if t.startswith(k) and len(t) < 120 and k.lower() not in details:
                details[k.lower()] = t[len(k):].strip(" :")
    tags = " ".join(t for t in lis if len(t) < 40).lower()
    desc = txt(soup.select_one("#viewad-description-text"))
    i.beschreibung = desc
    i.titel = txt(soup.select_one("#viewad-title")) or i.titel
    i.adresse = txt(soup.select_one("#street-address")).strip(" ,")
    if m := re.match(r"\s*(\d{5})\s+(.+)", txt(soup.select_one("#viewad-locality"))):
        i.plz, i.ort = m[1], f"{m[1]} {m[2]}".replace("München - ", "")
    page = txt(soup.body)
    m = re.search(r"\b[A-ZÄÖÜ]\s+([A-ZÄÖÜ][a-zäöüß]+)[^|]{0,20}?\s+Privater Nutzer", page)
    i.kontakt = m.group(1) if m else ""
    if w := re.search(r"(\d[\d.]*)", details.get("warmmiete", "")):
        i.preis = int(w.group(1).replace(".", ""))
    art = details.get("art der unterkunft", "").lower()
    if "geteilt" in art or "shared" in art:
        return None
    i.art = "WG-Zimmer" if "zimmer" in art and "gesamte" not in art else "1-Zimmer-Wohnung"
    if i.art == "1-Zimmer-Wohnung":
        z = details.get("zimmer", "1").replace(",", ".")
        try:
            if float(z) > 1.5:
                return None
        except ValueError:
            pass
    if "möbliert" not in tags and "möbliert" not in desc.lower() and "furnished" not in desc.lower():
        return None
    i.von = ka_monat(details.get("verfügbar ab", ""))
    if i.von and i.von.day == 1 and re.search(r"[a-zä]+\s+\d{4}", details.get("verfügbar ab", "").lower()):
        # nur Monat angegeben -> Januar 2027 zählt als passend
        if (i.von.year, i.von.month) == (C.EINZUG_FRUEHESTENS.year, C.EINZUG_FRUEHESTENS.month):
            i.von = C.EINZUG_FRUEHESTENS
            i.hinweise.append("Einzug nur als Monat angegeben")
    mietart = details.get("mietart", "").lower()
    bis = details.get("verfügbar bis") or details.get("frei bis")
    i.bis = ka_monat(bis) if bis else None
    i.bis_nur_monat = bool(i.bis and not re.search(r"\d{1,2}\.\d{1,2}\.", bis or ""))
    if i.bis is None and "befristet" in mietart and "unbefristet" not in mietart:
        if "verlänger" not in desc.lower():
            i.bis = ende_aus_text(i.titel + " . " + desc, i.von)
        i.hinweise.append("Ende aus dem Text gelesen, bitte prüfen" if i.bis else "befristet – Enddatum im Text prüfen")
    if m := re.search(r"(\d+)\s*er[\s-]?wg", desc.lower() + " " + i.titel.lower()):
        i.wg_personen = int(m.group(1))
    if "warmmiete" not in details and not re.search(r"warm|inkl|gesamtmiete|all.?in", desc.lower()):
        i.hinweise.append("⚠️ prüfen, ob Preis warm ist")
    return (desc + " " + i.titel).lower()


# ---------- Telegram ----------
EN = {"the", "and", "you", "is", "with", "room", "flat", "apartment", "we", "are", "for", "in", "of",
      "available", "looking", "our", "it", "to", "this", "a", "an", "kitchen", "rent", "from", "will"}
DE = {"der", "die", "und", "das", "ist", "mit", "zimmer", "wohnung", "wir", "sind", "für", "ein", "eine",
      "ab", "suchen", "unsere", "es", "zu", "dies", "küche", "miete", "von", "auf", "nicht", "sich"}


def ist_englisch(i: Inserat):
    worte = re.findall(r"[a-zäöüß]+", (i.beschreibung or i.titel).lower())
    en = sum(w in EN for w in worte)
    de = sum(w in DE for w in worte)
    return en >= 5 and en > 1.5 * de


TRENNER = "===ENGLISH==="


def vorlagen():
    """Secret ANFRAGE_VORLAGE: deutsche Vorlage, optional + TRENNER + englische Vorlage."""
    roh = os.environ.get("ANFRAGE_VORLAGE") or TEMPLATE_FILE.read_text(encoding="utf-8")
    de, _, en = roh.partition(TRENNER)
    return de, os.environ.get("ANFRAGE_VORLAGE_EN") or en.strip() or None


def anfrage_en(i: Inserat):
    vorlage = vorlagen()[1]
    if not vorlage:
        return None
    name = vorname(i.kontakt)
    objekt = ("your flat" if i.art == "1-Zimmer-Wohnung" else "your room") if name else \
             ("the flat" if i.art == "1-Zimmer-Wohnung" else "the room")
    ort = re.sub(r"^\d{5}\s+", "", i.ort.split(" · ")[0]) or "Munich"
    return (vorlage.replace("{gruss}", f"Hi {name}!" if name else "Hi!")
                   .replace("{objekt}", objekt).replace("{ort}", ort)).strip()


def anfrage(i: Inserat):
    if ist_englisch(i) and (en := anfrage_en(i)):
        return en
    vorlage = vorlagen()[0]
    name = vorname(i.kontakt)
    objekt = "deine Wohnung" if i.art == "1-Zimmer-Wohnung" else "euer WG-Zimmer"
    if not name:
        objekt = "die Wohnung" if i.art == "1-Zimmer-Wohnung" else "das WG-Zimmer"
    ort = i.ort.split(" · ")[0]
    ort = re.sub(r"^\d{5}\s+", "", ort)
    ort = {"Au": "der Au", "Au-Haidhausen": "Haidhausen"}.get(ort, ort)
    return (vorlage.replace("{gruss}", f"Hallo {name}!" if name else "Hallo!")
                   .replace("{objekt}", objekt)
                   .replace("{ort}", ort or "München")).strip()


CHAT = {"id": None}


def chat_id(state):
    """Chat-ID aus Secret, gespeichertem Zustand oder der ersten Nachricht an den Bot."""
    cid = os.environ.get("TELEGRAM_CHAT_ID") or state.get("chat_id")
    tok = (os.environ.get("TELEGRAM_TOKEN") or "").strip()
    if not cid and tok:
        me = requests.get(f"https://api.telegram.org/bot{tok}/getMe", timeout=30).json()
        print("Bot:", me.get("result", {}).get("username") if me.get("ok") else f"Token ungültig ({me.get('description')})")
        wh = requests.get(f"https://api.telegram.org/bot{tok}/getWebhookInfo", timeout=30).json()
        if wh.get("result", {}).get("url"):
            requests.get(f"https://api.telegram.org/bot{tok}/deleteWebhook", timeout=30)
        r = requests.get(f"https://api.telegram.org/bot{tok}/getUpdates", timeout=30).json()
        print("Updates:", len(r.get("result", [])), "ok" if r.get("ok") else r.get("description"))
        for u in r.get("result", []):
            if (m := u.get("message")) and m.get("chat", {}).get("type") == "private":
                cid = str(m["chat"]["id"])
        if cid:
            state["chat_id"] = cid
            CHAT["id"] = cid
            telegram("✅ Wohnungs-Agent verbunden! Ab jetzt bekommst du hier neue Treffer.")
        else:
            print("Noch keine Chat-ID: schreib dem Bot einmal eine Nachricht.")
    CHAT["id"] = cid


def telegram(text):
    tok, chat = (os.environ.get("TELEGRAM_TOKEN") or "").strip(), CHAT["id"]
    if not tok or not chat:
        print("---- (kein Telegram konfiguriert) ----\n" + text)
        return True
    for versuch in range(4):  # kurze Netzwerkfehler abfangen statt den Lauf abzubrechen
        try:
            r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", timeout=30,
                              json={"chat_id": chat, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True})
        except requests.RequestException as ex:
            print(f"Telegram-Verbindungsfehler (Versuch {versuch + 1}/4): {type(ex).__name__}")
        else:
            if r.ok:
                return True
            print("Telegram-Fehler:", r.status_code, r.text[:300])
            if r.status_code != 429 and r.status_code < 500:
                return False  # z.B. ungültiges HTML: Wiederholen bringt nichts
        time.sleep(2 ** versuch * 3)
    return False


def melde(i: Inserat, treffer):
    e = html.escape
    zr = f"{i.von:%d.%m.%Y}" if i.von else "?"
    befristet = any("Enddatum im Text" in x for x in i.hinweise)
    zr += f" – {i.bis:%d.%m.%Y}" if i.bis else " – ?" if befristet else " – unbefristet"
    if i.bis_nur_monat and i.bis:
        zr = zr.rsplit("– ", 1)[0] + f"– {i.bis:%m/%Y}"
    art = i.art + (f" ({i.wg_personen}er WG)" if i.wg_personen else "")
    labels = " + ".join(p["label"] for p, _ in treffer)
    lines = [f"<b>{e(labels)}</b>", f"🏠 <b>{e(i.titel[:120])}</b>",
             f"💶 {i.preis or '?'} € · {e(i.groesse)} · {e(art)}",
             f"📍 {e(i.ort)}", f"📅 {zr}", f"🔎 {i.quelle}"]
    hinweise = list(dict.fromkeys(i.hinweise + [x for _, h in treffer for x in h]))
    if hinweise:
        lines.append("ℹ️ " + e("; ".join(hinweise)))
    lines.append(f'👉 <a href="{e(i.url)}">Zum Inserat</a>')
    ziel = next((C.UMKREIS[p["umkreis"]]["ziel"] for p, _ in treffer if p.get("umkreis")), None)
    if ziel and (i.adresse or i.plz or i.ort):
        lines.append(f'🚇 <a href="{e(route(i, ziel))}">Fahrzeit bis Werksviertel</a>')
    if not telegram("\n".join(lines)):
        return False
    if any(p["anfrage"] for p, _ in treffer):
        telegram(f"<pre>{e(anfrage(i))}</pre>")
    return True


# ---------- Wiederholungen ----------
def merkmale(i: Inserat):
    """Schlüssel, an denen dasselbe Zimmer in einem zweiten Inserat erkannt wird."""
    norm = lambda s: re.sub(r"[^a-z0-9äöü]", "", s.lower().replace("ß", "ss"))
    out = []
    titel = norm(i.titel)
    if len(titel) >= 15 and i.preis:
        out.append(f"t:{titel[:80]}:{i.preis}")
    if " · " in i.ort and i.groesse:
        strasse = re.sub(r"\s*\d+\s*[a-z]?$", "", i.ort.split(" · ", 1)[1].strip().lower())
        strasse = re.sub(r"str(\.|asse|aße)?$", "str", norm(strasse).replace("strasse", "str"))
        if len(strasse) >= 5:
            out.append(f"s:{strasse}:{norm(i.groesse)}:{i.wg_personen or 1}")
    return out


# ---------- Ablauf ----------
class Budget:
    def __init__(self):
        self.start = time.monotonic()

    def zeit_ok(self):
        return time.monotonic() - self.start < C.MAX_LAUFZEIT_SEKUNDEN


def lade_state():
    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {}
    state.setdefault("errors", {})
    state.pop("nachpruefen", None)
    if "gemeldet" not in state:            # Umstellung vom alten Format
        state["gemeldet"] = {k: list(v) for v, ids in C.BEREITS_GEMELDET.items() for k in ids.split()}
    state.setdefault("zimmer", {})
    if state.get("rueckschau", {}).get("nr") != C.RUECKSCHAU:
        # alles neu prüfen, auch früher Gesehenes; "gemeldet" verhindert doppelte Nachrichten
        state["rueckschau"] = {"nr": C.RUECKSCHAU, "offen": {n: 1 for n in QUELLEN}, "treffer": 0, "fehler": 0}
        state["seen"] = []
    return state


# name -> (Seite laden, Detailseite, Nummer der ersten Seite)
QUELLEN = {
    "WG-Gesucht 1-Zimmer": (lambda s: wgg_seite("1-Zimmer-Wohnung", s), wgg_detail, 0),
    "Kleinanzeigen": (ka_liste, ka_detail, 1),
    "WG-Gesucht WG-Zimmer": (lambda s: wgg_seite("WG-Zimmer", s), wgg_detail, 0),
}


def pruefe(items, detail, state, seen, budget, details_left):
    """Prüft Inserate und meldet Treffer. Rückgabe: (Treffer, übrige Detailseiten, alles geschafft?)"""
    treffer = 0
    for i in items:
        if i.id in seen:
            continue
        schon = state["gemeldet"].get(i.id, [])
        offen = [p for p in C.PROFILE if p["key"] not in schon]
        # Vorfilter ohne Detailseite
        if (not offen or (i.preis and i.preis < C.MIN_MIETE)
                or not profile_fuer(i, nur=offen)):
            seen.add(i.id)
            continue
        if details_left <= 0 or not budget.zeit_ok():
            return treffer, details_left, False  # nächster Lauf macht hier weiter
        details_left -= 1
        try:
            text = detail(i)
        except Exception as ex:  # noqa: BLE001
            print("Detailfehler", i.url, ex)
            continue
        seen.add(i.id)
        if text is None or any(k in text for k in C.AUSSCHLUSS_KEYWORDS):
            continue
        passend = profile_fuer(i, text, nur=offen)
        if not passend:
            continue
        keys = [p["key"] for p, _ in passend]
        # dasselbe Zimmer unter anderer Nummer: gleicher Titel + Preis -> überspringen, gleiche Straße + Größe -> Hinweis
        doppelt = False
        for m in merkmale(i):
            alt = state["zimmer"].get(m)
            if not alt or alt["id"] == i.id:
                continue
            if m.startswith("t:") and set(keys) <= set(alt["keys"]):
                doppelt = True
            else:
                i.hinweise.append(f"evtl. dasselbe Zimmer wie „{alt['titel']}“")
        if doppelt:
            print("Doppelt, übersprungen:", i.url)
            continue
        if not melde(i, passend):
            seen.discard(i.id)  # nicht gesendet: später erneut versuchen
            continue
        state["gemeldet"][i.id] = sorted(set(schon) | set(keys))
        for m in merkmale(i):
            state["zimmer"].setdefault(m, {"id": i.id, "titel": i.titel[:50], "keys": keys})
        treffer += 1
    return treffer, details_left, True


def rueckschau(state, seen, budget, details_left):
    """Blättert durch alle weiteren Ergebnisseiten; merkt sich, wo der nächste Lauf weitermacht."""
    r = state["rueckschau"]
    if not r["offen"]:
        return
    for name in list(r["offen"]):
        laden, detail, erste = QUELLEN[name]
        bekannt, ohne_neues = set(seen), 0
        while budget.zeit_ok():
            n = r["offen"][name]
            try:
                items = laden(erste + n)
            except Exception as ex:  # noqa: BLE001
                r["fehler"] += 1
                print(f"Rückschau {name} Seite {n + 1}: Fehler {ex}")
                if r["fehler"] >= 5:       # Seite dauerhaft kaputt: überspringen
                    r["fehler"] = 0
                    r["offen"][name] = n + 1
                break
            r["fehler"] = 0
            # WG-Gesucht wiederholt hinter dem Ende die letzte Seite, statt eine leere zu liefern
            ohne_neues = 0 if any(i.id not in bekannt for i in items) else ohne_neues + 1
            bekannt |= {i.id for i in items}
            if not items or ohne_neues >= 4 or n >= 100:
                del r["offen"][name]
                print(f"Rückschau {name}: fertig nach {n} Seiten")
                break
            t, details_left, fertig = pruefe(items, detail, state, seen, budget, details_left)
            r["treffer"] += t
            if not fertig:
                print(f"Rückschau pausiert bei {name}, Seite {n + 1}")
                return
            r["offen"][name] = n + 1
    if not r["offen"]:
        telegram(f"✅ Rückschau fertig: alle älteren Inserate geprüft, {r['treffer']} Treffer gemeldet.")


def main():
    state = lade_state()
    seen = set(state["seen"])
    chat_id(state)
    if os.environ.get("TELEGRAM_TOKEN") and not CHAT["id"]:
        return  # erst suchen, wenn Telegram verbunden ist
    budget = Budget()
    rueck = bool(state["rueckschau"]["offen"])
    details_left = C.RUECKSCHAU_DETAILS_PRO_LAUF if rueck else C.MAX_DETAILSEITEN_PRO_LAUF
    treffer = 0

    for name, liste, detail in [("WG-Gesucht", wgg_liste, wgg_detail), ("Kleinanzeigen", ka_liste, ka_detail)]:
        try:
            items = liste()
            print(f"{name}: {len(items)} Inserate gelesen")
            state["errors"][name] = 0
        except Exception as ex:  # noqa: BLE001
            n = state["errors"].get(name, 0) + 1
            state["errors"][name] = n
            print(f"{name}: Fehler {ex}")
            if n == 6:
                telegram(f"⚠️ Wohnungs-Agent: {name} liefert seit {n} Läufen Fehler ({html.escape(str(ex)[:150])}).")
            continue
        t, details_left, _ = pruefe(items, detail, state, seen, budget, details_left)
        treffer += t

    vorher = state["rueckschau"]["treffer"]
    rueckschau(state, seen, budget, details_left)
    print(f"Fertig: {treffer} neue Treffer, {state['rueckschau']['treffer'] - vorher} aus der Rückschau")
    if not os.environ.get("TELEGRAM_TOKEN"):
        print("Testmodus (kein Telegram): gesehene Inserate werden nicht gespeichert.")
        return
    state["seen"] = sorted(seen)
    STATE_FILE.write_text(json.dumps(state, indent=0, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
