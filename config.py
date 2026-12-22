"""Alle Suchkriterien an einem Ort. Hier anpassen, der Rest läuft automatisch."""
from datetime import date

# Suchprofile – jedes Inserat wird gegen alle Profile geprüft und mit dem Label markiert
PROFILE = [
    dict(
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
        anfrage=True,
    ),
    dict(
        label="🔵 Suche B · Jan–Apr",
        max_warmmiete=850,
        frei_ab_fruehestens=date(2026, 12, 1),
        einzug_fruehestens=date(2027, 1, 1),
        einzug_spaetestens=date(2027, 1, 11),
        auszug_fruehestens=date(2027, 4, 4),
        auszug_spaetestens=date(2027, 4, 15),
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

# Stadtteile mit max. ~30 Min Öffis zum Ostbahnhof / Werksviertel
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

MAX_DETAILSEITEN_PRO_LAUF = 25          # schont die Seiten
PAUSE_SEKUNDEN = 2

# Ausschlüsse (im Inseratstext)
AUSSCHLUSS_KEYWORDS = [
    "studentenverbindung", "studentische verbindung", "verbindungshaus", "burschenschaft", "corps ",
    "korporation", "landsmannschaft", "bundesbruder", "aktivitas", "cartellverband", "katholisch",
    "kath. ", "evangelisch", "christliche wg", "christliches", "glaubens", "religiös", "kirchlich",
    "gemeindehaus", "nur für männer", "nur männer", "nur männlich", "männer-wg", "jungs-wg",
    "mitbewohner (m)", "student (m)", "männlichen mitbewohner",
]
