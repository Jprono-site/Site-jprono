"""Collecte des matchs du jour et des données utiles à l'analyse.
Chaque bloc de données garde sa source et son heure de récupération.
Rien n'est complété « à la main » : une donnée absente est listée dans 'manquant'."""
from datetime import datetime
from zoneinfo import ZoneInfo

from .api_football import ApiError, QuotaExceeded

# Statuts API-Football qui empêchent la tenue normale du match
STATUTS_BLOQUANTS = {
    "PST": "reporté", "CANC": "annulé", "ABD": "interrompu",
    "SUSP": "suspendu", "AWD": "décision administrative", "WO": "forfait",
}
STATUTS_A_VENIR = {"TBD", "NS"}


def local_kickoff(iso, tz):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(ZoneInfo(tz))


def summarize_form(fixtures, team_id):
    """Bilan des derniers matchs TERMINÉS d'une équipe (méthode : comptage simple V/N/D et buts)."""
    played = []
    for f in sorted(fixtures, key=lambda x: x["fixture"]["date"]):
        if f["fixture"]["status"]["short"] not in ("FT", "AET", "PEN"):
            continue
        home = f["teams"]["home"]["id"] == team_id
        gf, ga = (f["goals"]["home"], f["goals"]["away"]) if home else (f["goals"]["away"], f["goals"]["home"])
        if gf is None or ga is None:
            continue
        res = "V" if gf > ga else "D" if gf < ga else "N"
        opp = f["teams"]["away"]["name"] if home else f["teams"]["home"]["name"]
        played.append({"date": f["fixture"]["date"][:10], "adversaire": opp, "lieu": "domicile" if home else "extérieur",
                       "score": f"{gf}-{ga}", "resultat": res})
    if not played:
        return None
    return {
        "matchs": len(played),
        "victoires": sum(p["resultat"] == "V" for p in played),
        "nuls": sum(p["resultat"] == "N" for p in played),
        "defaites": sum(p["resultat"] == "D" for p in played),
        "buts_marques": sum(int(p["score"].split("-")[0]) for p in played),
        "buts_encaisses": sum(int(p["score"].split("-")[1]) for p in played),
        "sequence": "".join(p["resultat"] for p in played),
        "detail": played,
    }


def _base_match(f, tz):
    ko = local_kickoff(f["fixture"]["date"], tz)
    venue = f["fixture"].get("venue") or {}
    return {
        "fixture_id": f["fixture"]["id"],
        "competition": {"id": f["league"]["id"], "nom": f["league"]["name"], "pays": f["league"].get("country"),
                        "tour": f["league"].get("round")},
        "saison": f["league"].get("season"),
        "coup_envoi_local": ko.isoformat(),
        "fuseau": tz,
        "stade": {"nom": venue.get("name"), "ville": venue.get("city")} if venue.get("name") else None,
        "statut": {"code": f["fixture"]["status"]["short"], "libelle": f["fixture"]["status"].get("long")},
        "domicile": {"id": f["teams"]["home"]["id"], "nom": f["teams"]["home"]["name"]},
        "exterieur": {"id": f["teams"]["away"]["id"], "nom": f["teams"]["away"]["name"]},
        "faits": {}, "sources": [], "manquant": [], "alertes": [],
    }


def fetch_day_fixtures(api, day, tz, competitions):
    """1 seule requête pour toute la journée, filtrée sur les compétitions actives.
    Retourne (matchs de base, journal)."""
    active = {c["id"]: c for c in competitions if c.get("actif", True)}
    resp, src = api.get("/fixtures", date=day.isoformat(), timezone=tz)
    log = {"competitions_verifiees": [c["nom"] for c in active.values()], "ignores_hors_date": 0}
    by_id = {}
    for f in resp:
        if f["league"]["id"] not in active:
            continue
        m = _base_match(f, tz)
        m["competition"]["nom"] = active[f["league"]["id"]].get("nom") or m["competition"]["nom"]
        if local_kickoff(f["fixture"]["date"], tz).date() != day:
            log["ignores_hors_date"] += 1  # incohérence de fuseau : on n'affiche pas un match d'un autre jour
            continue
        m["sources"].append(dict(src, objet="programme du jour"))
        fid = m["fixture_id"]
        if fid in by_id:  # même match renvoyé deux fois
            prev = by_id[fid]
            if (prev["coup_envoi_local"], prev["statut"]["code"]) != (m["coup_envoi_local"], m["statut"]["code"]):
                prev["alertes"].append("Données contradictoires dans la source pour l'horaire ou le statut : information à vérifier.")
            continue
        by_id[fid] = m
    return list(by_id.values()), log


def enrich(api, matches, fetch_injuries=False):
    """Ajoute classement, forme et absences. S'arrête proprement si le quota est atteint."""
    standings_cache = {}
    errors = []
    quota_hit = False
    for m in matches:
        if m["statut"]["code"] in STATUTS_BLOQUANTS:
            continue
        # Classement (1 requête par compétition)
        key = (m["competition"]["id"], m["saison"])
        if not quota_hit and key not in standings_cache:
            try:
                resp, src = api.get("/standings", league=key[0], season=key[1])
                rows = {}
                for lg in resp:
                    for group in lg.get("league", {}).get("standings", []):
                        for r in group:
                            rows[r["team"]["id"]] = {"rang": r.get("rank"), "points": r.get("points"),
                                                     "joues": r.get("all", {}).get("played"),
                                                     "diff_buts": r.get("goalsDiff"), "groupe": r.get("group")}
                standings_cache[key] = (rows, src)
            except QuotaExceeded as e:
                quota_hit = True; errors.append(str(e))
            except ApiError as e:
                standings_cache[key] = ({}, None); errors.append(f"Classement {m['competition']['nom']} : {e}")
        rows, src = standings_cache.get(key, ({}, None))
        st = {side: rows.get(m[side]["id"]) for side in ("domicile", "exterieur")}
        if src and all(st.values()):
            m["faits"]["classement"] = st
            m["sources"].append(dict(src, objet="classement"))
        else:
            m["manquant"].append("classement")
        # Forme récente (1 requête par équipe)
        form = {}
        for side in ("domicile", "exterieur"):
            if quota_hit:
                break
            try:
                resp, fsrc = api.get("/fixtures", team=m[side]["id"], last=5)
                summary = summarize_form(resp, m[side]["id"])
                if summary:
                    form[side] = summary
                    m["sources"].append(dict(fsrc, objet=f"forme {m[side]['nom']}"))
            except QuotaExceeded as e:
                quota_hit = True; errors.append(str(e))
            except ApiError as e:
                errors.append(f"Forme {m[side]['nom']} : {e}")
        if quota_hit and not m["faits"].get("classement") and len(form) < 2:
            m["incomplet_quota"] = True  # données non récupérées faute de quota : on réessaiera au prochain passage
        if len(form) == 2:
            m["faits"]["forme"] = form
        else:
            m["manquant"].append("forme récente")
        # Absences (facultatif, 1 requête par match)
        if fetch_injuries and not quota_hit:
            try:
                resp, isrc = api.get("/injuries", fixture=m["fixture_id"])
                m["faits"]["absences"] = [{"equipe": i["team"]["name"], "joueur": i["player"]["name"],
                                           "motif": i["player"].get("reason"), "type": i["player"].get("type")} for i in resp]
                m["sources"].append(dict(isrc, objet="absences"))
            except QuotaExceeded as e:
                quota_hit = True; errors.append(str(e)); m["manquant"].append("absences")
            except ApiError as e:
                errors.append(f"Absences {m['fixture_id']} : {e}"); m["manquant"].append("absences")
        elif not fetch_injuries:
            m["manquant"].append("absences (non récupérées)")
    return errors, quota_hit
