"""Collecte via football-data.org (offre gratuite).
Produit exactement le même format de match que collector.py (API-Football),
pour que la rédaction, les contrôles et le site fonctionnent à l'identique."""
from datetime import timedelta

from .api_football import ApiError, QuotaExceeded
from .collector import local_kickoff

# Statuts football-data.org → codes internes (ceux de collector.STATUTS_BLOQUANTS)
STATUS = {
    "SCHEDULED": ("NS", "Programmé"), "TIMED": ("NS", "Programmé"),
    "IN_PLAY": ("LIVE", "En cours"), "PAUSED": ("LIVE", "Mi-temps"), "FINISHED": ("FT", "Terminé"),
    "POSTPONED": ("PST", "Reporté"), "CANCELLED": ("CANC", "Annulé"),
    "SUSPENDED": ("SUSP", "Suspendu"), "AWARDED": ("AWD", "Décision administrative"),
}
STAGES = {
    "LEAGUE_STAGE": "Phase de ligue", "GROUP_STAGE": "Phase de groupes", "PLAYOFFS": "Barrages",
    "LAST_32": "Seizièmes de finale", "LAST_16": "Huitièmes de finale", "QUARTER_FINALS": "Quarts de finale",
    "SEMI_FINALS": "Demi-finales", "FINAL": "Finale", "THIRD_PLACE": "Match pour la 3e place",
}


def round_label(match):
    stage, md = match.get("stage"), match.get("matchday")
    if stage in (None, "REGULAR_SEASON"):
        return f"{md}e journée" if md else None
    label = STAGES.get(stage, stage.replace("_", " ").capitalize())
    if md and stage in ("LEAGUE_STAGE", "GROUP_STAGE"):
        label += f", journée {md}"
    return label


def _base(f, tz, comp_cfg):
    code, label = STATUS.get(f.get("status"), (f.get("status") or "NS", f.get("status") or ""))
    venue = f.get("venue")
    return {
        "fixture_id": f["id"],
        "competition": {"id": comp_cfg["code"], "nom": comp_cfg.get("nom") or f["competition"]["name"],
                        "pays": (f.get("area") or {}).get("name"), "tour": round_label(f)},
        "saison": (f.get("season") or {}).get("startDate", "")[:4] or None,
        "coup_envoi_local": local_kickoff(f["utcDate"], tz).isoformat(),
        "fuseau": tz,
        "stade": {"nom": venue, "ville": None} if venue else None,
        "statut": {"code": code, "libelle": label},
        "domicile": {"id": f["homeTeam"]["id"], "nom": f["homeTeam"].get("shortName") or f["homeTeam"]["name"]},
        "exterieur": {"id": f["awayTeam"]["id"], "nom": f["awayTeam"].get("shortName") or f["awayTeam"]["name"]},
        "faits": {}, "sources": [], "manquant": [], "alertes": [],
    }


def fetch_day_fixtures(api, day, tz, competitions):
    """1 requête couvrant la veille au lendemain (UTC), puis filtrage sur la journée locale et les compétitions actives."""
    active = {c["code"]: c for c in competitions if c.get("actif", True) and c.get("code")}
    payload, src = api.get("/matches", dateFrom=(day - timedelta(days=1)).isoformat(), dateTo=(day + timedelta(days=1)).isoformat())
    log = {"competitions_verifiees": [c["nom"] for c in active.values()], "ignores_hors_date": 0}
    by_id = {}
    for f in payload.get("matches", []):
        code = (f.get("competition") or {}).get("code")
        if code not in active or not f.get("utcDate"):
            continue
        if local_kickoff(f["utcDate"], tz).date() != day:
            continue  # autre journée dans le fuseau choisi (normal : on interroge 3 jours UTC)
        m = _base(f, tz, active[code])
        m["sources"].append(dict(src, objet="programme du jour"))
        fid = m["fixture_id"]
        if fid in by_id:
            prev = by_id[fid]
            if (prev["coup_envoi_local"], prev["statut"]["code"]) != (m["coup_envoi_local"], m["statut"]["code"]):
                prev["alertes"].append("Données contradictoires dans la source pour l'horaire ou le statut : information à vérifier.")
            continue
        by_id[fid] = m
    return sorted(by_id.values(), key=lambda m: m["coup_envoi_local"]), log


def summarize_form(matches, team_id, n=5):
    """Bilan des n derniers matchs TERMINÉS (méthode : comptage simple V/N/D et buts)."""
    done = [x for x in matches if x.get("status") == "FINISHED"
            and (x.get("score") or {}).get("fullTime", {}).get("home") is not None]
    done = sorted(done, key=lambda x: x["utcDate"])[-n:]
    played = []
    for x in done:
        home = x["homeTeam"]["id"] == team_id
        ft = x["score"]["fullTime"]
        gf, ga = (ft["home"], ft["away"]) if home else (ft["away"], ft["home"])
        res = "V" if gf > ga else "D" if gf < ga else "N"
        opp = x["awayTeam"] if home else x["homeTeam"]
        played.append({"date": x["utcDate"][:10], "adversaire": opp.get("shortName") or opp.get("name"),
                       "lieu": "domicile" if home else "extérieur", "score": f"{gf}-{ga}", "resultat": res})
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


def enrich(api, matches, fetch_injuries=False):
    """Classement (1 requête par compétition) et forme (1 requête par équipe, réutilisée si l'équipe rejoue).
    Les absences ne sont pas fournies par l'offre gratuite."""
    from .collector import STATUTS_BLOQUANTS
    standings_cache, form_cache = {}, {}
    errors, quota_hit = [], False
    for m in matches:
        if m["statut"]["code"] in STATUTS_BLOQUANTS:
            continue
        code = m["competition"]["id"]
        if not quota_hit and code not in standings_cache:
            try:
                payload, src = api.get(f"/competitions/{code}/standings")
                rows = {}
                for block in payload.get("standings", []):
                    if block.get("type") != "TOTAL":
                        continue
                    for r in block.get("table", []):
                        rows[r["team"]["id"]] = {"rang": r.get("position"), "points": r.get("points"),
                                                 "joues": r.get("playedGames"), "diff_buts": r.get("goalDifference"),
                                                 "groupe": block.get("group")}
                standings_cache[code] = (rows, src)
            except QuotaExceeded as e:
                quota_hit = True; errors.append(str(e))
            except ApiError as e:
                standings_cache[code] = ({}, None)
                if "404" not in str(e):  # 404 = compétition à élimination directe sans classement : normal
                    errors.append(f"Classement {m['competition']['nom']} : {e}")
        rows, src = standings_cache.get(code, ({}, None))
        st = {side: rows.get(m[side]["id"]) for side in ("domicile", "exterieur")}
        if src and all(st.values()):
            m["faits"]["classement"] = st
            m["sources"].append(dict(src, objet="classement"))
        else:
            m["manquant"].append("classement")
        day = m["coup_envoi_local"][:10]
        form = {}
        for side in ("domicile", "exterieur"):
            tid = m[side]["id"]
            if tid not in form_cache:
                if quota_hit:
                    break
                try:
                    from datetime import date
                    d = date.fromisoformat(day)
                    payload, fsrc = api.get(f"/teams/{tid}/matches", status="FINISHED",
                                            dateFrom=(d - timedelta(days=75)).isoformat(), dateTo=(d - timedelta(days=1)).isoformat())
                    form_cache[tid] = (summarize_form(payload.get("matches", []), tid), fsrc)
                except QuotaExceeded as e:
                    quota_hit = True; errors.append(str(e)); break
                except ApiError as e:
                    form_cache[tid] = (None, None); errors.append(f"Forme {m[side]['nom']} : {e}")
            summary, fsrc = form_cache[tid]
            if summary:
                form[side] = summary
                m["sources"].append(dict(fsrc, objet=f"forme {m[side]['nom']}"))
        if quota_hit and not m["faits"].get("classement") and len(form) < 2:
            m["incomplet_quota"] = True
        if len(form) == 2:
            m["faits"]["forme"] = form
        else:
            m["manquant"].append("forme récente")
        m["manquant"].append("absences (non fournies par la source gratuite)")
    return errors, quota_hit
