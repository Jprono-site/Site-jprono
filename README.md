# Site JPRONO

Site statique de 6 pages de contenu + page 404. Il n'y a ni base de données ni serveur à gérer, et aucun outil payant n'est nécessaire pour le site lui-même.

## Contenu
- `dist/` : **le site prêt à mettre en ligne**. C'est ce dossier qu'il faut envoyer chez l'hébergeur.
- `config.json` : les informations modifiables (numéro WhatsApp, codes promo, réseaux sociaux, logo, coupons, mentions légales, adresse du site).
- `data/faq.json` : les questions fréquentes.
- `src/pages/` : les textes de chaque page.
- `src/assets/` : le style (CSS), les scripts (JS) et les images.
- `build.py` : regénère `dist/` après une modification.
- `automation/`, `config/competitions.json`, `tests/`, `.github/workflows/` : automatisation facultative des analyses de match.
- La page d'accueil inclut un centre de matchs et une navigation mobile. Les cartes d'analyses détaillées apparaissent après génération d'articles par l'automatisation.

## Analyses de match automatiques
Voir **AUTOMATISATION.md** (installation, réglages, tests, suspension).

## Modifier le site
1. Modifiez `config.json`, `data/faq.json` ou un fichier de `src/pages/`.
2. Lancez `python3 build.py` (Python 3 suffit, rien d'autre à installer).
3. Le script affiche ⚠ pour chaque information encore manquante.

## Avant la mise en ligne (à faire)
- [ ] **Mentions légales** : remplir `mentions` dans `config.json` (éditeur, statut, adresse, RCCM/IFU, responsable, e-mail, hébergeur).
- [ ] **Adresse du site** : renseigner `site_url` (ex. `https://www.jprono.com`). Cela génère `sitemap.xml`, les liens canoniques et l'image de partage Facebook/WhatsApp.
- [ ] **Numéro WhatsApp** : vérifier `whatsapp` / `whatsapp_affiche` (actuellement +226 75 92 81 01).
- [ ] **Affiliation** : la page Mentions légales indique que JPRONO peut toucher une commission sur les codes promo. À corriger si ce n'est pas le cas.
- [ ] **Réglementation** : vérifier que l'activité (affiliation, dépôt/retrait pour des bookmakers) est autorisée au Burkina Faso et dans les pays visés.
- [ ] Optionnel : `logo` (image dans `src/assets/img/`), `reseaux` (liens Facebook, TikTok, Telegram, Instagram), `coupons` (captures **sans mises ni gains**). Chaque section reste masquée tant qu'elle est vide.

## Mettre en ligne (gratuit, sans compétences techniques)
**Netlify** : créez un compte sur netlify.com, puis « Add new site » → « Deploy manually ». Glissez-déposez le dossier `dist/`. Un nom de domaine peut ensuite être ajouté dans « Domain settings ».
Autres possibilités équivalentes : Cloudflare Pages, GitHub Pages, ou tout hébergeur classique (envoyer le contenu de `dist/` à la racine).

La page `404.html` est reconnue automatiquement par Netlify, Cloudflare Pages et GitHub Pages.

## Choix techniques
- Les pages sont générées en HTML/CSS : elles se chargent vite, même avec une connexion mobile faible, et sont bien lues par Google.
- Les en-têtes, pieds de page, boutons WhatsApp et cartes de codes sont des composants définis une seule fois dans `build.py`.
- Le formulaire « Dépôt/retrait » ne transmet rien au site : il prépare un message WhatsApp que le visiteur choisit d'envoyer. Il n'y a donc aucun serveur ni aucune donnée personnelle à protéger côté site.
- Seule ressource externe : Google Fonts. Si elle est bloquée, le site s'affiche avec les polices du téléphone.
