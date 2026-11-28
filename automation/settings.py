"""Réglages lus dans les variables d'environnement (jamais dans le code).

Variables :
  DATA_PROVIDER         football-data (gratuit) | api-football            défaut : football-data
  FOOTBALL_DATA_KEY     clé football-data.org (secret)                    obligatoire si DATA_PROVIDER=football-data
  API_FOOTBALL_KEY      clé API-Football (secret)                         obligatoire si DATA_PROVIDER=api-football
  ANTHROPIC_API_KEY     clé de l'API Claude (secret)                      facultatif : sans elle, rédaction par modèles de texte
  ANTHROPIC_MODEL       modèle Claude utilisé                             défaut : claude-sonnet-5-5
  JPRONO_TZ             fuseau horaire de référence                       défaut : Africa/Ouagadougou
  PUBLISH_MODE          validation | automatique                          défaut : validation
  MAX_API_REQUESTS      plafond de requêtes API-Football par exécution    défaut : 80 (offre gratuite : 100/jour)
  FETCH_INJURIES        1 pour récupérer les absences (1 requête/match)   défaut : 0
  AUTOMATION_ENABLED    0 pour suspendre l'automatisation                 défaut : 1
"""
import os
from dataclasses import dataclass
from zoneinfo import ZoneInfo

MODES = ("validation", "automatique")
PROVIDERS = ("football-data", "api-football")


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    api_key: str
    provider: str
    anthropic_key: str
    anthropic_model: str
    tz: str
    publish_mode: str
    max_requests: int
    fetch_injuries: bool
    enabled: bool

    def __repr__(self):  # n'affiche jamais les clés
        return (f"Settings(provider={self.provider!r}, tz={self.tz!r}, publish_mode={self.publish_mode!r}, max_requests={self.max_requests}, "
                f"fetch_injuries={self.fetch_injuries}, enabled={self.enabled}, "
                f"api_key={'***' if self.api_key else 'absente'}, anthropic_key={'***' if self.anthropic_key else 'absente'})")


def load(env=None, require_api=True):
    env = os.environ if env is None else env
    mode = env.get("PUBLISH_MODE", "validation").strip().lower()
    if mode not in MODES:
        raise ConfigError(f"PUBLISH_MODE doit valoir {' ou '.join(MODES)} (reçu : {mode!r}).")
    tz = env.get("JPRONO_TZ", "Africa/Ouagadougou").strip()
    try:
        ZoneInfo(tz)
    except Exception:
        raise ConfigError(f"Fuseau horaire inconnu : {tz!r}.")
    try:
        max_req = int(env.get("MAX_API_REQUESTS", "80"))
    except ValueError:
        raise ConfigError("MAX_API_REQUESTS doit être un nombre entier.")
    provider = env.get("DATA_PROVIDER", "football-data").strip().lower()
    if provider not in PROVIDERS:
        raise ConfigError(f"DATA_PROVIDER doit valoir {' ou '.join(PROVIDERS)} (reçu : {provider!r}).")
    key_name = "FOOTBALL_DATA_KEY" if provider == "football-data" else "API_FOOTBALL_KEY"
    key = env.get(key_name, "").strip()
    if require_api and not key:
        raise ConfigError(f"{key_name} manquante : ajoutez-la dans les secrets GitHub.")
    return Settings(
        api_key=key, provider=provider,
        anthropic_key=env.get("ANTHROPIC_API_KEY", "").strip(),
        anthropic_model=env.get("ANTHROPIC_MODEL", "claude-sonnet-5-5").strip(),
        tz=tz,
        publish_mode=mode,
        max_requests=max(1, max_req),
        fetch_injuries=env.get("FETCH_INJURIES", "0") == "1",
        enabled=env.get("AUTOMATION_ENABLED", "1") != "0",
    )
