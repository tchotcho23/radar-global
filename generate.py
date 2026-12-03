#!/usr/bin/env python3
"""Radar Global — panorama diário multilíngue (Layout Notícias)."""
import os, re, json, html, datetime
from pathlib import Path
import feedparser, requests

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
SITE_URL = os.environ.get("SITE_URL", "").rstrip("/")
API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
TG_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TG_CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
API_URL = "https://api.deepseek.com/chat/completions"

NOW = datetime.datetime.now(datetime.timezone.utc)
TODAY = NOW.date().isoformat()
MAX_ITEMS, WINDOW_H = 5, 36

LANGS = {
    "pt": {"label": "Português", "dir": "",      "locale": "pt_BR", "target": "português do Brasil"},
    "en": {"label": "English",   "dir": "en",    "locale": "en_US", "target": "English"},
    "es": {"label": "Español",   "dir": "es",    "locale": "es_ES", "target": "español"},
}

UI = {
    "pt": {"tagline": "O mundo em perspectiva — com um sorriso discreto.",
           "why": "Por que importa:", "archive": "Arquivo", "about": "Sobre",
           "feed": "Feed RSS", "edition": "Edição de", "back": "← Voltar para hoje",
           "updated": "Atualizado em", "empty": "Sem notícias relevantes hoje. Aproveite o silêncio.",
           "ai": "Resumos gerados com apoio de IA e revisados por humano. Fontes citadas em cada item.",
           "privacy": "Não copiamos matérias: resumimos com nossas palavras e linkamos a fonte original.",
           "hl": "Destaques de Hoje", "hl_sub": "Arraste para o lado e veja o que move o mundo."},
    "en": {"tagline": "The world in perspective — with a discreet smile.",
           "why": "Why it matters:", "archive": "Archive", "about": "About",
           "feed": "RSS Feed", "edition": "Edition of", "back": "← Back to today",
           "updated": "Updated on", "empty": "No relevant news today. Enjoy the silence.",
           "ai": "Summaries generated with AI support and reviewed by a human. Sources cited in every item.",
           "privacy": "We don't copy articles: we summarise in our own words and link to the original source.",
           "hl": "Today's Highlights", "hl_sub": "Scroll sideways to see what moves the world."},
    "es": {"tagline": "El mundo en perspectiva — con una sonrisa discreta.",
           "why": "Por qué importa:", "archive": "Archivo", "about": "Acerca de",
           "feed": "Feed RSS", "edition": "Edición del", "back": "← Volver a hoy",
           "updated": "Actualizado el", "empty": "Sin noticias relevantes hoy. Disfruta el silencio.",
           "ai": "Resúmenes generados con apoyo de IA y revisados por un humano. Fuentes citadas en cada ítem.",
           "privacy": "No copiamos artículos: resumimos con nuestras palabras y enlazamos a la fuente original.",
           "hl": "Destacados de Hoy", "hl_sub": "Desliza hacia los lados y mira lo que mueve al mundo."},
}

SYSTEM = """Eres el editor de Radar Global, un portal de noticias que combina
seriedad editorial con un humor discreto e inteligente.
Regras: nunca uses humor em mortes, tragédias, guerras, sofrimento humano ou
catástrofes — nesses casos, tom sóbrio e respeitoso. Nunca inventes fatos:
baseie-se apenas nas notícias fornecidas. Responda sempre em JSON válido."""

def norm(t):
    return re.sub(r"[^a-z0-9]", "", t.lower())

def rel(cur, target, page):
    if cur == target: return page
    if cur == "pt":   return f"{target}/{page}"
    if target == "pt": return f"../{page}"
    return f"../{target}/{page}"

def chat(messages, json_mode=True):
    body = {"model": MODEL, "messages": messages, "temperature": 0.4}
    if json_mode: body["response_format"] = {"type": "json_object"}
    r = requests.post(API_URL, timeout=180, json=body,
                      headers={"Authorization": f"Bearer {API_KEY}",
                               "Content-Type": "application/json"})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]

def send_telegram(sections):
    if not TG_TOKEN or not TG_CHAT:
        print("Telegram não configurado. Pulando envio.")
        return
    text = f"<b>📡 Radar Global — {TODAY}</b>\n\n"
    for s in sections:
        text += f"<b>{s['name']}</b>\n<i>{s['manchete']}</i>\n"
        for item in s['itens'][:2]:
            text += f"• <a href='{item['link']}'>{item['titulo']}</a>\n"
        text += "\n"
    text += f"<a href='{SITE_URL}'>Ver portal completo</a>"
    
    if len(text) > 4000: text = text[:4000] + "..."
    
    try:
        requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                      json={"chat_id": TG_CHAT, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}, timeout=30)
        print("Telegram enviado!")
    except Exception as e:
        print("Erro no Telegram:", e)

def fetch_category(cat, seen):
    out = []
    for url in cat["feeds"]:
        if len(out) >= MAX_ITEMS: break
        try:
            feed = feedparser.parse(url, agent="RadarGlobalBot/1.0")
        except Exception as e:
            print("  feed falhou:", url, e); continue
        src = feed.feed.get("title") or url.split("/")[2]
        for e in feed.entries[:12]:
            link = (getattr(e, "link", "") or "").strip()
            title = re.sub(r"\s+", " ", getattr(e, "title", "") or "").strip()
            if not link or not title: continue
            k = norm(title)[:80]
            if k in seen: continue
            pub = getattr(e, "published_parsed", None)
            if pub:
                dt = datetime.datetime(*pub[:6], tzinfo=datetime.timezone.utc)
                if (NOW - dt).total_seconds() > WINDOW_H * 3600: continue
            seen.add(k)
            out.append({"title": title, "link": link, "source": src[:40]})
            if len(out) >= MAX_ITEMS: break
    return out

def summarize(cat, items):
    listing = "\n".join(f"[{i}] {it['title']} — {it['source']}" for i, it in enumerate(items))
    user = f"""Categoria: {cat['name']}
Data: {TODAY}
Notícias coletadas (numeradas):
{listing}

Produza um bloco editorial em português do Brasil, em JSON, com:
- "manchete": até 90 caracteres, informativa, pode ter ironia leve;
- "resumo": 3 a 4 frases objetivas sobre o que aconteceu;
- "por_que_importa": 1 frase curta;
- "itens": no máximo 4 objetos {{"idx": número, "titulo": reescrito em até 70 caracteres, "comentario": 1 frase}}.
Use apenas as notícias listadas. Não invente links."""
    data = json.loads(chat([{"role": "system", "content": SYSTEM},
                            {"role": "user", "content": user}]))
    final = []
    for it in data.get("itens", [])[:4]:
        i = it.get("idx")
        if isinstance(i, int) and 0 <= i < len(items):
            final.append({"titulo": it.get("titulo", items[i]["title"]),
                          "comentario": it.get("comentario", ""),
                          "link": items[i]["link"], "source": items[i]["source"]})
    return {"slug": cat["slug"], "name": cat["name"], "color": cat["color"],
            "manchete": data.get("manchete", items[0]["title"]),
            "resumo": data.get("resumo", ""),
            "por_que_importa": data.get("por_que_importa", ""),
            "itens": final}

def translate(block, lang):
    user = (f"Traduza para {LANGS[lang]['target']} o JSON abaixo. "
            "Mantenha exatamente as mesmas chaves e a mesma estrutura. "
            "Traduza também os valores textuais. Não altere links nem cores.\n\n"
            + json.dumps(block, ensure_ascii=False))
    return json.loads(chat([{"role": "system", "content": "Você é um tradutor jornalístico preciso."},
                            {"role": "user", "content": user}]))

def render(lang, date_iso, sections, updated):
    u = UI[lang]
    
    # 1. Construir Menu de Navegação
    nav = "".join(f'<a href="#{s["slug"]}">{s["name"]}</a>' for s in sections)
    
    # 2. Construir Destaques (Carrossel)
    highlights = ""
    for s in sections:
        if s.get("itens"):
            item = s["itens"][0]
            highlights += f'''
            <a href="{html.escape(item["link"])}" target="_blank" class="hl-card" style="--cat:{s["color"]}">
                <span class="hl-tag">{html.escape(s["name"])}</span>
                <h3>{html.escape(s["manchete"])}</h3>
                <p>{html.escape(s["por_que_importa"])}</p>
            </a>'''
    
    # 3. Construir Grid Principal
    cards = []
    for s in sections:
        lis = "".join(
            f'<li><a href="{html.escape(i["link"])}" target="_blank" rel="noopener">'
            f'{html.escape(i["titulo"])}</a><span class="src">{html.escape(i["source"])}</span>'
            + (f'<p class="cm">{html.escape(i["comentario"])}</p>' if i.get("comentario") else "")
            + "</li>" for i in s["itens"])
        cards.append(
            f'<article class="card" id="{s["slug"]}" style="--cat:{s["color"]}">'
            f'<span class="tag">{html.escape(s["name"])}</span>'
            f'<h2>{html.escape(s["manchete"])}</h2>'
            f'<p class="lead">{html.escape(s["resumo"])}</p>'
            f'<p class="why"><strong>{u["why"]}</strong> {html.escape(s["por_que_importa"])}</p>'
            f'<ul class="items">{lis}</ul></article>')
    if not cards:
        cards.append(f'<p class="empty">{u["empty"]}</p>')

    langs = "".join(
        f'<a class="{"on" if c == lang else ""}" href="{rel(lang, c, "index.html")}">{LANGS[c]["label"]}</a>'
        for c in LANGS)
    alt = "".join(
        f'<link rel="alternate" hreflang="{c}" href="{SITE_URL}/{rel(lang, c, "index.html")}">'
        for c in LANGS)

    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Radar Global — {date_iso}</title>
<meta name="description" content="{html.escape(u['tagline'])}">
{alt}<link rel="alternate" type="application/rss+xml" href="{rel(lang, lang, 'feed.xml')}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600;9..144,700&family=Inter:wght@400;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{'' if lang == 'pt' else '../'}style.css">
</head><body>
<header class="site"><div class="wrap">
<div class="brand"><span class="dot"></span><h1>Radar Global</h1></div>
<p class="tagline">{u['tagline']}</p>
<div class="meta"><span>{u['edition']} {date_iso} · {u['updated']} {updated} UTC</span>
<span class="langs">{langs}</span></div>
</div></header>

<!-- NOVO: Barra de Navegação -->
<nav class="top-nav">
  <div class="nav-scroll">
    {nav}
  </div>
</nav>

<!-- NOVO: Destaques Passando -->
<section class="highlights">
  <div class="wrap">
    {highlights}
  </div>
</section>

<main><div class="wrap">
<div class="grid">{''.join(cards)}</div>
</div></main>

<footer class="site"><div class="wrap">
<p>{u['ai']}<br>{u['privacy']}</p>
<p><a href="{rel(lang, lang, 'archive.html')}">{u['archive']}</a> ·
<a href="{rel(lang, lang, 'about.html')}">{u['about']}</a> ·
<a href="{rel(lang, lang, 'feed.xml')}">{u['feed']}</a></p>
</div></footer></body></html>"""

def render_static(lang, page, date_iso):
    u = UI[lang]
    if page == "about":
        title, body = u["about"], f"<p>{u['ai']}</p><p>{u['privacy']}</p>"
    else:
        folder = DOCS if lang == "pt" else DOCS / lang
        dates = sorted([p.stem for p in folder.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].html")],
                       reverse=True)
        links = "".join(f'<li><a href="{d}.html">{u["edition"]} {d}</a></li>' for d in dates)
        title, body = u["archive"], f"<ul>{links}</ul>"
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} — Radar Global</title>
<link rel="stylesheet" href="{'' if lang == 'pt' else '../'}style.css"></head>
<body><header class="site"><div class="wrap"><div class="brand"><span class="dot"></span>
<h1><a href="{rel(lang, lang, 'index.html')}" style="color:#fff;text-decoration:none">Radar Global</a></h1>
</div></div></header><main><div class="wrap" style="max-width:760px">
<h2 style="font-family:Fraunces,serif">{title}</h2>{body}
<p><a href="{rel(lang, lang, 'index.html')}">{u['back']}</a></p>
</div></main></body></html>"""

def write_feed(lang, sections, date_iso):
    u = UI[lang]
    items = "".join(
        f"<item><title>{html.escape(s['manchete'])}</title>"
        f"<link>{SITE_URL}/{rel(lang, lang, date_iso + '.html')}</link>"
        f"<guid isPermaLink=\"false\">{lang}-{date_iso}-{s['slug']}</guid>"
        f"<description>{html.escape(s['resumo'])}</description>"
        f"<category>{html.escape(s['name'])}</category></item>" for s in sections)
    xml = (f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0">'
           f'<channel><title>Radar Global ({lang})</title>'
           f'<link>{SITE_URL}/{rel(lang, lang, "index.html")}</link>'
           f'<description>{html.escape(u["tagline"])}</description>'
           f'<language>{LANGS[lang]["locale"]}</language>{items}</channel></rss>')
    (DOCS / ("" if lang == "pt" else lang) / "feed.xml").write_text(xml, encoding="utf-8")

def main():
    if not API_KEY: raise SystemExit("DEEPSEEK_API_KEY não configurada.")
    DOCS.mkdir(exist_ok=True)
    (DOCS / ".nojekyll").touch()
    (DOCS / "style.css").write_text((ROOT / "style.css").read_text(encoding="utf-8"), encoding="utf-8")
    for code, L in LANGS.items():
        if L["dir"]: (DOCS / L["dir"]).mkdir(exist_ok=True)

    cats = json.loads((ROOT / "feeds.json").read_text(encoding="utf-8"))["categories"]
    seen, pt_sections = set(), []
    for cat in cats:
        print(f"Coletando {cat['name']}...")
        items = fetch_category(cat, seen)
        if not items: print("  sem itens, pulando."); continue
        print(f"  {len(items)} itens → resumindo")
        pt_sections.append(summarize(cat, items))

    send_telegram(pt_sections)

    updated = NOW.strftime("%H:%M")
    for lang in LANGS:
        sections = pt_sections if lang == "pt" else [translate(s, lang) for s in pt_sections]
        folder = DOCS if lang == "pt" else DOCS / lang
        page = render(lang, TODAY, sections, updated)
        (folder / "index.html").write_text(page, encoding="utf-8")
        (folder / f"{TODAY}.html").write_text(page, encoding="utf-8")
        (folder / "about.html").write_text(render_static(lang, "about", TODAY), encoding="utf-8")
        (folder / "archive.html").write_text(render_static(lang, "archive", TODAY), encoding="utf-8")
        write_feed(lang, sections, TODAY)
        print(f"  {lang}: publicado")

if __name__ == "__main__":
    main()
