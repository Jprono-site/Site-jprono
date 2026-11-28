"""Rédaction des aperçus de match.
- ClaudeWriter : texte naturel rédigé par l'API Claude à partir des SEULES données collectées.
- TemplateWriter : texte factuel par modèles (secours si l'API Claude est absente ou en erreur).
Les deux renvoient le même format ; le contenu passe ensuite par checks.py."""
import json
import urllib.error
import urllib.request

FIELDS = ("titre", "chapeau", "contexte", "points_cles", "facteurs", "limites", "avis_jprono", "conclusion")

SYSTEM = """Tu es le rédacteur sportif de JPRONO. Tu écris en français clair, direct, sans jargon, pour un public d'Afrique de l'Ouest.
Règles absolues :
- Utilise UNIQUEMENT les données JSON fournies. N'ajoute aucun fait, joueur, blessure, statistique, cote, citation ou historique qui n'y figure pas.
- N'écris aucun chiffre qui n'apparaît pas dans les données.
- Ne donne ni probabilité, ni score prévu, ni cote, ni montant de mise, ni conseil de mise.
- N'écris jamais « garanti », « sûr », « certain », « 100 % », « immanquable » ni équivalent.
- Si une donnée est listée dans 'manquant', dis simplement qu'elle n'est pas disponible.
- Si 'alertes' n'est pas vide, signale l'incertitude.
- Pas de lien, pas d'emoji, pas de majuscules criardes.
- L'avis JPRONO est une tendance prudente (par ex. « légère préférence pour… », « match ouvert »), justifiée par les données, présentée comme un avis et non une certitude.
Réponds uniquement par un objet JSON avec les clés :
titre (≤ 90 caractères, contient les deux équipes), chapeau (1-2 phrases, sans l'heure du match : elle est affichée à part et peut changer), contexte (paragraphe),
points_cles (3 à 5 phrases courtes), facteurs (2 à 4 phrases), limites (1 à 3 phrases sur les données manquantes ou les incertitudes),
avis_jprono (1-2 phrases), conclusion (1-2 phrases)."""


class WriterError(Exception):
    pass


def facts_for_prompt(m):
    return {k: m.get(k) for k in ("competition", "coup_envoi_local", "fuseau", "stade", "statut", "domicile", "exterieur",
                                  "faits", "manquant", "alertes")}


class ClaudeWriter:
    name = "claude"

    def __init__(self, key, model, opener=None, timeout=60):
        self._key, self.model, self.timeout = key, model, timeout
        self.opener = opener or urllib.request.urlopen

    def write(self, m):
        body = json.dumps({
            "model": self.model, "max_tokens": 1500, "system": SYSTEM,
            "messages": [{"role": "user", "content": "Données du match (JSON) :\n" + json.dumps(facts_for_prompt(m), ensure_ascii=False)}],
        }).encode("utf-8")
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, method="POST", headers={
            "x-api-key": self._key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        try:
            with self.opener(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise WriterError(f"API Claude : HTTP {e.code}")
        except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
            raise WriterError(f"API Claude injoignable : {type(e).__name__}")
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
        if text.startswith("```"):
            text = text.strip("`").split("\n", 1)[1] if "\n" in text else text
            text = text.rsplit("```", 1)[0]
        try:
            out = json.loads(text[text.find("{"): text.rfind("}") + 1])
        except (json.JSONDecodeError, ValueError):
            raise WriterError("Réponse de Claude non conforme (JSON attendu).")
        return {k: out.get(k) for k in FIELDS}


def _form_sentence(name, f):
    return (f"{name} : {f['victoires']} victoire(s), {f['nuls']} nul(s), {f['defaites']} défaite(s) "
            f"sur ses {f['matchs']} derniers matchs ({f['buts_marques']} buts marqués, {f['buts_encaisses']} encaissés).")


def round_fr(r):
    """Traduit les libellés de tour les plus courants d'API-Football."""
    if not r:
        return ""
    import re
    m = re.match(r"Regular Season - (\d+)", r)
    if m:
        return f"{m.group(1)}e journée"
    for en, fr in (("League Stage", "Phase de ligue"), ("Group Stage", "Phase de groupes"), ("Round of 16", "Huitièmes de finale"),
                   ("Quarter-finals", "Quarts de finale"), ("Semi-finals", "Demi-finales"), ("Final", "Finale")):
        if r.startswith(en):
            return fr + r[len(en):].replace(" - ", ", journée ")
    return r


CHAPEAUX = [
    "{h} reçoit {a} en {comp}{tour}. Classement, forme récente et avis JPRONO.",
    "Affiche de {comp}{tour} : {h} accueille {a}. Voici ce que disent les chiffres.",
    "{a} se déplace chez {h} en {comp}{tour}. Notre aperçu à partir des données récentes.",
]
CONCLUSIONS = [
    "Un match à suivre avec prudence : aucun résultat n'est acquis d'avance.",
    "Les tendances donnent des repères, pas des certitudes : restez prudent.",
    "Sur le papier, des indices existent, mais le terrain aura le dernier mot.",
]


class TemplateWriter:
    name = "modele"

    def write(self, m):
        pick = lambda options: options[int(m["fixture_id"]) % len(options)]  # variété stable d'un match à l'autre
        h, a = m["domicile"]["nom"], m["exterieur"]["nom"]
        comp = m["competition"]["nom"]
        f = m["faits"]
        pts, fac, lim = [], [], []
        cl = f.get("classement")
        if cl:
            pts.append(f"{h} est {cl['domicile']['rang']}e avec {cl['domicile']['points']} points, "
                       f"{a} est {cl['exterieur']['rang']}e avec {cl['exterieur']['points']} points.")
        fo = f.get("forme")
        if fo:
            pts += [_form_sentence(h, fo["domicile"]), _form_sentence(a, fo["exterieur"])]
        if f.get("absences"):
            pts.append(f"{len(f['absences'])} absence(s) signalée(s) par la source pour ce match.")
        if m.get("stade"):
            pts.append(f"Lieu du match : {m['stade']['nom']}.")
        fac.append(f"{h} reçoit, ce qui lui donne l'avantage du terrain.")
        avis = "Match ouvert : les données disponibles ne permettent pas de dégager une tendance nette."
        if fo:
            dh = fo["domicile"]["victoires"] - fo["domicile"]["defaites"]
            da = fo["exterieur"]["victoires"] - fo["exterieur"]["defaites"]
            if dh > da:
                fac.append(f"{h} arrive avec une meilleure dynamique récente."); avis = f"Légère préférence pour {h}, mieux lancé ces dernières semaines, sans certitude."
            elif da > dh:
                fac.append(f"{a} arrive avec une meilleure dynamique récente."); avis = f"Légère préférence pour {a}, plus en forme récemment, sans certitude."
        for miss in m["manquant"]:
            lim.append(f"Information non disponible : {miss}.")
        lim += m["alertes"]
        if not lim:
            lim.append("Cette analyse repose sur les statistiques récentes ; les compositions d'équipe ne sont pas encore connues.")
        return {
            "titre": f"{h} – {a} : aperçu du match de {comp}",
            "chapeau": pick(CHAPEAUX).format(h=h, a=a, comp=comp, tour=(f" ({round_fr(m['competition'].get('tour'))})" if m['competition'].get('tour') else "")),
            "contexte": f"Rencontre de {comp} entre {h}, qui joue à domicile, et {a}." + (f" Étape : {round_fr(m['competition'].get('tour'))}." if m['competition'].get('tour') else ""),
            "points_cles": pts or ["Peu de données disponibles pour ce match."],
            "facteurs": fac, "limites": lim, "avis_jprono": avis,
            "conclusion": pick(CONCLUSIONS),
        }
