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
        {"awg_id": "000001-00/00-001", "kennr": "000001-00", "anwendungsbereich": "F",
         "anwendungstechnik": "spritzen", "wirkungsbereich": "F", "kultur_erl": "Wurzelgemüse",
         "schadorg_erl": "Möhrenschwärze", "anwendungen_max_je_kultur": 2,
         "anwendungen_max_je_vegetation": 2, "aw_abstand_von": 7, "aw_abstand_bis": 14,
         "aw_abstand_einheit": "T"},
        {"awg_id": "000001-00/00-002", "kennr": "000001-00", "anwendungsbereich": "F",
         "kultur_erl": "Salat", "schadorg_erl": "Falscher Mehltau", "anwendungen_max_je_kultur": 1},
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
         "m_aufwand": 1.5, "m_aufwand_einheit": "l/ha", "w_aufwand_von": 200, "w_aufwand_bis": 600,
         "w_aufwand_einheit": "l/ha"}],
    ("awg_aufwand", (("awg_id", "000001-00/00-002"),)): [
        {"awg_id": "000001-00/00-002", "sortier_nr": 1, "m_aufwand": 1.0, "m_aufwand_einheit": "l/ha"}],
    ("awg_aufwand", (("awg_id", "000002-00/00-001"),)): [
        {"awg_id": "000002-00/00-001", "sortier_nr": 1, "m_aufwand": 0.2, "m_aufwand_einheit": "l/ha"}],
    ("awg_aufwand", (("awg_id", "000003-00/00-001"),)): [
        {"awg_id": "000003-00/00-001", "sortier_nr": 1, "m_aufwand": 2.0, "m_aufwand_einheit": "kg/ha"}],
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
    ("kultur_gruppe", (("kultur", "DAUCS"),)): [{"kultur": "DAUCS", "kultur_gruppe": "XWURZ"}],
    ("kultur_gruppe", (("kultur", "APUGD"),)): [{"kultur": "APUGD", "kultur_gruppe": "XWURZ"}],
    ("kultur_gruppe", (("kultur", "XWURZ"),)): [{"kultur": "XWURZ", "kultur_gruppe": "XGEMU"}],
    ("kode", (("kode", "DAUCS"), ("sprache", "DE"))): [
        {"kode": "DAUCS", "kodeliste": 948, "kodetext": "Möhre", "sprache": "DE"}],
    ("kode", (("kode", "XWURZ"), ("sprache", "DE"))): [
        {"kode": "XWURZ", "kodeliste": 948, "kodetext": "Wurzelgemüse (Test)", "sprache": "DE"}],
    # --- phase 2b: active substances, conditions of use, tank mixtures (fictitious)
    ("wirkstoff_gehalt", (("kennr", "000001-00"),)): [
        {"kennr": "000001-00", "wirknr": "0901", "wirkvar": "", "gehalt_rein": 250, "gehalt_einheit": "g/l"}],
    ("wirkstoff", (("wirknr", "0901"),)): [
        {"wirknr": "0901", "wirkstoffname": "Demostrobin", "wirkstoffname_en": "demostrobin",
         "genehmigt": "J", "kategorie": "Fungizid"}],
    ("auflagen", (("ebene", "000001-00"),)): [
        {"ebene": "000001-00", "auflage": "NW605", "auflagenr": 101, "abstand": 10, "redu_abstand": "J",
         "anwendbest": "J"},
        {"ebene": "000001-00", "auflage": "SF245-02", "auflagenr": 102, "anwendbest": "J"}],
    ("auflagen", (("ebene", "000001-00/00-001"),)): [
        {"ebene": "000001-00/00-001", "auflage": "NT102", "auflagenr": 103, "anwendbest": "J"},
        {"ebene": "000001-00/00-001", "auflage": "WH951", "auflagenr": 104, "kultur": "APUGD"}],
    ("auflage_redu", (("auflagenr", "101"),)): [
        {"auflagenr": 101, "kategorie": "50", "redu_abstand": "5"},
        {"auflagenr": 101, "kategorie": "75", "redu_abstand": "5"},
        {"auflagenr": 101, "kategorie": "90", "redu_abstand": "1"}],
    ("awg_partner", (("awg_id", "000001-00/00-001"),)): [
        {"awg_id": "000001-00/00-001", "partner_kennr": "000002-00", "mischung_art": "TM"}],
    ("awg_partner_aufwand", (("awg_id", "000001-00/00-001"),)): [
        {"awg_id": "000001-00/00-001", "partner_kennr": "000002-00", "m_aufwand": 0.15, "m_aufwand_einheit": "l/ha"}],
    ("awg_partner", (("awg_id", "000001-00/00-002"),)): [
        {"awg_id": "000001-00/00-002", "partner_kennr": "000003-00", "mischung_art": "VM"}],
    ("kode", (("kode", "NW605"), ("sprache", "DE"))): [
        {"kode": "NW605", "kodeliste": 3, "kodetext": "Abstand zu Oberflächengewässern (Test)", "sprache": "DE"}],
    ("kode", (("kode", "TM"), ("sprache", "DE"))): [
        {"kode": "TM", "kodeliste": 40, "kodetext": "Tankmischung möglich (Test)", "sprache": "DE"}],
    ("kode", (("kode", "VM"), ("sprache", "DE"))): [
        {"kode": "VM", "kodeliste": 40, "kodetext": "Tankmischung vorgeschrieben (Test)", "sprache": "DE"}],
}


def make_fake_get(fixture, calls=None):
    def fake_get(self, endpoint, **params):
        key = (endpoint, tuple(sorted((k, str(v)) for k, v in params.items())))
        if calls is not None:
            calls.append(key)
        return [dict(row) for row in fixture.get(key, [])]
    return fake_get
