#!/usr/bin/env python3
"""Génère le site JPRONO dans le dossier dist/ à partir de :
   - config.json        → toutes les infos modifiables (numéro, codes, réseaux, mentions…)
   - data/faq.json      → questions fréquentes
   - src/pages/*.html   → contenu propre à chaque page
   - src/assets/        → CSS, JS, images (copiés tels quels)
Utilisation : python3 build.py   (aucune dépendance à installer)
"""
import html, json, re, shutil, sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).parent
SRC, DIST = ROOT / "src", ROOT / "dist"
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
FAQ = json.loads((ROOT / "data" / "faq.json").read_text(encoding="utf-8"))
esc = lambda s: html.escape(str(s), quote=True)
warnings = []

# ---------- Pages : fichier, titre <title>, description, libellé de navigation ----------
PAGES = [
    dict(file="index.html", nav="Accueil",
         title="JPRONO – Pronostics sportifs, dépôt et retrait au Burkina Faso",
         desc="Pronostics sportifs analysés chaque jour, dépôts et retraits rapides sur 1xBet, Melbet, Linebet, 888starz, Megapari et Winwin. Contact WhatsApp."),
    dict(file="pronostics.html", nav="Pronostics",
         title="Pronostics sportifs du jour – Football, NBA, NHL, tennis | JPRONO",
         desc="Recevez sur WhatsApp des pronostics analysés : Premier League, La Liga, Serie A, Bundesliga, Ligue 1, NBA, NHL et tennis."),
    dict(file="analyses.html", nav="Analyses du jour",
         title="Analyses des matchs du jour – aperçus et avis JPRONO",
         desc="Aperçus des matchs du jour en Premier League, Liga, Serie A, Bundesliga, Ligue 1 et coupes d'Europe : classement, forme, absences, avis JPRONO."),
    dict(file="depot-retrait.html", nav="Dépôt & retrait",
         title="Dépôt et retrait 1xBet, Melbet, Linebet, 888starz, Megapari, Winwin | JPRONO",
         desc="Rechargez ou retirez votre compte joueur rapidement via WhatsApp. Préparez votre demande en 3 champs, sans donner votre mot de passe."),
    dict(file="codes-promo.html", nav="Codes promo",
         title="Codes promo KK2B6 et KKB26 – Bonus de bienvenue | JPRONO",
         desc="KK2B6 pour 1xBet et Melbet, KKB26 pour Linebet, 888starz, Megapari et Winwin. Comment utiliser le code et questions fréquentes."),
    dict(file="mentions-legales.html", nav=None,
         title="Mentions légales, données personnelles et jeu responsable | JPRONO",
         desc="Éditeur du site, affiliation, données personnelles, cookies et conseils de jeu responsable JPRONO."),
    dict(file="404.html", nav=None, noindex=True,
         title="Page introuvable | JPRONO", desc="Cette page n'existe pas."),
]
NAV = [p for p in PAGES if p["nav"]]

# ---------- Icônes (SVG en ligne, décoratives) ----------
def svg(path, fill=False):
    a = 'fill="currentColor"' if fill else 'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
    return f'<svg viewBox="0 0 24 24" {a} aria-hidden="true" focusable="false">{path}</svg>'
WA_PATH = '<path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2Zm5.3 14.1c-.2.6-1.3 1.2-1.8 1.2-.5.1-1 .2-3.3-.7-2.8-1.1-4.6-4-4.7-4.2-.1-.2-1.1-1.5-1.1-2.9s.7-2 1-2.3c.2-.3.5-.3.7-.3h.5c.2 0 .4 0 .6.5l.8 2c.1.2.1.4 0 .5l-.3.5-.4.4c-.1.2-.3.3-.1.6.2.3.8 1.3 1.7 2.1 1.2 1 2.1 1.3 2.4 1.5.3.1.5.1.6-.1l.9-1c.2-.3.4-.2.6-.1l1.9.9c.3.1.5.2.5.3.1.1.1.7-.1 1.3Z"/>'
ICONS = {
    "wa": svg(WA_PATH, fill=True),
    "chart": svg('<path d="M3 3v18h18"/><path d="m7 14 4-4 3 3 5-6"/>'),
    "swap": svg('<path d="M7 7h13l-4-4M17 17H4l4 4"/>'),
    "gift": svg('<rect x="3" y="8" width="18" height="13" rx="2"/><path d="M12 8v13M3 12h18M12 8S10 3 7.5 4.5 9 8 12 8Zm0 0s2-5 4.5-3.5S15 8 12 8Z"/>'),
    "users": svg('<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14a6 6 0 0 1 3.5 6"/>'),
    "flag": svg('<path d="M5 21V4M5 4h11l-2 4 2 4H5"/>'),
    "target": svg('<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>'),
    "lock": svg('<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>'),
    "check": svg('<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/><path d="m8.5 12 2.5 2.5 4.5-5"/>'),
    "chat": svg('<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z"/>'),
    "menu": svg('<path d="M4 7h16M4 12h16M4 17h16"/>'),
}

HERO_SVG = """<svg viewBox="0 0 500 500" role="img" aria-label="Illustration : un coupon de pronostics JPRONO validé, posé sur un terrain de football éclairé par des projecteurs">
<defs>
<linearGradient id="pitch" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0f5a45"/><stop offset="1" stop-color="#0a3d30"/></linearGradient>
<radialGradient id="light" cx=".5" cy="0" r="1"><stop offset="0" stop-color="#fff7d6" stop-opacity=".5"/><stop offset="1" stop-color="#fff7d6" stop-opacity="0"/></radialGradient>
<filter id="sh" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy="14" stdDeviation="14" flood-color="#000" flood-opacity=".45"/></filter>
<pattern id="stripes" width="60" height="500" patternUnits="userSpaceOnUse"><rect width="30" height="500" fill="#fff" opacity=".04"/></pattern>
</defs>
<rect x="20" y="40" width="460" height="440" rx="28" fill="url(#pitch)"/><rect x="20" y="40" width="460" height="440" rx="28" fill="url(#stripes)"/>
<g fill="none" stroke="#fff" stroke-opacity=".35" stroke-width="3"><rect x="50" y="70" width="400" height="380" rx="4"/><line x1="50" y1="260" x2="450" y2="260"/><circle cx="250" cy="260" r="58"/><rect x="160" y="70" width="180" height="70"/><rect x="160" y="380" width="180" height="70"/></g>
<g class="glow"><ellipse cx="90" cy="60" rx="170" ry="230" fill="url(#light)"/><ellipse cx="410" cy="60" rx="170" ry="230" fill="url(#light)"/></g>
<g fill="#F59E0B"><circle cx="70" cy="28" r="10"/><circle cx="96" cy="28" r="10"/><circle cx="404" cy="28" r="10"/><circle cx="430" cy="28" r="10"/></g>
<g filter="url(#sh)" transform="rotate(-6 250 260)">
<rect x="120" y="130" width="260" height="270" rx="18" fill="#fff"/><rect x="120" y="130" width="260" height="58" rx="18" fill="#0A192F"/><rect x="120" y="170" width="260" height="18" fill="#0A192F"/>
<text x="142" y="167" font-family="Barlow Condensed,Impact,sans-serif" font-weight="800" font-size="26" fill="#fff">J<tspan fill="#10B981">PRONO</tspan></text>
<text x="358" y="166" text-anchor="end" font-family="Inter,sans-serif" font-weight="700" font-size="13" fill="#F59E0B">COUPON</text>
<g font-family="Inter,sans-serif" font-size="14" fill="#0A192F">
<text x="142" y="222" font-weight="700">Match 1</text><text x="142" y="240" fill="#4b5d77" font-size="12">Les deux équipes marquent</text>
<rect x="314" y="212" width="46" height="24" rx="12" fill="#10B981"/><path d="M328 224l5 5 10-10" stroke="#fff" stroke-width="3" fill="none" stroke-linecap="round"/>
<line x1="142" y1="256" x2="360" y2="256" stroke="#e3e9f2" stroke-width="2"/>
<text x="142" y="282" font-weight="700">Match 2</text><text x="142" y="300" fill="#4b5d77" font-size="12">Victoire à domicile</text>
<rect x="314" y="272" width="46" height="24" rx="12" fill="#10B981"/><path d="M328 284l5 5 10-10" stroke="#fff" stroke-width="3" fill="none" stroke-linecap="round"/>
<line x1="142" y1="316" x2="360" y2="316" stroke="#e3e9f2" stroke-width="2"/></g>
<rect x="142" y="334" width="218" height="44" rx="10" fill="#F59E0B"/>
<text x="251" y="362" text-anchor="middle" font-family="Barlow Condensed,Impact,sans-serif" font-weight="800" font-size="22" fill="#0A192F">ANALYSÉ • VALIDÉ</text></g>
<g transform="translate(400 410)"><ellipse cx="4" cy="34" rx="30" ry="7" fill="#000" opacity=".3"/><circle r="32" fill="#fff"/><path d="M0-12l11 8-4 13H-7l-4-13z" fill="#0A192F"/><path d="M0-32v20M11-4l20-6M7 9l12 17M-7 9l-12 17M-11-4l-20-6" stroke="#0A192F" stroke-width="2.5"/></g>
</svg>"""

# ---------- Composants réutilisables ----------
BOOKMAKERS = [b for c in CFG["codes"] for b in c["bookmakers"]]

def wa_url(msg=""):
    return f"https://wa.me/{CFG['whatsapp']}" + (f"?text={quote(msg)}" if msg else "")

def wa_btn(label, msg="", cls="btn-wa"):
    return f'<a class="btn {esc(cls)}" href="{esc(wa_url(msg))}" target="_blank" rel="noopener">{ICONS["wa"]}{esc(label)}<span class="sr-only"> (ouvre WhatsApp)</span></a>'

def chips(items, label):
    return f'<ul class="chips" aria-label="{esc(label)}">' + "".join(f"<li>{esc(i)}</li>" for i in items) + "</ul>"

def codes_cards():
    out = []
    for c in CFG["codes"]:
        code = esc(c["code"])
        out.append(f'''<div class="code-card">
  <div class="label">Code promo pour</div>
  {chips(c["bookmakers"], "Bookmakers concernés")}
  <div class="code-value">{code}</div>
  <button class="btn btn-gold btn-sm" type="button" data-copy="{code}">Copier le code {code}</button>
</div>''')
    return '<div class="codes">' + "".join(out) + "</div>"

def faq_html():
    return "".join(f"<details><summary>{esc(f['q'])}</summary><p>{esc(f['r'])}</p></details>" for f in FAQ)

def coupons_section():
    cps = CFG.get("coupons") or []
    if not cps:
        return ""
    figs = "".join(f'<figure><img src="{esc(c["image"])}" alt="{esc(c.get("legende") or "Coupon JPRONO validé")}" loading="lazy" width="600" height="750"><figcaption>{esc(c.get("legende",""))}</figcaption></figure>' for c in cps)
    return f'''<section class="band" aria-labelledby="coupons-titre"><div class="wrap">
<h2 id="coupons-titre">Coupons validés récemment</h2>
<p class="lead">Quelques sélections passées partagées avec nos membres. Les résultats passés ne garantissent pas les résultats futurs.</p>
<div class="coupons">{figs}</div></div></section>'''

def method_section():
    rules = [("yes", "✓", "Oui :", "Dépôts modestes", "Ne pariez que ce que vous pouvez vous permettre de perdre."),
             ("yes", "✓", "Oui :", "Retraits fréquents", "Sécurisez vos gains régulièrement au lieu de tout rejouer."),
             ("yes", "✓", "Oui :", "Cotes raisonnables", "Des sélections réfléchies plutôt que des combinés de 20 matchs."),
             ("no", "✕", "Non :", "Courir après ses pertes", "Une mauvaise journée ne se rattrape pas en doublant la mise.")]
    lis = "".join(f'<li><span class="mark {k}" aria-hidden="true">{s}</span><div><b><span class="sr-only">{sr} </span>{t}</b><small>{d}</small></div></li>' for k, s, sr, t, d in rules)
    return f'''<section class="band method" aria-labelledby="methode-titre"><div class="wrap">
<div><h2 id="methode-titre">Notre méthode : la régularité avant tout</h2>
<p class="lead">Aucun pronostic n'est garanti. Sur la durée, c'est la discipline qui fait la différence. Voici ce que nous recommandons à chacun de nos membres.</p></div>
<ul class="rules">{lis}</ul></div></section>'''

def final_cta():
    return f'''<section class="band final center" aria-labelledby="cta-titre"><div class="wrap">
<h2 id="cta-titre">Prêt à parier plus intelligemment ?</h2>
<p>Pronos du jour, dépôts, retraits, aide à l'inscription : tout se passe sur WhatsApp.</p>
<p class="num">{esc(CFG["whatsapp_affiche"])}</p>
{wa_btn("Écrire à JPRONO sur WhatsApp", "Bonjour JPRONO !", "btn-dark")}
</div></section>'''

def page_base(page):
    return page.get("base", "/" if page["file"] == "404.html" else "")

def page_hero(title, sub, page):
    return f'''<section class="page-hero"><div class="wrap">
<nav class="crumbs" aria-label="Fil d'Ariane"><ol><li><a href="{page_base(page)}index.html">Accueil</a></li><li aria-current="page">{esc(page["nav"] or title)}</li></ol></nav>
<h1>{esc(title)}</h1><p class="lead">{esc(sub)}</p></div></section>'''

def mentions_dl():
    labels = [("editeur", "Nom de l'éditeur"), ("statut", "Statut juridique"), ("adresse", "Adresse"),
              ("rccm_ifu", "RCCM / IFU"), ("responsable_publication", "Responsable de la publication"),
              ("email", "E-mail"), ("hebergeur", "Hébergeur du site")]
    rows = ""
    for k, lab in labels:
        v = CFG["mentions"].get(k, "")
        if not v:
            warnings.append(f"Mentions légales : « {lab} » est vide (config.json → mentions.{k}).")
        val = esc(v) if v else '<span class="todo">À compléter</span>'
        rows += f"<dt>{lab}</dt><dd>{val}</dd>"
    rows += f"<dt>Contact</dt><dd>WhatsApp {esc(CFG['whatsapp_affiche'])}</dd>"
    return f"<dl>{rows}</dl>"

def header(active, base):
    links = "".join(
        f'<li><a href="{base}{p["file"]}"' + (' aria-current="page"' if p["file"] == active else "") + f'>{esc(p["nav"])}</a></li>'
        for p in NAV)
    logo = CFG.get("logo")
    brand = (f'<img src="{base}{esc(logo)}" alt="" width="46" height="46">' if logo else "") + "<span>J<b>PRONO</b></span>"
    return f'''<a class="skip" href="#contenu">Aller au contenu</a>
<header class="site-header"><div class="wrap">
<a class="brand" href="{base}index.html" aria-label="JPRONO – accueil">{brand}</a>
<button class="menu-btn" id="menu-btn" type="button" aria-expanded="false" aria-controls="main-nav">{ICONS["menu"]}<span class="menu-label">Menu</span></button>
<nav class="main-nav" id="main-nav" aria-label="Navigation principale"><ul>{links}</ul></nav>
<a class="btn btn-wa btn-sm header-cta" href="{esc(wa_url())}" target="_blank" rel="noopener">{ICONS["wa"]}WhatsApp<span class="sr-only"> (ouvre WhatsApp)</span></a>
</div></header>'''

def footer(base):
    social_names = {"facebook": "Facebook", "tiktok": "TikTok", "telegram": "Telegram", "instagram": "Instagram"}
    socials = "".join(f'<li><a href="{esc(u)}" target="_blank" rel="noopener">{social_names[k]}</a></li>' for k, u in CFG["reseaux"].items() if u)
    social_block = f'<div><h2>Suivez-nous</h2><ul>{socials}</ul></div>' if socials else ""
    pages = "".join(f'<li><a href="{base}{p["file"]}">{esc(p["nav"])}</a></li>' for p in NAV)
    return f'''<footer class="site-footer"><div class="wrap">
<div class="footer-grid">
<div>{f'<img class="footer-logo" src="{base}{esc(CFG["logo"])}" alt="Logo JPRONO" width="96" height="96" loading="lazy">' if CFG.get("logo") else '<p class="brand" style="margin:0 0 10px"><span>J<b>PRONO</b></span></p>'}<p>Pronostics sportifs quotidiens et service de dépôt et retrait sur vos bookmakers.</p></div>
<div><h2>Pages</h2><ul>{pages}<li><a href="{base}mentions-legales.html">Mentions légales</a></li></ul></div>
<div><h2>Contact</h2><ul><li><a href="{esc(wa_url())}" target="_blank" rel="noopener">WhatsApp {esc(CFG["whatsapp_affiche"])}</a></li><li>{esc(CFG["pays"])}</li></ul></div>
{social_block}
</div>
<div class="responsible"><span class="age" aria-hidden="true">18+</span><p><strong>Interdit aux moins de 18 ans.</strong> Parier comporte des risques : perte d'argent, endettement, dépendance. Jouez avec modération. <a href="{base}mentions-legales.html#jeu-responsable">Conseils de jeu responsable</a></p></div>
<p style="margin-top:18px;font-size:14px">© {esc(CFG["annee"])} JPRONO. JPRONO n'est pas un bookmaker. Partenaire affilié des bookmakers cités.</p>
</div></footer>
<a class="wa-float" href="{esc(wa_url())}" target="_blank" rel="noopener" aria-label="Écrire à JPRONO sur WhatsApp">{ICONS["wa"].replace('currentColor', '#fff')}</a>
<div class="toast" id="toast" role="status" aria-live="polite"></div>'''

def head(page, base):
    url = CFG.get("site_url", "").rstrip("/")
    canon = f"{url}/{'' if page['file']=='index.html' else page['file']}"
    meta = [f'<title>{esc(page["title"])}</title>',
            f'<meta name="description" content="{esc(page["desc"])}">',
            '<meta name="theme-color" content="#0A192F">',
            f'<link rel="icon" href="{base}assets/img/favicon.png" type="image/png">',
            f'<meta property="og:type" content="website"><meta property="og:site_name" content="JPRONO"><meta property="og:locale" content="fr_FR">',
            f'<meta property="og:title" content="{esc(page["title"])}"><meta property="og:description" content="{esc(page["desc"])}">',
            '<meta name="twitter:card" content="summary_large_image">']
    if page.get("noindex"):
        meta.append('<meta name="robots" content="noindex">')
    if url and not page.get("noindex"):
        meta += [f'<link rel="canonical" href="{esc(canon)}">', f'<meta property="og:url" content="{esc(canon)}">',
                 f'<meta property="og:image" content="{esc(url)}/assets/img/og-image.png">']
    ld = None
    if page["file"] == "index.html":
        ld = {"@context": "https://schema.org", "@type": "Organization", "name": "JPRONO",
              "description": PAGES[0]["desc"], "areaServed": CFG["pays"],
              "contactPoint": {"@type": "ContactPoint", "telephone": CFG["whatsapp_affiche"].replace(" ", ""), "contactType": "customer service", "availableLanguage": "French"}}
        if url: ld["url"] = url + "/"
        sameas = [u for u in CFG["reseaux"].values() if u]
        if sameas: ld["sameAs"] = sameas
    if page["file"] == "codes-promo.html":
        ld = {"@context": "https://schema.org", "@type": "FAQPage",
              "mainEntity": [{"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["r"]}} for f in FAQ]}
    if page.get("jsonld"):
        ld = page["jsonld"]
    if ld:
        meta.append('<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") + "</script>")
    return "\n".join(meta)

def layout(page, body):
    base = page_base(page)
    return f'''<!DOCTYPE html>
<html lang="{esc(CFG["langue"])}" data-wa="{esc(CFG["whatsapp"])}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
{head(page, base)}
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@700;800&family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{base}assets/css/style.css">
</head>
<body>
{header(page.get("active", page["file"]), base)}
<main id="contenu" tabindex="-1">
{body}
</main>
{footer(base)}
{bottom_nav(page.get("active", page["file"]), base)}
<script src="{base}assets/js/main.js" defer></script>
</body>
</html>
'''

# ---------- Barre de navigation du bas (téléphone, style application) ----------
BOTTOM = [("index.html", "Accueil", "home"), ("analyses.html", "Matchs", "ball"), ("pronostics.html", "Pronos", "target"),
          ("depot-retrait.html", "Dépôt", "swap"), ("codes-promo.html", "Codes", "gift")]
ICONS["home"] = svg('<path d="M3 11 12 4l9 7"/><path d="M5 10v10h14V10"/>')
ICONS["ball"] = svg('<circle cx="12" cy="12" r="9"/><path d="m12 7 4 3-1.5 4.5h-5L8 10z"/><path d="M12 7V3M16 10l4-1.5M14.5 14.5 17 18M9.5 14.5 7 18M8 10 4 8.5"/>')

def bottom_nav(active, base):
    items = "".join(f'<li><a href="{base}{f}"' + (' aria-current="page"' if f == active else "") + f'>{ICONS[i]}<span>{esc(l)}</span></a></li>'
                    for f, l, i in BOTTOM)
    return f'<nav class="bottom-nav" aria-label="Navigation rapide"><ul>{items}</ul></nav>'

# ---------- Remplacement des jetons {{...}} dans les pages ----------
def render(text, page):
    base = page_base(page)
    simple = {
        "whatsapp_affiche": esc(CFG["whatsapp_affiche"]), "pays": esc(CFG["pays"]), "base": base,
        "hero_svg": HERO_SVG, "chips_bookmakers": chips(BOOKMAKERS, "Bookmakers pris en charge"),
        "chips_championnats": chips(CFG["championnats"], "Championnats suivis"),
        "options_bookmakers": "".join(f'<option value="{esc(b)}">{esc(b)}</option>' for b in BOOKMAKERS),
        "codes_cards": codes_cards(), "faq_html": faq_html(), "coupons_section": coupons_section(),
        "method_section": method_section(), "final_cta": final_cta(), "analyses_list": analyses_list(), "match_center": match_center(), "mentions_dl": mentions_dl() if page["file"] == "mentions-legales.html" else "",
    }
    def sub(m):
        name, _, arg = m.group(1).partition(":")
        if name in simple and not arg: return simple[name]
        if name == "i": return ICONS[arg]
        if name == "wa_btn": return wa_btn(*arg.split("|"))
        if name == "page_hero": return page_hero(*arg.split("|"), page)
        sys.exit(f"Jeton inconnu dans {page['file']} : {{{{{m.group(1)}}}}}")
    # deux passes : les jetons peuvent produire du texte contenant {{whatsapp_affiche}} (FAQ)
    return re.sub(r"\{\{([^{}]+)\}\}", sub, re.sub(r"\{\{([^{}]+)\}\}", sub, text))

def build():
    if DIST.exists(): shutil.rmtree(DIST)
    shutil.copytree(SRC / "assets", DIST / "assets")
    for f in FAQ:
        f["r"] = f["r"].replace("{{whatsapp_affiche}}", CFG["whatsapp_affiche"])
    for page in PAGES:
        body = render((SRC / "pages" / page["file"]).read_text(encoding="utf-8"), page)
        (DIST / page["file"]).write_text(layout(page, body), encoding="utf-8")
    article_pages = build_articles()
    url = CFG.get("site_url", "").rstrip("/")
    robots = "User-agent: *\nAllow: /\n"
    if url:
        locs = "".join(f"  <url><loc>{url}/{'' if p['file']=='index.html' else p['file']}</loc></url>\n" for p in PAGES + article_pages if not p.get("noindex"))
        (DIST / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{locs}</urlset>\n', encoding="utf-8")
        robots += f"Sitemap: {url}/sitemap.xml\n"
    else:
        warnings.append("site_url est vide : sitemap.xml, liens canoniques et image de partage non générés.")
    (DIST / "robots.txt").write_text(robots, encoding="utf-8")
    for c in CFG.get("coupons") or []:
        if not (DIST / c["image"]).exists(): warnings.append(f"Image de coupon introuvable : {c['image']}")
    print(f"✓ Site généré dans {DIST} ({len(PAGES)} pages + {len(article_pages)} analyses de match)")
    for w in warnings: print("  ⚠", w)

# ---------- Analyses de match générées par l'automatisation (content/articles/*.json) ----------
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ART_DIR = ROOT / "content" / "articles"
sys.path.insert(0, str(ROOT))
from automation.writer import round_fr
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]

def load_articles():
    if not ART_DIR.exists():
        return []
    arts = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(ART_DIR.glob("match-*.json"))]
    return sorted([a for a in arts if a.get("statut") == "publie"], key=lambda a: a["donnees"]["coup_envoi_local"])

ARTICLES = load_articles()

def date_fr(iso, with_time=True):
    d = datetime.fromisoformat(iso)
    out = f"{JOURS[d.weekday()]} {d.day}{'er' if d.day == 1 else ''} {MOIS[d.month - 1]} {d.year}"
    return out + (f" à {d:%H}h{d:%M}" if with_time else "")

def utc_fr(iso):
    d = datetime.fromisoformat(iso)
    return f"{d:%d/%m/%Y à %H:%M} UTC"

def tz_label(tz):
    return "heure de " + tz.split("/")[-1].replace("_", " ")

def analyses_list():
    if not ARTICLES:
        return ('<p class="lead">Aucune analyse publiée pour le moment. Les aperçus des matchs du jour sont publiés chaque matin, '
                'après vérification des données.</p>')
    tz = ARTICLES[-1]["donnees"]["fuseau"]
    today = datetime.now(ZoneInfo(tz)).date()
    days = {}
    for a in ARTICLES:
        d = a["donnees"]["coup_envoi_local"][:10]
        if datetime.fromisoformat(d).date() >= today - timedelta(days=14):
            days.setdefault(d, []).append(a)
    if not days:
        return '<p class="lead">Aucune analyse récente. Les aperçus des matchs du jour sont publiés chaque matin.</p>'
    out = []
    for d in sorted(days, reverse=True):
        label = "Aujourd'hui" if d == today.isoformat() else date_fr(d + "T00:00:00", False).capitalize()
        cards = []
        for a in days[d]:
            m = a["donnees"]
            flag = f'<p class="match-flag">⚠ {esc(STATUS_FR.get(m["statut"]["code"]) or "Horaire modifié")}</p>' if a.get("bandeau") else ""
            cards.append(f'''<article class="card match-card">
<p class="match-meta">{esc(m["competition"]["nom"])} · {esc(m["coup_envoi_local"][11:16].replace(":", "h"))} ({esc(tz_label(m["fuseau"]).replace("heure de ", "h. "))})</p>
<h3><a href="matchs/{esc(a["slug"])}.html">{esc(m["domicile"]["nom"])} – {esc(m["exterieur"]["nom"])}</a></h3>
{flag}<p>{esc(a["article"]["chapeau"])}</p></article>''')
        out.append(f'<h2 class="day-title">{esc(label)}</h2><div class="grid">{"".join(cards)}</div>')
    return "".join(out)

# ---------- Centre des matchs (style application : dates, à la une, filtres, liste par championnat) ----------
LEAGUE_ORDER = ["CL", "PL", "PD", "SA", "BL1", "FL1"]
LEAGUE_SHORT = {"CL": "LDC", "PL": "PL", "PD": "LIGA", "SA": "SA", "BL1": "BL", "FL1": "L1"}
COUNTRY_FR = {"England": "Angleterre", "Spain": "Espagne", "Italy": "Italie", "Germany": "Allemagne", "France": "France", "Europe": "Europe"}
JOURS_COURTS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]

def team_badge(name):
    words = [w for w in re.split(r"[\s\-]+", name) if w and w.upper() not in ("FC", "AC", "AS", "SS", "SC", "CF", "RC", "OGC", "1.", "SSC", "US", "AFC", "CA")]
    if len(words) == 1:
        ini = words[0][:3].upper()
    else:
        ini = "".join(w[0] for w in words[:3]).upper() or name[:2].upper()
    hue = sum(ord(c) * (i + 1) for i, c in enumerate(name)) % 360
    return f'<span class="tb" style="--h:{hue}" aria-hidden="true">{esc(ini)}</span>'

def tendance(a):
    avis = a["article"].get("avis_jprono", "")
    m = a["donnees"]
    for side in ("domicile", "exterieur"):
        if avis.startswith("Légère préférence pour " + m[side]["nom"]):
            return "lean", "Tendance : " + m[side]["nom"]
    if avis.startswith("Match ouvert"):
        return "open", "Match ouvert"
    return "info", "Analyse"

def featured_score(a):
    m = a["donnees"]
    cl = m["faits"].get("classement") or {}
    r = (cl.get("domicile") or {}).get("rang", 20) + (cl.get("exterieur") or {}).get("rang", 20)
    return (0 if m["competition"]["id"] == "CL" else 1, r)

def match_center():
    if not ARTICLES:
        return analyses_list()
    tz = ARTICLES[-1]["donnees"]["fuseau"]
    today = datetime.now(ZoneInfo(tz)).date()
    keep = [a for a in ARTICLES if datetime.fromisoformat(a["donnees"]["coup_envoi_local"][:10]).date() >= today - timedelta(days=3)]
    if not keep:
        return analyses_list()
    days = sorted({a["donnees"]["coup_envoi_local"][:10] for a in keep})
    default = today.isoformat() if today.isoformat() in days else next((d for d in days if d > today.isoformat()), days[-1])
    tabs = ""
    for d in days:
        dd = datetime.fromisoformat(d)
        tabs += (f'<button type="button" class="mc-date" data-date="{d}" aria-pressed="{"true" if d == default else "false"}">'
                 f'<small>{JOURS_COURTS[dd.weekday()]}</small><b>{dd:%d/%m}</b></button>')
    feat, groups, leagues = "", "", {}
    for d in days:
        da = [a for a in keep if a["donnees"]["coup_envoi_local"][:10] == d]
        for a in sorted(da, key=featured_score)[:5]:
            m = a["donnees"]; kind, label = tendance(a)
            cl = m["faits"].get("classement") or {}
            top = m["competition"]["id"] == "CL" or all((cl.get(s) or {}).get("rang", 99) <= 6 for s in ("domicile", "exterieur"))
            feat += f'''<article class="mc-feat" data-date="{d}" data-ko="{esc(m["coup_envoi_local"])}">
<p class="mc-feat-top"><span class="mc-ko-f">{m["coup_envoi_local"][11:16]}</span> · {esc(m["competition"]["nom"])}{' <span class="mc-hot">Choc</span>' if top else ''}</p>
<div class="mc-vs"><div>{team_badge(m["domicile"]["nom"])}<span>{esc(m["domicile"]["nom"])}</span></div><b>VS</b><div>{team_badge(m["exterieur"]["nom"])}<span>{esc(m["exterieur"]["nom"])}</span></div></div>
<p class="mc-pill k-{kind}">{esc(label)}</p>
<a class="mc-cta" href="matchs/{esc(a["slug"])}.html">Voir l'analyse JPRONO <span aria-hidden="true">→</span><span class="sr-only"> : {esc(m["domicile"]["nom"])} – {esc(m["exterieur"]["nom"])}</span></a>
</article>'''
        bylg = {}
        for a in da:
            bylg.setdefault(a["donnees"]["competition"]["id"], []).append(a)
        for lg in sorted(bylg, key=lambda x: LEAGUE_ORDER.index(x) if x in LEAGUE_ORDER else 99):
            c = bylg[lg][0]["donnees"]["competition"]
            leagues[lg] = c["nom"]
            rows = ""
            for a in bylg[lg]:
                m = a["donnees"]; kind, label = tendance(a)
                h, aw = m["domicile"]["nom"], m["exterieur"]["nom"]
                code = m["statut"]["code"]
                fixed = STATUS_FR.get(code, "")
                rows += f'''<article class="mc-row k-{kind}" data-ko="{esc(m["coup_envoi_local"])}" data-code="{esc(code)}" data-fid="{m["fixture_id"]}" data-q="{esc((h + " " + aw).lower())}">
<div class="mc-time"><span class="mc-st">{esc(fixed) if fixed else m["coup_envoi_local"][11:16]}</span>
<button type="button" class="mc-star" aria-pressed="false" aria-label="Ajouter {esc(h)} – {esc(aw)} aux favoris">★</button></div>
<div class="mc-teams"><p>{team_badge(h)}{esc(h)}</p><p>{team_badge(aw)}{esc(aw)}</p></div>
<div class="mc-act"><span class="mc-lab">{esc(label)}</span><a class="mc-go" href="matchs/{esc(a["slug"])}.html">Voir<span class="sr-only"> l'analyse {esc(h)} – {esc(aw)}</span> <span aria-hidden="true">›</span></a></div>
</article>'''
            groups += f'''<section class="mc-group" data-date="{d}" data-lg="{esc(lg)}" aria-label="{esc(c["nom"])}">
<header class="mc-gh"><span class="mc-lgo" aria-hidden="true">{esc(LEAGUE_SHORT.get(lg, lg[:3]))}</span><div><h3>{esc(c["nom"])}</h3><p>{esc(COUNTRY_FR.get(c.get("pays") or "", c.get("pays") or ""))}<span class="mc-gdate"> · {esc(date_fr(d + "T00:00:00", False))}</span></p></div><span class="mc-count">{len(bylg[lg])}</span></header>
{rows}</section>'''
    lgchips = '<button type="button" class="mc-chip" data-lg="all" aria-pressed="true">Tous les championnats</button>' + "".join(
        f'<button type="button" class="mc-chip" data-lg="{esc(k)}" aria-pressed="false">{esc(v)}</button>'
        for k, v in sorted(leagues.items(), key=lambda kv: LEAGUE_ORDER.index(kv[0]) if kv[0] in LEAGUE_ORDER else 99))
    return f'''<div class="mc" id="matchs" data-today="{today.isoformat()}">
<div class="mc-dates" aria-label="Choisir le jour">{tabs}</div>
<h2 class="mc-h">À la une</h2>
<div class="mc-feats" tabindex="0" aria-label="Matchs à la une (faire défiler)">{feat}</div>
<div class="mc-bar">
<div class="mc-seg" aria-label="Filtrer par état">
<button type="button" class="mc-f" data-f="all" aria-pressed="true">Tous</button><button type="button" class="mc-f" data-f="up" aria-pressed="false">À venir</button><button type="button" class="mc-f" data-f="live" aria-pressed="false"><i class="dot" aria-hidden="true"></i>En cours</button><button type="button" class="mc-f" data-f="done" aria-pressed="false">Terminés</button><button type="button" class="mc-f" data-f="fav" aria-pressed="false">★ Favoris</button>
</div>
<label class="mc-search"><span class="sr-only">Chercher une équipe</span><input type="search" id="mc-q" placeholder="Chercher une équipe…" autocomplete="off"></label>
</div>
<div class="mc-lgs" aria-label="Filtrer par championnat">{lgchips}</div>
<div class="mc-list">{groups}</div>
<p class="mc-empty" hidden>Aucun match pour ce filtre.</p>
<p class="note mc-note">« En cours » et « Terminé » sont estimés d'après l'heure du coup d'envoi (heure de Ouagadougou). Les tendances JPRONO sont indicatives, sans garantie de résultat. 18+.</p>
</div>'''

STATUS_FR = {"PST": "Match reporté", "CANC": "Match annulé", "ABD": "Match interrompu", "SUSP": "Match suspendu",
             "AWD": "Décision administrative", "WO": "Forfait"}

def _ul(items):
    return "<ul>" + "".join(f"<li>{esc(i)}</li>" for i in items) + "</ul>"

def article_body(a, base):
    m, art = a["donnees"], a["article"]
    h, aw = m["domicile"]["nom"], m["exterieur"]["nom"]
    f = m["faits"]
    nd = '<span class="na">information non disponible</span>'
    banner = f'<div class="banner" role="alert"><strong>⚠ {esc(a["bandeau"])}</strong></div>' if a.get("bandeau") else ""
    alert = "".join(f'<div class="banner" role="note">⚠ {esc(x)}</div>' for x in m.get("alertes", []))
    src_of = lambda obj: next((s for s in m["sources"] if s.get("objet", "").startswith(obj)), None)
    def src_line(obj):
        s_ = src_of(obj)
        return f'<p class="src">Source : {esc(s_["source"])}, données récupérées le {esc(utc_fr(s_["recupere_le"]))}.</p>' if s_ else ""
    # Classement
    cl = f.get("classement")
    if cl:
        rows = "".join(f'<tr><th scope="row">{esc(n)}</th><td>{esc(c.get("rang"))}e</td><td>{esc(c.get("points"))}</td><td>{esc(c.get("joues"))}</td><td>{esc(c.get("diff_buts"))}</td></tr>'
                       for n, c in ((h, cl["domicile"]), (aw, cl["exterieur"])))
        cl_html = f'<div class="scroll"><table><caption>Classement</caption><thead><tr><th scope="col">Équipe</th><th scope="col">Rang</th><th scope="col">Points</th><th scope="col">Joués</th><th scope="col">Diff. de buts</th></tr></thead><tbody>{rows}</tbody></table></div>{src_line("classement")}'
    else:
        cl_html = f"<p><strong>Classement :</strong> {nd}.</p>"
    # Forme
    fo = f.get("forme")
    if fo:
        def seq(x):
            names = {"V": "victoire", "N": "nul", "D": "défaite"}
            return "".join(f'<span class="res res-{c}" title="{names[c]}">{c}<span class="sr-only"> ({names[c]})</span></span>' for c in x)
        rows = "".join(f'<tr><th scope="row">{esc(n)}</th><td>{seq(x["sequence"])}</td><td>{x["victoires"]}-{x["nuls"]}-{x["defaites"]}</td><td>{x["buts_marques"]}/{x["buts_encaisses"]}</td></tr>'
                       for n, x in ((h, fo["domicile"]), (aw, fo["exterieur"])))
        fo_html = (f'<div class="scroll"><table><caption>Forme : derniers matchs terminés, du plus ancien au plus récent</caption><thead><tr><th scope="col">Équipe</th><th scope="col">Résultats</th>'
                   f'<th scope="col">V-N-D</th><th scope="col">Buts pour/contre</th></tr></thead><tbody>{rows}</tbody></table></div>'
                   f'<p class="src">V = victoire, N = nul, D = défaite. Matchs terminés connus de la source.</p>{src_line("forme")}')
    else:
        fo_html = f"<p><strong>Forme récente :</strong> {nd}.</p>"
    ab = f.get("absences")
    if ab is None:
        ab_html = f"<p><strong>Absences :</strong> {nd}.</p>"
    elif not ab:
        ab_html = f"<p><strong>Absences :</strong> aucune absence signalée par la source.</p>{src_line('absences')}"
    else:
        ab_html = "<h3>Absences signalées</h3>" + _ul(f"{x['equipe']} : {x['joueur']}" + (f" ({x['motif']})" if x.get("motif") else "") for x in ab) + src_line("absences")
    venue = esc(m["stade"]["nom"] + (f", {m['stade']['ville']}" if m["stade"].get("ville") else "")) if m.get("stade") else nd
    tour = esc(round_fr(m["competition"].get("tour")))
    sources = _ul(f"{s_['source']} – {s_.get('objet', '')} – récupéré le {utc_fr(s_['recupere_le'])}" for s_ in m["sources"])
    redac = ("Texte rédigé automatiquement par intelligence artificielle (Claude) à partir des seules données ci-dessus, puis contrôlé avant publication."
             if a.get("redacteur") == "claude" else "Texte généré automatiquement à partir des seules données ci-dessus, puis contrôlé avant publication.")
    hist = ""
    if a.get("historique"):
        hist = "<h3>Mises à jour</h3><ul>" + "".join(f"<li>{esc(utc_fr(x['date']))} : {esc(', '.join(x['changements']))}</li>" for x in a["historique"]) + "</ul>"
    return f'''<section class="page-hero"><div class="wrap">
<nav class="crumbs" aria-label="Fil d'Ariane"><ol><li><a href="{base}index.html">Accueil</a></li><li><a href="{base}analyses.html">Analyses du jour</a></li><li aria-current="page">{esc(h)} – {esc(aw)}</li></ol></nav>
<p class="match-meta">{esc(m["competition"]["nom"])}{" · " + tour if tour else ""}</p>
<h1>{esc(art["titre"])}</h1>
<p class="lead">{esc(art["chapeau"])}</p>
<p class="src">Publié le {esc(utc_fr(a["cree_le"]))}{" · mis à jour le " + esc(utc_fr(a["mis_a_jour_le"])) if a.get("historique") else ""}</p>
</div></section>
<div class="band"><div class="wrap prose article">
{banner}{alert}
<h2>Les faits</h2>
<dl><dt>Rencontre</dt><dd>{esc(h)} (domicile) – {esc(aw)} (extérieur)</dd>
<dt>Coup d'envoi</dt><dd>{esc(date_fr(m["coup_envoi_local"]))} ({esc(tz_label(m["fuseau"]))})</dd>
<dt>Lieu</dt><dd>{venue}</dd><dt>Statut</dt><dd>{esc(STATUS_FR.get(m["statut"]["code"], "Programmé"))}</dd></dl>
{src_line("programme")}
<h2>Contexte</h2><p>{esc(art["contexte"])}</p>
<h2>Chiffres clés</h2>{cl_html}{fo_html}{ab_html}
<h2>Points clés</h2>{_ul(art["points_cles"])}
<h2>Ce qui peut peser sur le match</h2>{_ul(art["facteurs"])}
<div class="avis"><h2>L'avis JPRONO</h2><p>{esc(art["avis_jprono"])}</p>
<p class="src">Avis indicatif, non garanti, sans cote ni mise conseillée. Aucun pronostic n'est sûr : ne pariez que ce que vous pouvez perdre. Réservé aux 18 ans et plus.</p></div>
<h2>Limites de cette analyse</h2>{_ul(art["limites"])}
<h2>En résumé</h2><p>{esc(art["conclusion"])}</p>
<h2>Sources et méthode</h2><p class="src">{redac} Forme : comptage des victoires, nuls et défaites sur les derniers matchs terminés.</p>{sources}{hist}
<div class="actions">{wa_btn("Recevoir les pronos JPRONO du jour", "Bonjour JPRONO, je veux les pronostics du jour.", "btn-wa")}<a class="btn btn-ghost" href="{base}analyses.html">Toutes les analyses</a></div>
</div></div>'''

def build_articles():
    (DIST / "matchs").mkdir(exist_ok=True)
    pages = []
    for a in ARTICLES:
        m = a["donnees"]
        file = f"matchs/{a['slug']}.html"
        ld = {"@context": "https://schema.org", "@type": "SportsEvent", "name": f"{m['domicile']['nom']} – {m['exterieur']['nom']}",
              "startDate": m["coup_envoi_local"], "sport": "Football",
              "homeTeam": {"@type": "SportsTeam", "name": m["domicile"]["nom"]}, "awayTeam": {"@type": "SportsTeam", "name": m["exterieur"]["nom"]},
              "superEvent": {"@type": "SportsEvent", "name": m["competition"]["nom"]}}
        if m["statut"]["code"] == "PST": ld["eventStatus"] = "https://schema.org/EventPostponed"
        if m["statut"]["code"] == "CANC": ld["eventStatus"] = "https://schema.org/EventCancelled"
        if m.get("stade"): ld["location"] = {"@type": "Place", "name": m["stade"]["nom"]}
        page = dict(file=file, nav=None, base="../", active="analyses.html", jsonld=ld,
                    title=f"{a['article']['titre']} | JPRONO"[:110],
                    desc=(a["article"]["chapeau"])[:300])
        (DIST / file).write_text(layout(page, article_body(a, "../")), encoding="utf-8")
        pages.append(page)
    return pages


if __name__ == "__main__":
    build()
