"""Fictitious BVL data in the shape of the PSM-DB API (lower-case keys as ORDS
returns them). Products, uses and crop groups are invented for testing; only the
EPPO codes of the crops are real (DAUCS carrot, APUGD celeriac, LACSA lettuce)."""

D = "T00:00:00Z"

FIXTURE = {
    ("stand", ()): [{"datum": "2026-11-01" + D}],
    # --- products
    ("mittel", (("kennr", "000001-00"),)): [{
        "kennr": "000001-00", "mittelname": "Demo-Fungizid", "formulierung_art": "SC",
        "zul_erstmalig_am": "2020-01-01" + D, "zul_ende": "2030-12-31" + D}],
    ("mittel_abgelaufen", (("kennr", "000002-00"),)): [{
        "kennr": "000002-00", "mittelname": "Alt-Insektizid", "formulierung_art": "EC",
        "zul_ende": "2026-06-30" + D, "aufbrauchfrist": "2027-12-31" + D, "status": "abgelaufen"}],
    ("mittel_abgelaufen", (("kennr", "000003-00"),)): [{
        "kennr": "000003-00", "mittelname": "Uralt-Herbizid", "formulierung_art": "WG",
        "zul_ende": "2025-01-31" + D, "aufbrauchfrist": "2026-07-31" + D, "status": "abgelaufen"}],
    # --- uses
    ("awg", (("kennr", "000001-00"),)): [
        # field names and value formats as delivered by the live API (probe 2026-11-29)
        {"awg_id": "000001-00/00-001", "kennr": "000001-00", "anwendungsbereich": "FX",
         "anwendungstechnik": "SXX", "wirkungsbereich": "F", "kultur_erl": None,
         "schadorg_erl": "Möhrenschwärze", "anwendungen_anz_je_befall": 1,
         "anwendungen_max_je_vegetation": 2, "aw_abstand_von": 7, "aw_abstand_bis": 14,
         "aw_abstand_einheit": "D", "stadium_kultur_von": "13", "stadium_kultur_bis": "49",
         "stadium_kultur_kodeliste": 151},
        {"awg_id": "000001-00/00-002", "kennr": "000001-00", "anwendungsbereich": "FX",
         "kultur_erl": "Salat", "schadorg_erl": "Falscher Mehltau", "anwendungen_max_je_vegetation": 1},
    ],
    ("awg", (("kennr", "000002-00"),)): [
        {"awg_id": "000002-00/00-001", "kennr": "000002-00", "kultur_erl": "Möhre",
         "schadorg_erl": "Möhrenfliege", "anwendungen_max_je_kultur": 3}],
    ("awg", (("kennr", "000003-00"),)): [
        {"awg_id": "000003-00/00-001", "kennr": "000003-00", "kultur_erl": "Möhre",
         "anwendungen_max_je_kultur": 1}],
    ("awg_zulassung", (("awg_id", "000001-00/00-001"),)): [{"awg_id": "000001-00/00-001", "zul_ende": "2030-12-31" + D}],
    ("awg_zulassung", (("awg_id", "000001-00/00-002"),)): [{"awg_id": "000001-00/00-002", "zul_ende": "2030-12-31" + D}],
    ("awg_kultur", (("awg_id", "000001-00/00-001"),)): [
        {"awg_id": "000001-00/00-001", "kultur": "XWURZ", "ausgenommen": "N", "sortier_nr": 1},
        {"awg_id": "000001-00/00-001", "kultur": "APUGD", "ausgenommen": "J", "sortier_nr": 2}],
    ("awg_kultur", (("awg_id", "000001-00/00-002"),)): [
        {"awg_id": "000001-00/00-002", "kultur": "LACSA", "ausgenommen": "N", "sortier_nr": 1}],
    ("awg_kultur", (("awg_id", "000002-00/00-001"),)): [
        {"awg_id": "000002-00/00-001", "kultur": "DAUCS", "ausgenommen": "N"}],
    ("awg_kultur", (("awg_id", "000003-00/00-001"),)): [
        {"awg_id": "000003-00/00-001", "kultur": "DAUCS", "ausgenommen": "N"}],
    ("awg_aufwand", (("awg_id", "000001-00/00-001"),)): [
        {"awg_id": "000001-00/00-001", "sortier_nr": 1, "aufwandbedingung": "Wurzelgemüse",
         "m_aufwand": 1.5, "m_aufwand_einheit": "LH", "w_aufwand_von": 200, "w_aufwand_bis": 600,
         "w_aufwand_einheit": "LH"}],
    ("awg_aufwand", (("awg_id", "000001-00/00-002"),)): [
        {"awg_id": "000001-00/00-002", "aufwandbedingung": " ", "sortier_nr": 1, "m_aufwand": 1.0, "m_aufwand_einheit": "LH"}],
    ("awg_aufwand", (("awg_id", "000002-00/00-001"),)): [
        {"awg_id": "000002-00/00-001", "sortier_nr": 1, "m_aufwand": 0.2, "m_aufwand_einheit": "LH"}],
    ("awg_aufwand", (("awg_id", "000003-00/00-001"),)): [
        {"awg_id": "000003-00/00-001", "sortier_nr": 1, "m_aufwand": 2.0, "m_aufwand_einheit": "KH"}],
    ("awg_wartezeit", (("awg_id", "000001-00/00-001"),)): [
        {"awg_wartezeit_nr": 11, "awg_id": "000001-00/00-001", "kultur": "XWURZ", "gesetzt_wartezeit": 14,
         "sortier_nr": 1},
        {"awg_wartezeit_nr": 12, "awg_id": "000001-00/00-001", "kultur": "DAUCS", "gesetzt_wartezeit": 21,
         "sortier_nr": 2}],
    ("awg_wartezeit", (("awg_id", "000001-00/00-002"),)): [
        {"awg_wartezeit_nr": 13, "awg_id": "000001-00/00-002", "kultur": "LACSA",
         "gesetzt_wartezeit": None, "gesetzt_wartezeit_bem": "F"}],
    ("awg_wartezeit", (("awg_id", "000002-00/00-001"),)): [
        {"awg_wartezeit_nr": 21, "awg_id": "000002-00/00-001", "kultur": "DAUCS", "gesetzt_wartezeit": 7}],
    # --- crop tree: DAUCS, APUGD -> XWURZ -> XGEMU
    # live API delivers duplicate parent rows
    ("kultur_gruppe", (("kultur", "DAUCS"),)): [{"kultur": "DAUCS", "kultur_gruppe": "XWURZ"},
                                               {"kultur": "DAUCS", "kultur_gruppe": "XWURZ"}],
    ("kultur_gruppe", (("kultur", "APUGD"),)): [{"kultur": "APUGD", "kultur_gruppe": "XWURZ"}],
    ("kultur_gruppe", (("kultur", "XWURZ"),)): [{"kultur": "XWURZ", "kultur_gruppe": "XGEMU"}],
    ("kode", (("kode", "DAUCS"), ("sprache", "DE"))): [
        {"kode": "DAUCS", "kodeliste": 948, "kodetext": "Möhre", "sprache": "DE"}],
    ("kode", (("kode", "XWURZ"), ("sprache", "DE"))): [
        {"kode": "XWURZ", "kodeliste": 948, "kodetext": "Wurzelgemüse (Test)", "sprache": "DE"}],
    # --- phase 2b: active substances, conditions of use, tank mixtures (fictitious)
    ("wirkstoff_gehalt", (("kennr", "000001-00"),)): [
        {"kennr": "000001-00", "wirknr": "0901", "wirkvar": "X00", "gehalt_rein": 0,
         "gehalt_rein_grundstruktur": 250, "gehalt_einheit": "GL"}],
    ("wirkstoff", (("wirknr", "0901"),)): [
        {"wirknr": "0901", "wirkstoffname": "Demostrobin", "wirkstoffname_en": "demostrobin",
         "genehmigt": "J", "kategorie": "Fungizid"}],
    ("auflagen", (("ebene", "000001-00"),)): [
        {"ebene": "000001-00", "auflage": "NW606", "auflagenr": 101, "abstand": 10,
         "redu_abstand": "50 % 5,75 % 5,90 % 1", "anwendbest": "J"},
        {"ebene": "000001-00", "auflage": "NW262", "auflagenr": 105, "abstand": None, "anwendbest": "N"},
        {"ebene": "000001-00", "auflage": "SF245-02", "auflagenr": 102, "anwendbest": "J"}],
    ("auflagen", (("ebene", "000001-00/00-001"),)): [
        {"ebene": "000001-00/00-001", "auflage": "NT102", "auflagenr": 103, "anwendbest": "J"},
        {"ebene": "000001-00/00-001", "auflage": "NW607-1", "auflagenr": 106, "abstand": None,
         "redu_abstand": "50 % 20,75 % 15,90 % 15", "anwendbest": "J"},
        {"ebene": "000001-00/00-001", "auflage": "WH951", "auflagenr": 104, "kultur": "APUGD"}],
    ("auflage_redu", (("auflagenr", "101"),)): [
        {"auflagenr": 101, "kategorie": "50 %", "redu_abstand": " 5"},
        {"auflagenr": 101, "kategorie": "75 %", "redu_abstand": " 5"},
        {"auflagenr": 101, "kategorie": "90 %", "redu_abstand": " 1"}],
    ("auflage_redu", (("auflagenr", "106"),)): [
        {"auflagenr": 106, "kategorie": "50 %", "redu_abstand": " 20"},
        {"auflagenr": 106, "kategorie": "75 %", "redu_abstand": " 15"},
        {"auflagenr": 106, "kategorie": "90 %", "redu_abstand": " 15"}],
    ("awg_partner", (("awg_id", "000001-00/00-001"),)): [
        {"awg_id": "000001-00/00-001", "partner_kennr": "000002-00", "mischung_art": "TM"}],
    ("awg_partner_aufwand", (("awg_id", "000001-00/00-001"),)): [
        {"awg_id": "000001-00/00-001", "partner_kennr": "000002-00", "m_aufwand": 0.15, "m_aufwand_einheit": "LH"}],
    ("kode", (("kode", "NW606"), ("sprache", "DE"))): [
        {"kode": "NW606", "kodeliste": 74, "kodetext": "Abstand zu Oberflächengewässern (Test)", "sprache": "DE",
         "sperre": "N"}],
    ("kode", (("kode", "TM"), ("sprache", "DE"))): [
        {"kode": "TM", "kodeliste": 82, "kodetext": "Tankmischung möglich (Test)", "sprache": "DE", "sperre": "N"}],
    ("kode", (("kode", "VM"), ("sprache", "DE"))): [
        {"kode": "VM", "kodeliste": 82, "kodetext": "Tankmischung vorgeschrieben (Test)", "sprache": "DE",
         "sperre": "N"}],
    # code texts as in the live API; the same code exists in several lists
    ("kode", (("kode", "LH"), ("sprache", "DE"))): [
        {"kode": "LH", "kodeliste": 4, "kodetext": "Hydrokultur", "sprache": "DE", "sperre": "J"},
        {"kode": "LH", "kodeliste": 25, "kodetext": "l/ha", "sprache": "DE", "sperre": "N"}],
    ("kode", (("kode", "KH"), ("sprache", "DE"))): [
        {"kode": "KH", "kodeliste": 25, "kodetext": "kg/ha", "sprache": "DE", "sperre": "N"},
        {"kode": "KH", "kodeliste": 3, "kodetext": "Kambodscha", "sprache": "DE", "sperre": "N"}],
    ("kode", (("kode", "GL"), ("sprache", "DE"))): [
        {"kode": "GL", "kodeliste": 22, "kodetext": "Emulgierbares Gel", "sprache": "DE", "sperre": "N"},
        {"kode": "GL", "kodeliste": 25, "kodetext": "g/l", "sprache": "DE", "sperre": "N"}],
    ("kode", (("kode", "FX"), ("sprache", "DE"))): [
        {"kode": "FX", "kodeliste": 4, "kodetext": "Freiland", "sprache": "DE", "sperre": "N"},
        {"kode": "FX", "kodeliste": 3, "kodetext": "Frankreich, europäischer Teil", "sprache": "DE", "sperre": "J"}],
    ("kode", (("kode", "D"), ("sprache", "DE"))): [
        {"kode": "D", "kodeliste": 21, "kodetext": "Dünger", "sprache": "DE", "sperre": "N"},
        {"kode": "D", "kodeliste": 29, "kodetext": "Tag(e)", "sprache": "DE", "sperre": "N"}],
}


def make_fake_get(fixture, calls=None):
    def fake_get(self, endpoint, **params):
        key = (endpoint, tuple(sorted((k, str(v)) for k, v in params.items())))
        if calls is not None:
            calls.append(key)
        return [dict(row) for row in fixture.get(key, [])]
    return fake_get
