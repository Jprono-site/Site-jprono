"""Point d'entrée de l'automatisation JPRONO.

  python3 -m automation.run --mode quotidien            # matchs du jour : collecte + rédaction
  python3 -m automation.run --mode maj                  # mise à jour avant les matchs (1 requête)
  options : --date AAAA-MM-JJ   --essai (n'écrit rien)

Écrit un rapport dans logs/ et, sur GitHub, un résumé lisible de l'exécution.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import settings as settings_mod
from . import collector, collector_fd
from .api_football import ApiError, ApiFootball, QuotaExceeded
from .checks import check
from .collector import STATUTS_BLOQUANTS
from .football_data import FootballData

PROVIDERS = {"api-football": collector, "football-data": collector_fd}
from .store import ArticleStore, data_hash, make_slug
from .writer import ClaudeWriter, TemplateWriter, WriterError

ROOT = Path(__file__).resolve().parent.parent


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def describe_changes(old, new):
    out = []
    if old["coup_envoi_local"] != new["coup_envoi_local"]:
        out.append(f"Horaire modifié : {old['coup_envoi_local'][11:16]} → {new['coup_envoi_local'][11:16]}")
    if old["statut"]["code"] != new["statut"]["code"]:
        out.append(f"Statut : {old['statut'].get('libelle') or old['statut']['code']} → {new['statut'].get('libelle') or new['statut']['code']}")
    if old.get("stade") != new.get("stade"):
        out.append("Stade mis à jour")
    for k, label in (("classement", "Classement"), ("forme", "Forme récente"), ("absences", "Absences")):
        if old["faits"].get(k) != new["faits"].get(k):
            out.append(f"{label} mis à jour")
    if new.get("alertes") and new.get("alertes") != old.get("alertes"):
        out.append("Incertitude signalée par la source")
    return out or ["Données actualisées"]


def write_article(m, writers, day, mode_auto):
    """Essaie chaque rédacteur dans l'ordre ; garde le premier texte qui passe les contrôles."""
    notes, last = [], None
    for w in writers:
        try:
            art = w.write(m)
        except WriterError as e:
            notes.append(f"{w.name} : {e}")
            continue
        problems = check(m, art, day, mode_auto)
        if not problems:
            return art, w.name, [], notes
        notes.append(f"{w.name} refusé : {'; '.join(problems)}")
        last = (art, w.name, problems)
    if last:
        return last[0], last[1], last[2], notes
    return None, None, ["Aucun rédacteur disponible."], notes


def process(matches, day, store, writers, mode_auto, report, dry_run=False):
    for m in matches:
        fid, label = m["fixture_id"], f"{m['domicile']['nom']} – {m['exterieur']['nom']} ({m['competition']['nom']})"
        report["matchs_trouves"].append(label)
        if m.get("alertes"):
            report["incertains"].append(label)
        existing = store.get(fid)
        now = _now()
        if m["statut"]["code"] in STATUTS_BLOQUANTS:
            etat = STATUTS_BLOQUANTS[m["statut"]["code"]]
            if existing and existing["statut"] == "publie" and existing["donnees"]["statut"]["code"] != m["statut"]["code"]:
                existing["bandeau"] = f"Match {etat} selon la source ({now[:16].replace('T', ' ')} UTC). L'analyse ci-dessous n'est plus d'actualité."
                existing["historique"].append({"date": now, "changements": [f"Match {etat}"]})
                existing["donnees"]["statut"] = m["statut"]; existing["mis_a_jour_le"] = now
                if not dry_run: store.save(existing)
                report["mis_a_jour"].append(f"{label} : match {etat}")
            else:
                report["ignores"].append(f"{label} : match {etat}, pas d'article")
            continue
        if m.get("incomplet_quota") and not existing:
            report["ignores"].append(f"{label} : données non récupérées (quota), nouvel essai au prochain passage")
            continue
        if existing and existing["statut"] == "publie":
            if existing["hash"] == data_hash(m):
                report["ignores"].append(f"{label} : inchangé")
                continue
            changes = describe_changes(existing["donnees"], m)
            if existing["donnees"]["coup_envoi_local"] != m["coup_envoi_local"]:
                existing["bandeau"] = (f"Horaire modifié : nouveau coup d'envoi à {m['coup_envoi_local'][11:16].replace(':', 'h')}. "
                                       "Le texte ci-dessous a été rédigé avant ce changement.")
            existing["historique"].append({"date": now, "changements": changes})
            existing["donnees"] = m; existing["hash"] = data_hash(m); existing["mis_a_jour_le"] = now
            if m.get("alertes"): existing["validation_requise"] = True
            if not dry_run: store.save(existing)
            report["mis_a_jour"].append(f"{label} : {', '.join(changes)}")
            continue
        art, writer_name, problems, notes = write_article(m, writers, day, mode_auto)
        record = {
            "fixture_id": fid, "slug": (existing or {}).get("slug") or make_slug(m),
            "statut": "refuse" if problems else "publie", "cree_le": (existing or {}).get("cree_le") or now, "mis_a_jour_le": now,
            "redacteur": writer_name, "donnees": m, "article": art, "hash": data_hash(m),
            "controles": problems, "notes_redaction": notes, "historique": (existing or {}).get("historique", []),
            "validation_requise": bool(m.get("alertes")),
        }
        if not dry_run: store.save(record)
        (report["refuses"] if problems else report["crees"]).append(label + (f" : {'; '.join(problems)}" if problems else ""))


def run(mode, day, cfg, api, writers, store, competitions, dry_run=False):
    src = PROVIDERS[cfg.provider]
    fetch_day_fixtures, enrich = src.fetch_day_fixtures, src.enrich
    report = {"debut": _now(), "mode": mode, "source": cfg.provider, "jour": day.isoformat(), "fuseau": cfg.tz, "publication": cfg.publish_mode,
              "competitions_verifiees": [], "matchs_trouves": [], "crees": [], "mis_a_jour": [], "ignores": [],
              "refuses": [], "incertains": [], "erreurs": [], "requetes_api": 0}
    if not cfg.enabled:
        report["ignores"].append("Automatisation suspendue (AUTOMATION_ENABLED=0).")
    else:
        try:
            matches, log = fetch_day_fixtures(api, day, cfg.tz, competitions)
            report["competitions_verifiees"] = log["competitions_verifiees"]
            if log["ignores_hors_date"]:
                report["ignores"].append(f"{log['ignores_hors_date']} match(s) hors de la journée dans le fuseau {cfg.tz}")
            if not matches:
                report["ignores"].append("Aucun match prévu aujourd'hui dans les compétitions suivies.")
            if mode == "maj":  # on réutilise les données déjà collectées, on n'enrichit que les nouveaux matchs
                fresh = []
                for m in matches:
                    old = store.get(m["fixture_id"])
                    if old and old["statut"] == "publie":
                        m["faits"], m["manquant"] = old["donnees"]["faits"], old["donnees"]["manquant"]
                        m["sources"] = [s for s in old["donnees"]["sources"] if s.get("objet") != "programme du jour"] + m["sources"]
                    else:
                        fresh.append(m)
                errs, _ = enrich(api, fresh, cfg.fetch_injuries)
            else:
                errs, _ = enrich(api, matches, cfg.fetch_injuries)
            report["erreurs"] += errs
            process(matches, day, store, writers, cfg.publish_mode == "automatique", report, dry_run)
        except QuotaExceeded as e:
            report["erreurs"].append(f"Quota atteint : {e}")
        except ApiError as e:
            report["erreurs"].append(f"Source de données indisponible : {e}. Aucun article créé ; les articles existants sont conservés.")
    report["requetes_api"] = getattr(api, "used", 0)
    report["fin"] = _now()
    report["publication_directe"] = (cfg.publish_mode == "automatique" and not report["incertains"]
                                     and not report["refuses"] and not report["erreurs"])
    return report


def summary_markdown(r):
    lines = [f"## JPRONO – exécution {r['mode']} du {r['jour']}", "",
             f"Début {r['debut']} · fin {r['fin']} · source {r['source']} · fuseau {r['fuseau']} · mode {r['publication']} · requêtes API : {r['requetes_api']}", ""]
    for key, title in (("crees", "Articles créés"), ("mis_a_jour", "Articles mis à jour"), ("refuses", "⚠ Articles refusés par les contrôles"), ("incertains", "⚠ Données incertaines (validation requise)"),
                       ("ignores", "Ignorés"), ("erreurs", "❌ Erreurs")):
        if r[key]:
            lines.append(f"### {title} ({len(r[key])})")
            lines += [f"- {x}" for x in r[key]] + [""]
    lines.append(f"Compétitions vérifiées : {', '.join(r['competitions_verifiees']) or 'aucune'}")
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description="Automatisation des aperçus de match JPRONO")
    p.add_argument("--mode", choices=("quotidien", "maj"), default="quotidien")
    p.add_argument("--date", help="AAAA-MM-JJ (défaut : aujourd'hui dans le fuseau choisi)")
    p.add_argument("--essai", action="store_true", help="n'écrit aucun article")
    a = p.parse_args(argv)
    try:
        cfg = settings_mod.load()
    except settings_mod.ConfigError as e:
        print(f"Configuration invalide : {e}", file=sys.stderr); return 2
    day = datetime.fromisoformat(a.date).date() if a.date else datetime.now(ZoneInfo(cfg.tz)).date()
    competitions = json.loads((ROOT / "config" / "competitions.json").read_text(encoding="utf-8"))["competitions"]
    writers = ([ClaudeWriter(cfg.anthropic_key, cfg.anthropic_model)] if cfg.anthropic_key else []) + [TemplateWriter()]
    api = (FootballData if cfg.provider == "football-data" else ApiFootball)(cfg.api_key, cfg.max_requests)
    r = run(a.mode, day, cfg, api, writers, ArticleStore(ROOT / "content" / "articles"), competitions, a.essai)
    logs = ROOT / "logs"; logs.mkdir(exist_ok=True)
    (logs / f"{r['jour']}-{a.mode}-{r['debut'][11:19].replace(':', '')}.json").write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    md = summary_markdown(r)
    print(md)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh: fh.write(md + "\n")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            fh.write(f"publication_directe={'oui' if r['publication_directe'] else 'non'}\n")
            fh.write(f"probleme={'oui' if (r['erreurs'] or r['refuses']) else 'non'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
