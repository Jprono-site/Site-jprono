"""Stockage des articles : un fichier JSON par match dans content/articles/.
La clé est l'identifiant fixe du match chez le fournisseur → relancer ne crée jamais de doublon."""
import hashlib
import json
import re
import unicodedata
from pathlib import Path


def slugify(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def make_slug(m):
    return f"{m['coup_envoi_local'][:10]}-{slugify(m['domicile']['nom'])}-{slugify(m['exterieur']['nom'])}-{m['fixture_id']}"


def data_hash(m):
    keep = {k: m.get(k) for k in ("coup_envoi_local", "statut", "stade", "faits", "alertes")}
    return hashlib.sha256(json.dumps(keep, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


class ArticleStore:
    def __init__(self, directory):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, fixture_id):
        return self.dir / f"match-{int(fixture_id)}.json"

    def get(self, fixture_id):
        p = self._path(fixture_id)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def save(self, record):
        p = self._path(record["fixture_id"])
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(p)  # écriture atomique

    def all(self):
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(self.dir.glob("match-*.json"))]
