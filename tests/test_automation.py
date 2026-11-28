"""Tests de l'automatisation JPRONO — données simulées, aucun appel réseau.
Lancer : python3 -m unittest discover -s tests -v"""
import io
import json
import tempfile
import unittest
import urllib.error
from datetime import date

from automation.api_football import ApiError, ApiFootball, QuotaExceeded
from automation.checks import check
from automation.run import run
from automation.settings import ConfigError, Settings, load
from automation.store import ArticleStore
from automation.writer import ClaudeWriter, TemplateWriter, WriterError

DAY = date(2026, 11, 28)
COMPS = [{"id": 39, "nom": "Premier League", "actif": True}, {"id": 2, "nom": "Ligue des champions", "actif": True},
         {"id": 61, "nom": "Ligue 1", "actif": False}]


def fixture(fid, home, away, iso="2026-11-28T15:00:00+00:00", league=39, status="NS", hid=None, aid=None, goals=(None, None)):
    return {"fixture": {"id": fid, "date": iso, "status": {"short": status, "long": {"NS": "Not Started", "PST": "Match Postponed",
                                                                                     "CANC": "Match Cancelled", "FT": "Match Finished"}.get(status, status)},
                        "venue": {"name": "Stade Test", "city": "Ville"}},
            "league": {"id": league, "name": {39: "Premier League", 2: "UEFA Champions League", 61: "Ligue 1"}[league],
                       "country": "England", "round": "Regular Season - 13", "season": 2026},
            "teams": {"home": {"id": hid or fid * 10 + 1, "name": home}, "away": {"id": aid or fid * 10 + 2, "name": away}},
            "goals": {"home": goals[0], "away": goals[1]}}


def last5(team_id, results):
    out = []
    for i, (gf, ga) in enumerate(results):
        out.append(fixture(9000 + i, "Équipe", "Adversaire", iso=f"2026-11-{10 + i:02d}T15:00:00+00:00", status="FT",
                           hid=team_id, aid=999, goals=(gf, ga)))
    return out


def standings(*rows):
    return [{"league": {"standings": [[{"rank": r, "team": {"id": tid}, "points": pts, "goalsDiff": gd, "all": {"played": 12}}
                                       for tid, r, pts, gd in rows]]}}]


class FakeApi:
    """Rejoue des réponses prédéfinies. Une valeur Exception est levée."""
    def __init__(self, routes, max_requests=80):
        self.routes, self.used, self.calls, self.max_requests = routes, 0, [], max_requests

    def get(self, path, **params):
        if self.used >= self.max_requests:
            raise QuotaExceeded("plafond")
        self.used += 1
        key = path + "?" + "&".join(f"{k}={v}" for k, v in sorted(params.items()))
        self.calls.append(key)
        val = self.routes.get(key, [])
        if isinstance(val, Exception):
            raise val
        return val, {"source": "API-Football", "endpoint": key, "recupere_le": "2026-11-28T06:00:00+00:00"}


def full_routes(fixtures):
    r = {"/fixtures?date=2026-11-28&timezone=Africa/Ouagadougou": fixtures}
    for f in fixtures:
        h, a = f["teams"]["home"]["id"], f["teams"]["away"]["id"]
        r[f"/fixtures?last=5&team={h}"] = last5(h, [(2, 0), (1, 1), (3, 1), (2, 2), (1, 0)])
        r[f"/fixtures?last=5&team={a}"] = last5(a, [(0, 1), (1, 1), (0, 2), (1, 0), (0, 0)])
        r[f"/standings?league={f['league']['id']}&season=2026"] = standings((h, 2, 28, 15), (a, 11, 16, -2))
    return r


def cfg(**kw):
    base = dict(api_key="x", provider="api-football", anthropic_key="", anthropic_model="m", tz="Africa/Ouagadougou", publish_mode="validation",
                max_requests=80, fetch_injuries=False, enabled=True)
    base.update(kw)
    return Settings(**base)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ArticleStore(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def go(self, routes, mode="quotidien", c=None, writers=None, day=DAY):
        return run(mode, day, c or cfg(), FakeApi(routes), writers or [TemplateWriter()], self.store, COMPS)


class TestScenarios(Base):
    def test_journee_sans_match(self):
        r = self.go({"/fixtures?date=2026-11-28&timezone=Africa/Ouagadougou": []})
        self.assertEqual(r["crees"], [])
        self.assertIn("Aucun match prévu aujourd'hui dans les compétitions suivies.", r["ignores"])
        self.assertEqual(r["erreurs"], [])

    def test_article_cree_et_controle(self):
        r = self.go(full_routes([fixture(1, "Arsenal", "Chelsea")]))
        self.assertEqual(len(r["crees"]), 1, r)
        rec = self.store.get(1)
        self.assertEqual(rec["statut"], "publie")
        self.assertIn("Arsenal", rec["article"]["titre"])
        self.assertEqual(rec["donnees"]["competition"]["nom"], "Premier League")  # nom issu de la configuration
        self.assertTrue(all(s["recupere_le"] for s in rec["donnees"]["sources"]))
        self.assertIn("absences (non récupérées)", rec["donnees"]["manquant"])

    def test_competition_inactive_ignoree(self):
        r = self.go(full_routes([fixture(1, "PSG", "Lyon", league=61)]))
        self.assertEqual(r["matchs_trouves"], [])

    def test_match_reporte_ou_annule_sans_article(self):
        for st in ("PST", "CANC"):
            with self.subTest(st=st):
                r = self.go(full_routes([fixture(5, "Milan", "Inter", league=2, status=st)]))
                self.assertEqual(r["crees"], [])
                self.assertIsNone(self.store.get(5))
                self.assertTrue(any("pas d'article" in x for x in r["ignores"]))

    def test_match_publie_puis_reporte_affiche_un_bandeau(self):
        self.go(full_routes([fixture(6, "Leeds", "Hull")]))
        r = self.go(full_routes([fixture(6, "Leeds", "Hull", status="PST")]), mode="maj")
        rec = self.store.get(6)
        self.assertIn("reporté", rec["bandeau"])
        self.assertEqual(rec["historique"][-1]["changements"], ["Match reporté"])
        self.assertEqual(len(r["mis_a_jour"]), 1)

    def test_donnees_manquantes(self):
        routes = {"/fixtures?date=2026-11-28&timezone=Africa/Ouagadougou": [fixture(7, "Bayern", "Celtic", league=2)]}
        r = self.go(routes)  # ni classement ni forme disponibles
        rec = self.store.get(7)
        self.assertEqual(rec["statut"], "publie")
        self.assertIn("classement", rec["donnees"]["manquant"])
        self.assertIn("forme récente", rec["donnees"]["manquant"])
        self.assertTrue(any("non disponible" in x for x in rec["article"]["limites"]))

    def test_donnees_contradictoires(self):
        f1 = fixture(8, "Ajax", "Porto", league=2)
        f2 = fixture(8, "Ajax", "Porto", league=2, iso="2026-11-28T18:00:00+00:00")
        r = self.go(full_routes([f1, f2]), c=cfg(publish_mode="automatique"))
        rec = self.store.get(8)
        self.assertTrue(rec["donnees"]["alertes"])
        self.assertEqual(r["matchs_trouves"].count("Ajax – Porto (Ligue des champions)"), 1)  # pas de doublon
        self.assertFalse(r["publication_directe"])  # validation humaine exigée

    def test_echec_api(self):
        routes = {"/fixtures?date=2026-11-28&timezone=Africa/Ouagadougou": ApiError("API indisponible (HTTP 503).")}
        r = self.go(routes)
        self.assertTrue(r["erreurs"])
        self.assertEqual(self.store.all(), [])
        self.assertFalse(r["publication_directe"])

    def test_quota_atteint_en_cours(self):
        fx = [fixture(i, f"A{i}", f"B{i}") for i in range(1, 4)]
        api = FakeApi(full_routes(fx), max_requests=3)
        r = run("quotidien", DAY, cfg(), api, [TemplateWriter()], self.store, COMPS)
        self.assertTrue(any("plafond" in e for e in r["erreurs"]))
        self.assertLessEqual(api.used, 3)
        # Avec 3 requêtes : programme + classement + 1 forme → aucun match complet ; rien n'est publié à moitié vide
        self.assertTrue(any("nouvel essai" in x for x in r["ignores"]))
        created = len(self.store.all())
        # Au passage suivant (quota renouvelé), les matchs manquants sont traités
        run("maj", DAY, cfg(), FakeApi(full_routes(fx)), [TemplateWriter()], self.store, COMPS)
        self.assertEqual(len(self.store.all()), 3)
        self.assertLess(created, 3)

    def test_relance_idempotente(self):
        routes = full_routes([fixture(1, "Arsenal", "Chelsea"), fixture(2, "Liverpool", "Everton")])
        self.go(routes)
        before = json.dumps(self.store.all(), sort_keys=True)
        r = self.go(routes)
        self.assertEqual(r["crees"], [])
        self.assertEqual(len(r["ignores"]), 2)
        self.assertEqual(json.dumps(self.store.all(), sort_keys=True), before)

    def test_article_deja_publie_mis_a_jour_avec_trace(self):
        self.go(full_routes([fixture(1, "Arsenal", "Chelsea")]))
        texte = self.store.get(1)["article"]
        r = self.go(full_routes([fixture(1, "Arsenal", "Chelsea", iso="2026-11-28T17:30:00+00:00")]), mode="maj")
        rec = self.store.get(1)
        self.assertEqual(rec["article"], texte)  # le texte publié n'est pas remplacé silencieusement
        self.assertIn("Horaire modifié : 15:00 → 17:30", rec["historique"][-1]["changements"])
        self.assertIn("17h30", rec["bandeau"])  # le lecteur est prévenu que le texte date d'avant le changement
        self.assertEqual(len(r["mis_a_jour"]), 1)

    def test_mode_maj_economise_les_requetes(self):
        routes = full_routes([fixture(1, "Arsenal", "Chelsea")])
        self.go(routes)
        api = FakeApi(routes)
        run("maj", DAY, cfg(), api, [TemplateWriter()], self.store, COMPS)
        self.assertEqual(api.used, 1)

    def test_suspension(self):
        r = self.go(full_routes([fixture(1, "Arsenal", "Chelsea")]), c=cfg(enabled=False))
        self.assertEqual(self.store.all(), [])
        self.assertIn("suspendue", r["ignores"][0])


class TestFuseau(Base):
    def test_changement_de_date_selon_fuseau(self):
        late = fixture(3, "Real", "Barça", iso="2026-11-28T23:30:00+00:00")
        # Ouagadougou (GMT) : le match est bien le 28
        self.assertEqual(len(self.go(full_routes([late]))["crees"]), 1)

    def test_match_du_lendemain_exclu(self):
        late = fixture(4, "Real", "Barça", iso="2026-11-28T23:30:00+00:00")
        routes = full_routes([late])
        routes["/fixtures?date=2026-11-28&timezone=Africa/Douala"] = routes.pop("/fixtures?date=2026-11-28&timezone=Africa/Ouagadougou")
        r = self.go(routes, c=cfg(tz="Africa/Douala"))  # UTC+1 : 00h30 le 29
        self.assertEqual(r["crees"], [])
        self.assertTrue(any("hors de la journée" in x for x in r["ignores"]))
        self.assertIsNone(self.store.get(4))


class BadWriter:
    name = "claude"
    def __init__(self, override): self.override = override
    def write(self, m):
        a = TemplateWriter().write(m); a.update(self.override); return a


class TestControles(Base):
    def test_chiffre_invente_refuse_puis_secours(self):
        r = self.go(full_routes([fixture(1, "Arsenal", "Chelsea")]),
                    writers=[BadWriter({"avis_jprono": "Arsenal gagne 3-0 avec 87 % de chances."}), TemplateWriter()])
        rec = self.store.get(1)
        self.assertEqual(rec["statut"], "publie")
        self.assertEqual(rec["redacteur"], "modele")
        self.assertTrue(any("87" in n for n in rec["notes_redaction"]))

    def test_publication_refusee_si_controles_echouent(self):
        r = self.go(full_routes([fixture(1, "Arsenal", "Chelsea")]),
                    writers=[BadWriter({"conclusion": "Victoire garantie, misez gros !", "facteurs": []})])
        rec = self.store.get(1)
        self.assertEqual(rec["statut"], "refuse")
        self.assertTrue(any("garanti" in p for p in rec["controles"]))
        self.assertTrue(any("Champ vide" in p for p in rec["controles"]))
        self.assertEqual(len(r["refuses"]), 1)
        self.assertFalse(r["publication_directe"])

    def test_titre_sans_les_equipes(self):
        m = {"fixture_id": 1, "statut": {"code": "NS"}, "coup_envoi_local": "2026-11-28T15:00:00+00:00",
             "domicile": {"nom": "Arsenal"}, "exterieur": {"nom": "Chelsea"}, "faits": {}, "alertes": [],
             "sources": [{"objet": "programme du jour"}], "competition": {}}
        art = {k: "Texte" for k in ("titre", "chapeau", "contexte", "avis_jprono", "conclusion")}
        art.update(points_cles=["a"], facteurs=["b"], limites=["c"])
        self.assertIn("Le titre ne cite pas les deux équipes.", check(m, art, DAY))

    def test_lien_interdit(self):
        m = {"fixture_id": 1, "statut": {"code": "NS"}, "coup_envoi_local": "2026-11-28T15:00:00+00:00",
             "domicile": {"nom": "A"}, "exterieur": {"nom": "B"}, "faits": {}, "alertes": [],
             "sources": [{"objet": "programme du jour"}], "competition": {}}
        art = {"titre": "A – B", "chapeau": "Voir https://exemple.com", "contexte": "x", "avis_jprono": "x", "conclusion": "x",
               "points_cles": ["x"], "facteurs": ["x"], "limites": ["x"]}
        self.assertTrue(any("https" in p for p in check(m, art, DAY)))


class FakeResp(io.BytesIO):
    headers = {"x-ratelimit-requests-remaining": "42"}
    def __enter__(self): return self
    def __exit__(self, *a): pass


class TestClients(unittest.TestCase):
    def test_reessais_limites_puis_erreur(self):
        calls, sleeps = [], []
        def opener(req, timeout):
            calls.append(req); raise urllib.error.HTTPError(req.full_url, 503, "x", {}, None)
        api = ApiFootball("SECRET", retries=3, sleep=sleeps.append, opener=opener)
        with self.assertRaises(ApiError):
            api.get("/fixtures", date="2026-11-28")
        self.assertEqual(len(calls), 3)
        self.assertEqual(sleeps, [2, 4])
        self.assertNotIn("SECRET", calls[0].full_url)  # la clé n'est jamais dans l'URL

    def test_quota_fournisseur(self):
        api = ApiFootball("k", opener=lambda r, timeout: FakeResp(json.dumps({"errors": {"requests": "limit reached"}, "response": []}).encode()))
        with self.assertRaises(QuotaExceeded):
            api.get("/fixtures")

    def test_reponse_ok_et_quota_restant(self):
        api = ApiFootball("k", opener=lambda r, timeout: FakeResp(json.dumps({"errors": [], "response": [1]}).encode()))
        resp, src = api.get("/status")
        self.assertEqual(resp, [1]); self.assertEqual(api.remaining_day, 42); self.assertEqual(src["source"], "API-Football")

    def test_claude_reponse_non_conforme(self):
        w = ClaudeWriter("k", "m", opener=lambda r, timeout: FakeResp(json.dumps({"content": [{"type": "text", "text": "pas du json"}]}).encode()))
        with self.assertRaises(WriterError):
            w.write({k: None for k in ("competition",)})

    def test_claude_json_dans_bloc_code(self):
        payload = {"content": [{"type": "text", "text": "```json\n{\"titre\": \"A – B\"}\n```"}]}
        w = ClaudeWriter("k", "m", opener=lambda r, timeout: FakeResp(json.dumps(payload).encode()))
        self.assertEqual(w.write({})["titre"], "A – B")

    def test_settings(self):
        with self.assertRaises(ConfigError):
            load({}, require_api=True)
        with self.assertRaises(ConfigError):
            load({"FOOTBALL_DATA_KEY": "k", "PUBLISH_MODE": "n'importe"})
        with self.assertRaises(ConfigError):
            load({"API_FOOTBALL_KEY": "k"})  # la source par défaut (gratuite) exige FOOTBALL_DATA_KEY
        s = load({"FOOTBALL_DATA_KEY": "secret-123"})
        self.assertEqual(s.provider, "football-data")
        self.assertEqual(s.publish_mode, "validation")  # validation par défaut
        self.assertNotIn("secret-123", repr(s))


if __name__ == "__main__":
    unittest.main()
