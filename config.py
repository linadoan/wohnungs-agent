"""Alle Suchkriterien an einem Ort. Hier anpassen, der Rest läuft automatisch."""
from datetime import date

# Suchprofile – jedes Inserat wird gegen alle Profile geprüft und mit dem Label markiert
PROFILE = [
    dict(
        key="A",
        label="🟢 Suche A · Jan–Aug",
        max_warmmiete=900,
        frei_ab_fruehestens=date(2026, 12, 1),   # Dez. mit Hinweis
        einzug_fruehestens=date(2027, 1, 1),
        einzug_spaetestens=date(2027, 1, 15),
        auszug_fruehestens=date(2027, 8, 31),
        auszug_spaetestens=None,
        unbefristet_ok=True,                      # als 2. Wahl markiert
        wg_max_personen=3,                        # inkl. dir
        wg_stil_pflicht=True,                     # Altbau/modern/saniert
        umkreis="WERKSVIERTEL",                   # max. ~30 Min bis air up, siehe unten
        anfrage=True,
    ),
    dict(
        key="B",
        label="🔵 Suche B · Jan–Apr",
        max_warmmiete=850,
        frei_ab_fruehestens=date(2026, 12, 1),
        einzug_fruehestens=date(2027, 1, 1),
        einzug_spaetestens=date(2027, 1, 11),
        auszug_fruehestens=date(2027, 4, 4),
        auszug_spaetestens=date(2027, 4, 15),
        # knapp daneben: trotzdem melden, mit Hinweis "Enddatum anfragen"
        auszug_fruehestens_knapp=date(2027, 3, 31),
        auszug_spaetestens_knapp=date(2027, 4, 30),
        unbefristet_ok=False,
        wg_max_personen=None,
        wg_stil_pflicht=False,
        anfrage=False,
    ),
]
MAX_WARMMIETE = max(p["max_warmmiete"] for p in PROFILE)
EINZUG_FRUEHESTENS = min(p["einzug_fruehestens"] for p in PROFILE)

# WG-Zimmer nur, wenn eins dieser Wörter im Inserat steht
WG_STIL_KEYWORDS = ["altbau", "saniert", "renoviert", "modern", "neubau", "erstbezug", "hochwertig", "stuck", "dielen"]

# Strenger Umkreis: max. ~30 Min Öffis von Tür zu Tür (geschätzt). Die Postleitzahl entscheidet;
# der Stadtteil zählt nur, solange keine Postleitzahl bekannt ist.
#   nah    = passt
#   grenze = wird gemeldet, mit Hinweis "Fahrzeit prüfen"
#   alles andere fällt weg (z. B. Pasing, Obermenzing, Freimann, Hadern, Blumenau, 80689)
UMKREIS = {
    "WERKSVIERTEL": dict(
        ziel="Werksviertel-Mitte, München",
        plz_nah={
            "80331", "80333", "80335", "80336", "80337", "80339", "80469", "80538", "80539", "80799",
            "81539", "81541", "81543", "81667", "81669", "81671", "81673", "81675", "81677", "81679", "81735",
        },
        plz_grenze={
            "80634", "80636", "80637", "80639", "80686", "80687", "80796", "80797", "80798", "80801", "80802",
            "80803", "80804", "80805", "81369", "81371", "81373", "81379", "81545", "81547", "81549", "81737",
            "81739", "81825", "81827", "81829", "81925", "81927", "81929", "85540", "85774",
        },
        nah=["altstadt", "lehel", "zentrum", "au", "haidhausen", "berg am laim", "berg-am-laim", "werksviertel",
             "ramersdorf", "giesing", "obergiesing", "untergiesing", "maxvorstadt", "ludwigsvorstadt",
             "isarvorstadt", "glockenbach", "gärtnerplatz", "schlachthof", "schwanthalerhöhe", "westend",
             "theresienhöhe", "steinhausen", "zamdorf", "bogenhausen"],
        grenze=["perlach", "neuperlach", "fasangarten", "harlaching", "trudering", "riem", "messestadt", "denning",
                "englschalking", "oberföhring", "daglfing", "schwabing", "schwabing-west", "schwabing-freimann",
                "sendling", "neuhausen", "nymphenburg", "laim", "haar", "unterföhring"],
        raus=["pasing", "obermenzing", "hadern", "blumenau", "freimann"],
    ),
}

# Suche B: grober Umkreis nach Stadtteilen
STADTTEILE = [
    "au", "haidhausen", "au-haidhausen", "bogenhausen", "berg am laim", "ramersdorf", "perlach", "neuperlach",
    "giesing", "obergiesing", "untergiesing", "fasangarten", "harlaching", "trudering", "riem", "messestadt",
    "zamdorf", "steinhausen", "denning", "englschalking", "oberföhring", "daglfing",
    "altstadt", "lehel", "maxvorstadt", "ludwigsvorstadt", "isarvorstadt", "glockenbach", "gärtnerplatz",
    "schlachthof", "schwabing", "sendling", "westend", "schwanthalerhöhe", "theresienhöhe", "neuhausen",
    "nymphenburg", "laim", "pasing", "haar", "unterföhring", "zentrum",
]
# Postleitzahlen (für Kleinanzeigen) im selben Radius
PLZ = {
    "80331", "80333", "80335", "80336", "80337", "80339", "80469", "80538", "80539", "80634", "80636",
    "80637", "80639", "80686", "80687", "80689", "80796", "80797", "80798", "80799", "80801", "80802",
    "80803", "80804", "80805", "81241", "81369", "81371", "81373", "81377", "81379", "81539", "81541",
    "81543", "81545", "81547", "81549", "81667", "81669", "81671", "81673", "81675", "81677", "81679",
    "81735", "81737", "81739", "81825", "81827", "81829", "81925", "81927", "81929", "85540", "85774",
}

MAX_DETAILSEITEN_PRO_LAUF = 25          # neue Inserate; schont die Seiten
MIN_MIETE = 150                         # darunter meist Preis pro Nacht

# Rückschau: geht einmalig alle Ergebnisseiten durch, verteilt auf mehrere Läufe.
# Nummer erhöhen = alles noch einmal prüfen (bereits Gemeldetes kommt nicht doppelt).
RUECKSCHAU = 1
RUECKSCHAU_DETAILS_PRO_LAUF = 80
MAX_LAUFZEIT_SEKUNDEN = 330             # Workflow bricht nach 8 Minuten ab
PAUSE_SEKUNDEN = 2

# Ausschlüsse (im Inseratstext)
AUSSCHLUSS_KEYWORDS = [
    "studentenverbindung", "studentische verbindung", "verbindungshaus", "burschenschaft", "corps ",
    "korporation", "landsmannschaft", "bundesbruder", "aktivitas", "cartellverband", "katholisch",
    "kath. ", "evangelisch", "christliche wg", "christliches", "glaubens", "religiös", "kirchlich",
    "gemeindehaus", "nur für männer", "nur männer", "nur männlich", "männer-wg", "jungs-wg",
    "mitbewohner (m)", "student (m)", "männlichen mitbewohner",
]

# Vor der Umstellung (22.12.2026) schon per Telegram gemeldet -> nicht noch einmal schicken
BEREITS_GEMELDET = {
    "A": """
        ka-3603794868 wgg-8228352 wgg-14512505 ka-3604776595 ka-3605074233 wgg-14420788 wgg-3589188
        wgg-14486815 wgg-14494598 wgg-14498813 wgg-14499033 wgg-14490603 wgg-14490595 wgg-9948238
        wgg-14502230 wgg-14504696 wgg-14504748 wgg-12921531 wgg-14487325 wgg-14490583 ka-3602298653
        wgg-14505110 wgg-14505186 wgg-14505451 wgg-14505490 wgg-9808566 ka-3603182389 wgg-13584136
        wgg-14509169 wgg-14487211 ka-3598853396 wgg-14226080 ka-3599215245 ka-3599379133 wgg-4981344
        wgg-14490890 wgg-14483792 wgg-14490429 ka-3599581720 ka-3599604202 ka-3599902687 ka-3599869014
        ka-3599905203 ka-3600500505 wgg-14494976 wgg-14498254 wgg-14498100 wgg-14498596 ka-3601268448
        ka-3595027887 wgg-14475942 wgg-9200294 wgg-14398122 wgg-14477682 wgg-13041360 wgg-14476733
        wgg-14480275 wgg-14465650 ka-3596712163 ka-3596884802 wgg-14483118 wgg-14483643 wgg-13668814
        wgg-3435645 wgg-14486513 wgg-11542829 wgg-14486632 ka-3598378372 ka-3598438528 wgg-11385593
        wgg-14466110 ka-3593334017 wgg-14350287 wgg-14447791 wgg-14469022 wgg-14331814 ka-3570559508
        ka-3593816466 wgg-14469849 wgg-14469823 ka-3594202890 wgg-5516332 wgg-5827078 wgg-14420705
        wgg-14470170 wgg-14361986 ka-3594299864 wgg-14401809 wgg-12377902 wgg-8394831 wgg-14191643
        wgg-14448532 ka-3591381972 wgg-12310851 wgg-12839899 ka-3592034526 wgg-14461673 wgg-8750222
        wgg-14461837 wgg-14458273 wgg-14457824 wgg-8628837 wgg-14415876 wgg-14465205 ka-3592965622
        wgg-12345105 ka-3593148686 wgg-12023638 ka-3593202466 wgg-14449249 ka-3588827502 wgg-14393912
        wgg-14451800 wgg-14451317 wgg-14451700 wgg-13549347 ka-3589764213 wgg-14454614 wgg-14304378
        wgg-14451254 wgg-11973569 wgg-9858030 wgg-6420780 wgg-14455963 wgg-14455410 wgg-5707571
        wgg-14458365 wgg-14236820 wgg-11923550 wgg-14439552 wgg-14439918 wgg-4660239 ka-3587395782
        wgg-8862122 wgg-14320549 wgg-14438622 ka-3587631873 wgg-14442068 wgg-12115948 ka-3588000186
        wgg-10246243 ka-3588122572 ka-3415012840 wgg-14445579 wgg-14445578 ka-3588336305 ka-3566279476
        wgg-14443321 wgg-6855095 wgg-14426115 wgg-13908679 wgg-6887637 wgg-8228587 wgg-14419842
        wgg-14402721 wgg-12132972 wgg-14430320 wgg-14320555 ka-3585273587 ka-3585268574 wgg-10485566
        wgg-14415703 wgg-5513150 wgg-14392216 ka-3586447690 wgg-14435283 wgg-14366184 wgg-11813638
        wgg-14439330 wgg-14350994 wgg-14398302 wgg-9645362 wgg-11486993 wgg-12178481 wgg-14383798
        wgg-14384993 wgg-12845114 wgg-14398178 wgg-5130431 wgg-14420424 wgg-12731298 wgg-12023586
        wgg-9225941 wgg-14384917 wgg-14108615 wgg-14320554 wgg-12197032 wgg-7898618 wgg-14420586
        wgg-14402004 wgg-14345844 ka-3582233546 ka-3579249905 ka-3569569680 ka-3566150270 ka-3583433419
        wgg-14290853 wgg-7651984
    """,
    "B": """
        ka-3598867391 ka-3586278592 wgg-11856586 wgg-14497708 ka-3595275781 wgg-11980919 wgg-14505797
        wgg-8821235 wgg-14308172 wgg-14429374 ka-3599743700 ka-3593669509
    """,
}
