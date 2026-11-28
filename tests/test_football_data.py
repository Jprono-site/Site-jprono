"""Tests de la source gratuite football-data.org — données simulées, aucun appel réseau."""
import io
import json
import tempfile
import unittest
import urllib.error
from datetime import date

from automation.api_football import ApiError, QuotaExceeded
from automation.collector_fd import round_label, summarize_form
from automation.football_data import FootballData
from automation.run import run
from automation.settings import Settings
from automation.store import ArticleStore
from automation.writer import TemplateWriter

DAY = date(2026, 11, 28)
COMPS = [{"code": "PL", "nom": "Premier League", "actif": True}, {"code": "CL", "nom": "Ligue des champions", "actif": True},
         {"code": "FL1", "nom": "Ligue 1", "actif": False}, {"code": None, "id": 3, "nom": "Ligue Europa", "actif": True}]
RANGE = "/matches?dateFrom=2026-11-27&dateTo=2026-11-29"


def match(mid, home, away, utc="2026-11-28T15:00:00Z", comp="PL", status="TIMED", hid=None, aid=None, score=(None, None), md=13, stage="REGULAR_SEASON"):
    return {"id": mid, "utcDate": utc, "status": status, "matchday": md, "stage": stage, "venue": None,
            "competition": {"code": comp, "name": {"PL": "Premier League", "CL": "UEFA Champions League", "FL1": "Ligue 1"}[comp]},
            "season": {"startDate": "2026-08-15"}, "area": {"name": "England"},
            "homeTeam": {"id": hid or mid * 10 + 1, "name": home + " FC", "shortName": home},
            "awayTeam": {"id": aid or mid * 10 + 2, "name": away + " FC", "shortName": away},
            "score": {"fullTime": {"home": score[0], "away": score[1]}}}


def history(team_id, results):
    # volontairement dans le désordre : le programme doit trier par date
    out = [match(9000 + i, "Équipe", "Adv", utc=f"2026-11-{10 + i:02d}T15:00:00Z", status="FINISHED", hid=team_id, aid=999, score=r)
           for i, r in enumerate(results)]
    return {"matches": list(reversed(out))}


def table(*rows, typ="TOTAL"):
    return {"standings": [{"type": typ, "group": None, "table": [
        {"position": p, "team": {"id": t}, "playedGames": 12, "points": pts, "goalDifference": gd} for t, p, pts, gd in rows]},
        {"type": "HOME", "group": None, "table": []}]}


class FakeApi:
    def __init__(self, routes, max_requests=80):
        self.routes, self.used, self.calls, self.max_requests = routes, 0, [], max_requests

    def get(self, path, **params):
        if self.used >= self.max_requests:
            raise QuotaExceeded("plafond")
        self.used += 1
        key = path + ("?" + "&".join(f"{k}={v}" for k, v in params.items()) if params else "")
        self.calls.append(key)
        val = self.routes.get(key, {"matches": []} if "/teams/" in path else ApiError("HTTP 404"))
        if isinstance(val, Exception):
            raise val
        return val, {"source": "football-data.org", "endpoint": key, "recupere_le": "2026-11-28T06:00:00+00:00"}


def routes_for(matches, cl_standings=False):
    r = {RANGE: {"matches": matches}}
    for m in matches:
        for t in (m["homeTeam"]["id"], m["awayTeam"]["id"]):
            r[f"/teams/{t}/matches?status=FINISHED&dateFrom=2026-09-14&dateTo=2026-11-27"] = history(
                t, [(2, 0), (1, 1), (3, 1), (2, 2), (1, 0), (0, 3)])
    r["/competitions/PL/standings"] = table(*[(m["homeTeam"]["id"], 2, 28, 15) for m in matches] +
                                            [(m["awayTeam"]["id"], 11, 16, -2) for m in matches])
    if cl_standings:
        r["/competitions/CL/standings"] = r["/competitions/PL/standings"]
    return r


def cfg(**kw):
    base = dict(api_key="x", provider="football-data", anthropic_key="", anthropic_model="m", tz="Africa/Ouagadougou",
                publish_mode="validation", max_requests=80, fetch_injuries=False, enabled=True)
    base.update(kw)
    return Settings(**base)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.store = ArticleStore(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def go(self, routes, mode="quotidien", c=None, api=None):
        return run(mode, DAY, c or cfg(), api or FakeApi(routes), [TemplateWriter()], self.store, COMPS)


class TestFootballDataScenarios(Base):
    def test_article_complet(self):
        r = self.go(routes_for([match(1, "Arsenal", "Chelsea")]))
        self.assertEqual(len(r["crees"]), 1, r)
        rec = self.store.get(1)
        d = rec["donnees"]
        self.assertEqual(rec["statut"], "publie")
        self.assertEqual(d["competition"]["nom"], "Premier League")
        self.assertEqual(d["competition"]["tour"], "13e journée")
        self.assertEqual(d["faits"]["classement"]["domicile"]["rang"], 2)
        self.assertEqual(d["faits"]["forme"]["domicile"]["matchs"], 5)  # les 5 derniers seulement
        self.assertEqual(d["faits"]["forme"]["domicile"]["sequence"], "NVNVD")  # ordre chronologique
        self.assertTrue(all(s["source"] == "football-data.org" for s in d["sources"]))
        self.assertIn("absences (non fournies par la source gratuite)", d["manquant"])

    def test_journee_sans_match(self):
        r = self.go({RANGE: {"matches": []}})
        self.assertEqual(r["crees"], []); self.assertEqual(r["erreurs"], [])

    def test_competition_inactive_et_hors_offre(self):
        r = self.go(routes_for([match(2, "PSG", "Lyon", comp="FL1")]))
        self.assertEqual(r["matchs_trouves"], [])
        self.assertNotIn("Ligue Europa", r["competitions_verifiees"])
        self.assertIn("Premier League", r["competitions_verifiees"])

    def test_match_reporte(self):
        r = self.go(routes_for([match(3, "Leeds", "Hull", status="POSTPONED")]))
        self.assertEqual(r["crees"], []); self.assertIsNone(self.store.get(3))

    def test_coupe_sans_classement_n_est_pas_une_erreur(self):
        r = self.go(routes_for([match(4, "Bayern", "Celtic", comp="CL", stage="LEAGUE_STAGE", md=6)]))
        rec = self.store.get(4)
        self.assertEqual(r["erreurs"], [])
        self.assertIn("classement", rec["donnees"]["manquant"])
        self.assertEqual(rec["donnees"]["competition"]["tour"], "Phase de ligue, journée 6")
        self.assertEqual(rec["statut"], "publie")

    def test_fuseau_filtre_la_journee_locale(self):
        ms = [match(5, "A", "B", utc="2026-11-27T23:30:00Z"),   # veille à Ouagadougou
              match(6, "C", "D", utc="2026-11-28T23:30:00Z"),   # bien le 28
              match(7, "E", "F", utc="2026-11-29T00:30:00Z")]   # lendemain
        r = self.go(routes_for(ms))
        self.assertEqual([x.split(" (")[0] for x in r["matchs_trouves"]], ["C – D"])

    def test_forme_mise_en_cache(self):
        ms = [match(8, "Arsenal", "Chelsea", hid=1, aid=2)]
        api = FakeApi(routes_for(ms))
        self.go(None, api=api)
        self.assertEqual(api.used, 4)  # programme + classement + 2 équipes

    def test_relance_et_mise_a_jour(self):
        routes = routes_for([match(1, "Arsenal", "Chelsea")])
        self.go(routes)
        r = self.go(routes)
        self.assertEqual(r["crees"], [])
        routes2 = routes_for([match(1, "Arsenal", "Chelsea", utc="2026-11-28T17:30:00Z")])
        api = FakeApi(routes2)
        r = self.go(None, mode="maj", api=api)
        self.assertEqual(api.used, 1)
        self.assertIn("17h30", self.store.get(1)["bandeau"])

    def test_panne_api(self):
        r = self.go({RANGE: ApiError("API indisponible (HTTP 503).")})
        self.assertTrue(r["erreurs"]); self.assertEqual(self.store.all(), [])

    def test_controles_appliques(self):
        self.go(routes_for([match(1, "Arsenal", "Chelsea")]))
        from automation.checks import check
        rec = self.store.get(1)
        self.assertEqual(check(rec["donnees"], rec["article"], DAY), [])


class TestHelpers(unittest.TestCase):
    def test_round_label(self):
        self.assertEqual(round_label({"stage": "LAST_16", "matchday": None}), "Huitièmes de finale")
        self.assertIsNone(round_label({"stage": "REGULAR_SEASON", "matchday": None}))

    def test_summarize_form_ignore_non_termines(self):
        ms = history(1, [(1, 0)])["matches"] + [match(50, "X", "Y", status="TIMED", hid=1)]
        self.assertEqual(summarize_form(ms, 1)["matchs"], 1)
        self.assertIsNone(summarize_form([], 1))


class FakeResp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): pass


class Clock:
    def __init__(self): self.t = 0.0; self.sleeps = []
    def sleep(self, s): self.sleeps.append(round(s, 2)); self.t += s
    def now(self): return self.t


class TestClient(unittest.TestCase):
    def test_limite_10_par_minute(self):
        c = Clock()
        api = FootballData("SECRET", sleep=c.sleep, clock=c.now, opener=lambda r, timeout: FakeResp(b'{"matches": []}'))
        for _ in range(3):
            api.get("/matches")
        self.assertEqual(c.sleeps, [6.5, 6.5])  # une requête toutes les 6,5 s maximum

    def test_429_attend_le_delai_puis_reessaie(self):
        c = Clock(); calls = []
        def opener(req, timeout):
            calls.append(req.full_url)
            if len(calls) == 1:
                raise urllib.error.HTTPError(req.full_url, 429, "x", {"X-RequestCounter-Reset": "12"}, None)
            return FakeResp(b'{"matches": [1]}')
        api = FootballData("SECRET", sleep=c.sleep, clock=c.now, opener=opener)
        payload, src = api.get("/matches", dateFrom="2026-11-27")
        self.assertEqual(payload, {"matches": [1]})
        self.assertIn(12, c.sleeps)
        self.assertNotIn("SECRET", calls[0])
        self.assertEqual(src["source"], "football-data.org")

    def test_403_hors_offre(self):
        def opener(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 403, "x", {}, None)
        api = FootballData("k", sleep=lambda s: None, opener=opener)
        with self.assertRaises(ApiError) as e:
            api.get("/competitions/EL/standings")
        self.assertIn("hors de l'offre gratuite", str(e.exception))

    def test_reessais_limites(self):
        calls = []
        def opener(req, timeout):
            calls.append(1); raise urllib.error.HTTPError(req.full_url, 502, "x", {}, None)
        api = FootballData("k", sleep=lambda s: None, opener=opener)
        with self.assertRaises(ApiError):
            api.get("/matches")
        self.assertEqual(len(calls), 3)

    def test_plafond_local(self):
        api = FootballData("k", max_requests=1, sleep=lambda s: None, opener=lambda r, timeout: FakeResp(b"{}"))
        api.get("/matches")
        with self.assertRaises(QuotaExceeded):
            api.get("/matches")


if __name__ == "__main__":
    unittest.main()
