"""Client de l'API gratuite football-data.org (v4).
- Clé envoyée dans l'en-tête X-Auth-Token, jamais dans l'URL ni dans les journaux.
- Respecte la limite de l'offre gratuite : 10 requêtes par minute (1 requête toutes les 6,5 s).
- Nouvelles tentatives limitées (3) sur erreurs temporaires ; en cas de 429, attend le délai indiqué par le serveur (max 65 s).
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from .api_football import ApiError, QuotaExceeded, now_utc

BASE = "https://api.football-data.org/v4"
SOURCE = "football-data.org"


class FootballData:
    def __init__(self, key, max_requests=80, retries=3, min_interval=6.5, sleep=time.sleep, clock=time.monotonic,
                 opener=None, timeout=20):
        self._key = key
        self.max_requests = max_requests
        self.retries = retries
        self.min_interval = min_interval
        self.sleep, self.clock = sleep, clock
        self.opener = opener or urllib.request.urlopen
        self.timeout = timeout
        self.used = 0
        self._last = None

    def _throttle(self):
        if self._last is not None:
            wait = self.min_interval - (self.clock() - self._last)
            if wait > 0:
                self.sleep(wait)
        self._last = self.clock()

    def get(self, path, **params):
        """Retourne (réponse JSON complète, infos de source). Les erreurs 404 renvoient ApiError (donnée absente)."""
        if self.used >= self.max_requests:
            raise QuotaExceeded(f"Plafond local de {self.max_requests} requêtes atteint pour cette exécution.")
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        endpoint = f"{path}?{query}" if query else path
        last_err = None
        for attempt in range(self.retries):
            self._throttle()
            self.used += 1
            req = urllib.request.Request(BASE + endpoint, headers={"X-Auth-Token": self._key, "Accept": "application/json"})
            try:
                with self.opener(req, timeout=self.timeout) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                return payload, {"source": SOURCE, "endpoint": endpoint, "recupere_le": now_utc()}
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    reset = 60
                    try:
                        reset = int((e.headers or {}).get("X-RequestCounter-Reset", 60))
                    except (TypeError, ValueError):
                        pass
                    last_err = QuotaExceeded("Limite de 10 requêtes par minute atteinte.")
                    if attempt < self.retries - 1:
                        self.sleep(min(max(reset, 1), 65))
                        continue
                    break
                if e.code in (401, 403):
                    raise ApiError(f"Accès refusé (HTTP {e.code}) sur {path} : clé invalide ou compétition hors de l'offre gratuite.")
                if e.code == 404:
                    raise ApiError(f"Donnée inexistante (HTTP 404) sur {path}.")
                if 500 <= e.code < 600:
                    last_err = ApiError(f"API indisponible (HTTP {e.code}).")
                else:
                    raise ApiError(f"Requête refusée (HTTP {e.code}) sur {path}.")
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                last_err = ApiError(f"Connexion impossible à l'API : {type(e).__name__}.")
            except json.JSONDecodeError:
                last_err = ApiError("Réponse de l'API illisible.")
            if attempt < self.retries - 1 and self.used < self.max_requests:
                self.sleep(2 * (2 ** attempt))
            else:
                break
        raise last_err
