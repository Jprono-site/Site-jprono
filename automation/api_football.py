"""Client minimal de l'API officielle API-Football (v3).
- La clé est envoyée dans un en-tête, jamais dans l'URL ni dans les journaux.
- Plafond de requêtes par exécution pour respecter le quota.
- Nouvelles tentatives limitées (3) avec temporisation croissante, uniquement sur erreurs temporaires.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

BASE = "https://v3.football.api-sports.io"
SOURCE = "API-Football"


class ApiError(Exception):
    """Erreur de l'API (indisponible, réponse invalide, refus)."""


class QuotaExceeded(ApiError):
    """Quota du fournisseur ou plafond local atteint : on arrête d'interroger l'API."""


def now_utc():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class ApiFootball:
    def __init__(self, key, max_requests=80, retries=3, sleep=time.sleep, opener=None, timeout=20):
        self._key = key
        self.max_requests = max_requests
        self.retries = retries
        self.sleep = sleep
        self.opener = opener or urllib.request.urlopen
        self.timeout = timeout
        self.used = 0
        self.remaining_day = None  # renvoyé par le fournisseur

    def get(self, path, **params):
        """Retourne (liste 'response', infos de source)."""
        if self.used >= self.max_requests:
            raise QuotaExceeded(f"Plafond local de {self.max_requests} requêtes atteint pour cette exécution.")
        query = urllib.parse.urlencode(params)
        endpoint = f"{path}?{query}" if query else path
        last_err = None
        for attempt in range(self.retries):
            self.used += 1
            req = urllib.request.Request(BASE + endpoint, headers={"x-apisports-key": self._key, "Accept": "application/json"})
            try:
                with self.opener(req, timeout=self.timeout) as resp:
                    rem = resp.headers.get("x-ratelimit-requests-remaining") if hasattr(resp, "headers") else None
                    if rem is not None and str(rem).isdigit():
                        self.remaining_day = int(rem)
                    payload = json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    last_err = QuotaExceeded("Le fournisseur a refusé la requête (trop de requêtes).")
                elif 500 <= e.code < 600:
                    last_err = ApiError(f"API indisponible (HTTP {e.code}).")
                else:
                    raise ApiError(f"Requête refusée (HTTP {e.code}) sur {path}.")
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                last_err = ApiError(f"Connexion impossible à l'API : {type(e).__name__}.")
            except json.JSONDecodeError:
                last_err = ApiError("Réponse de l'API illisible.")
            else:
                errors = payload.get("errors")
                if errors:
                    text = json.dumps(errors, ensure_ascii=False)
                    if any(k in text for k in ("requests", "rateLimit", "limit")):
                        raise QuotaExceeded(f"Quota API-Football atteint : {text}")
                    raise ApiError(f"Erreur API-Football : {text}")
                if not isinstance(payload.get("response"), list):
                    last_err = ApiError("Réponse de l'API sans liste 'response'.")
                else:
                    return payload["response"], {"source": SOURCE, "endpoint": endpoint, "recupere_le": now_utc()}
            if attempt < self.retries - 1 and self.used < self.max_requests:
                self.sleep(2 * (2 ** attempt))  # 2 s, 4 s
            else:
                break
        raise last_err
