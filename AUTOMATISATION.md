# Analyses de match automatiques – JPRONO

## 1. Fonctionnement
```
GitHub Actions (3 fois par jour)
   │
   ├─ automation/football_data.py → API gratuite football-data.org (clé dans un secret, 1 requête / 6,5 s, 3 essais maximum)
   ├─ automation/collector_fd.py  → matchs du jour (1 requête) + classement + forme ; chaque donnée garde sa source et son heure
   │    (automation/api_football.py + collector.py : source payante API-Football, prête si vous en changez un jour)
   ├─ automation/writer.py        → rédaction gratuite par modèles de texte (ou Claude si vous ajoutez une clé payante)
   ├─ automation/checks.py        → contrôles : match réel, date et fuseau, champs vides, chiffres inventés, mots interdits, sources
   ├─ automation/store.py         → 1 fichier par match (content/articles/match-<id>.json) : jamais de doublon
   └─ automation/run.py           → déroulé complet, rapport, résumé
   │
   ├─ Mode validation  → branche « analyses/AAAA-MM-JJ » + demande de fusion → aperçu Netlify → vous cliquez « Merge »
   └─ Mode automatique → publication directe SEULEMENT si tous les contrôles réussissent, sinon validation
   │
Netlify reconstruit le site (build.py) → pages « Analyses du jour » et matchs/<slug>.html
```

**Horaires** (heure de Ouagadougou) : 6h41 pour la collecte complète, puis 12h11 et 16h11 pour les mises à jour. Une mise à jour coûte 1 seule requête. Pour changer les horaires, modifiez les lignes `cron` dans `.github/workflows/analyses.yml`.

**Règles de mise à jour.** Un article publié n'est jamais réécrit sans que ce soit visible :
- les données (horaire, statut, classement…) sont actualisées et chaque changement est ajouté dans « Mises à jour » ;
- si l'horaire change, un bandeau prévient que le texte a été écrit avant ce changement ;
- si le match est reporté ou annulé, un bandeau l'indique.

**Ce qui n'est jamais fait :**
- inventer un match, un chiffre, une blessure ou une cote ;
- donner une probabilité, un score prévu ou un conseil de mise ;
- copier un article de presse ;
- extraire des données d'un site sans autorisation (scraping).

## 2. Comptes à créer
| Service | Rôle | Coût |
|---|---|---|
| GitHub | héberge le code et lance l'automatisation | gratuit |
| Netlify | héberge le site, crée les aperçus de validation | gratuit pour ce volume |
| football-data.org | données des matchs (12 compétitions) | **gratuit** |

**Coût total : 0 F.** En option payante plus tard : clé Claude pour des textes plus variés (environ 0,02 $ par article), ou API-Football Pro pour la Ligue Europa et les absences.

## 3. Réglages GitHub (Settings → Secrets and variables → Actions)
**Secret** (jamais visible une fois enregistré) :
- `FOOTBALL_DATA_KEY` : clé gratuite football-data.org (obligatoire)
- Facultatifs et payants : `ANTHROPIC_API_KEY` (rédaction par Claude), `API_FOOTBALL_KEY` (si `DATA_PROVIDER` = `api-football`)

**Variables** (facultatives, valeur par défaut entre parenthèses) :
- `DATA_PROVIDER` (`football-data`)
- `PUBLISH_MODE` (`validation`) : `automatique` seulement après accord
- `AUTOMATION_ENABLED` (`1`) : `0` pour suspendre
- `JPRONO_TZ` (`Africa/Ouagadougou`)
- `MAX_API_REQUESTS` (`80`) : plafond par exécution

À activer aussi dans GitHub :
- Settings → Actions → General → cocher **« Allow GitHub Actions to create and approve pull requests »** ;
- Settings → General → cocher **« Automatically delete head branches »**.

## 4. Installation pas à pas
0. Créez votre clé gratuite sur **football-data.org** (« Register » : nom + e-mail). La clé arrive par e-mail.
1. Créez un dépôt GitHub **privé** et envoyez-y le contenu de ce dossier (sans `dist/`).
2. Sur Netlify : « Add new site » → « Import from Git » → choisissez le dépôt. Les réglages sont lus dans `netlify.toml`.
3. Ajoutez les secrets et variables du point 3.
4. Remplissez `site_url` dans `config.json` avec l'adresse donnée par Netlify.

## 5. Tester en mode brouillon
1. GitHub → onglet **Actions** → « Analyses de match JPRONO » → **Run workflow** (mode `quotidien`, date vide ou un jour de match).
2. À la fin, ouvrez l'onglet **Pull requests**. La demande « Analyses du … – à valider » contient un lien **Deploy Preview** de Netlify.
3. Relisez les articles sur ce lien. Rien n'est encore public.
4. Pour publier, cliquez sur **Merge**. Pour ne rien publier, cliquez sur **Close**.
5. Le résumé de chaque exécution liste les matchs trouvés, les articles créés, mis à jour, ignorés ou refusés, et les erreurs. Le journal détaillé est téléchargeable pendant 30 jours.

Tout se fait aussi depuis l'application mobile GitHub.

## 6. Activer, suspendre, passer en automatique
- **Suspendre** : variable `AUTOMATION_ENABLED` = `0`, ou Actions → le workflow → « Disable workflow ».
- **Reprendre** : remettez `1`, ou « Enable workflow ».
- **Mode automatique** : variable `PUBLISH_MODE` = `automatique`. La publication ne se fait sans vous que si tous les contrôles réussissent. Si un article est refusé, si les données sont contradictoires ou si une erreur survient, tout repasse par une demande de validation.
- **Alertes** : en cas d'erreur ou d'article refusé, l'exécution échoue et GitHub vous envoie un e-mail.

## 7. Compétitions suivies
Elles se règlent dans `config/competitions.json` : passez `"actif": true` ou `false`. Actives par défaut : Premier League, La Liga, Serie A, Bundesliga, Ligue 1, Ligue des champions. Disponibles gratuitement en plus : Eredivisie, Liga Portugal, Championship, Brasileirão (et Coupe du monde, Euro).

## 8. Tests
```
python3 -m unittest discover -s tests -v
```
Les tests couvrent :
- journée sans match ;
- match reporté ou annulé ;
- données manquantes ou contradictoires ;
- panne de l'API et quota atteint ;
- article déjà publié, relance sans doublon ;
- fuseau horaire et changement de date ;
- refus d'une publication qui échoue aux contrôles (chiffre inventé, mot interdit, champ vide).

Les tests sont relancés automatiquement avant chaque exécution.

## 9. Limites connues
- **Source gratuite** : pas de Ligue Europa, pas d'absences ni de compositions. Les articles l'indiquent (« information non disponible »).
- **Forme récente** : calculée sur les matchs des compétitions couvertes par la source (une rencontre de coupe nationale peut manquer).
- **Lenteur voulue** : 1 requête toutes les 6,5 s ; un samedi chargé (40 matchs) prend environ 10 minutes. Au-delà de 80 requêtes, les matchs restants sont repris au passage suivant.
- **Textes par modèles** : factuels mais assez semblables d'un match à l'autre.
- **Images** : pas d'images de match. Les droits sur les logos et photos ne sont pas acquis.
- **Texte publié** : il n'est pas réécrit automatiquement. Seuls les faits, les bandeaux et l'historique changent, ce qui garde une trace de chaque modification.
- **Contrôle des chiffres** : il vérifie que chaque nombre du texte existe dans les données. Il ne garantit pas qu'une phrase soit juste dans tous les cas, d'où le mode validation par défaut.
