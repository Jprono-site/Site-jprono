"""Contrôles avant publication. Une liste vide = publication autorisée."""
import json
import re
from datetime import date

from .collector import STATUTS_BLOQUANTS
from .writer import FIELDS

INTERDITS = [r"garanti", r"\bsûr(e|s)?\b", r"certitude absolue", r"100\s?%", r"immanquable", r"\bcote[s]?\b", r"\bmise[s]?\b",
             r"https?://", r"\bwww\.", r"\{\{", r"\bNone\b", r"\bnull\b", r"\bundefined\b", r"\bNaN\b"]
# « sans certitude » est autorisé ; « garanti » ne l'est jamais (même « non garanti » : la mention est ajoutée par le site lui-même)


def _numbers(text):
    return set(re.findall(r"\d+", text))


def allowed_numbers(m):
    nums = _numbers(json.dumps(facts_snapshot(m), ensure_ascii=False))
    return nums | {str(i) for i in range(0, 6)}  # petits nombres de langage courant (« 2 équipes », « 5 derniers »)


def facts_snapshot(m):
    return {k: m.get(k) for k in ("competition", "coup_envoi_local", "stade", "statut", "domicile", "exterieur", "faits")}


def article_text(article):
    parts = []
    for k in FIELDS:
        v = article.get(k)
        parts += v if isinstance(v, list) else [v or ""]
    return "\n".join(str(p) for p in parts)


def check(m, article, day: date, mode_auto=False):
    problems = []
    # 1. Le match existe dans la source et se joue normalement
    if not m.get("fixture_id") or not any(s.get("objet") == "programme du jour" for s in m.get("sources", [])):
        problems.append("Match absent du programme de la source.")
    if m["statut"]["code"] in STATUTS_BLOQUANTS:
        problems.append(f"Match {STATUTS_BLOQUANTS[m['statut']['code']]} : pas d'aperçu publié.")
    # 2. Date et fuseau cohérents
    if not m.get("coup_envoi_local", "").startswith(day.isoformat()):
        problems.append("La date du match ne correspond pas au jour traité dans le fuseau choisi.")
    # 3. Aucun champ vide
    for k in FIELDS:
        v = article.get(k)
        if not v or (isinstance(v, list) and not all(str(x).strip() for x in v)) or (isinstance(v, str) and not v.strip()):
            problems.append(f"Champ vide : {k}.")
    text = article_text(article)
    # 4. Titre explicite
    if m["domicile"]["nom"] not in (article.get("titre") or "") or m["exterieur"]["nom"] not in (article.get("titre") or ""):
        problems.append("Le titre ne cite pas les deux équipes.")
    # 5. Aucun chiffre inventé
    invented = sorted(_numbers(text) - allowed_numbers(m), key=int)
    if invented:
        problems.append(f"Chiffres absents des données : {', '.join(invented)}.")
    # 6. Vocabulaire interdit (promesses, cotes, mises, liens, données brutes)
    for pat in INTERDITS:
        if re.search(pat, text, flags=re.IGNORECASE):
            problems.append(f"Formulation interdite détectée : {pat}.")
    # 7. Sources présentes
    if not m.get("sources"):
        problems.append("Aucune source enregistrée.")
    # 8. En mode automatique, toute incertitude bloque la publication directe
    if mode_auto and m.get("alertes"):
        problems.append("Données contradictoires : validation humaine requise.")
    return problems
