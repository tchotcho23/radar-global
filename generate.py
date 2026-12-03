#!/usr/bin/env python3
"""Radar Global — panorama diário multilíngue (Layout Notícias v6.2)."""
import os, re, json, html, datetime
from pathlib import Path
import feedparser, requests

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
SITE_URL = os.environ.get("SITE_URL", "").rstrip("/")
API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
TG_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TG_CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")
UNSPLASH_KEY = os.environ.get("UNSPLASH_ACCESS_KEY", "")
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
API_URL = "https://api.deepseek.com/chat/completions"

NOW = datetime.datetime.now(datetime.timezone.utc)
TODAY = NOW.date().isoformat()
MAX_ITEMS, WINDOW_H = 6, 36

LANGS = {
    "pt": {"label": "Português", "dir": "",      "locale": "pt_BR", "target": "português do Brasil"},
    "en": {"label": "English",   "dir": "en",    "locale": "en_US", "target": "English"},
    "es": {"label": "Español",   "dir": "es",    "locale": "es_ES", "target": "español"},
}

UI = {
    "pt": {"tagline": "O mundo em perspectiva.", "why": "Por que importa:",
           "archive": "Arquivo", "about": "Sobre", "feed": "Feed RSS", "edition": "Edição de",
           "back": "← Voltar para hoje", "updated": "Atualizado em", "empty": "Sem notícias relevantes hoje.",
           "ai": "Resumos gerados com apoio de IA e revisados por humano. Fontes citadas em cada item.",
           "privacy": "Não copiamos matérias: resumimos com nossas palavras e linkamos a fonte original.",
           "hl": "Destaques de Hoje", "read_more": "Ler mais", "explore": "Explore as Editorias"},
    "en": {"tagline": "The world in perspective.", "why": "Why it matters:",
           "archive": "Archive", "about": "About", "feed": "RSS Feed", "edition": "Edition of",
           "back": "← Back to today", "updated": "Updated on", "empty": "No relevant news today.",
           "ai": "Summaries generated with AI support and reviewed by a human. Sources cited in every item.",
           "privacy": "We don't copy articles: we summarise in our own words and link to the original source.",
           "hl": "Today's Highlights", "read_more": "Read more", "explore": "Explore Categories"},
    "es": {"tagline": "El mundo en perspectiva.", "why": "Por qué importa:",
           "archive": "Archivo", "about": "Acerca de", "feed": "Feed RSS", "edition": "Edición del",
           "back": "← Volver a hoy", "updated": "Actualizado el", "empty": "Sin noticias relevantes hoy.",
           "ai": "Resúmenes generados con apoyo de IA y revisados por un humano. Fuentes citadas en cada ítem.",
           "privacy": "No copiamos artículos: resumimos con nuestras palabras y enlazamos a la fuente original.",
           "hl": "Destacados de Hoy", "read_more": "Leer más", "explore": "Explorar Categorías"},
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

def safe_json(text):
    text = text.strip()
    if text.startswith("```json"): text = text[7:]
    if text.startswith("```"): text = text[3:]
    if text.endswith("```"): text = text[:-3]
    return json.loads(text.strip())

def chat(messages, json_mode=True):
    body = {"model": MODEL, "messages": messages, "temperature": 0.4}
    if json_mode: body["response_format"] = {"type": "json_object"}
    r = requests.post(API_URL, timeout=180, json=body,
                      headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"})
    if r.status_code != 200:
        print("ERRO NA API DEEPSEEK:", r.text)
        r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]

def get_image(keyword):
    if not UNSPLASH_KEY: return ""
    try:
        headers = {"Authorization": f"Client-ID {UNSPLASH_KEY}"}
        url = f"https://api.unsplash.com/search/photos?query={keyword}&per_page=1&orientation=landscape"
        r = requests.get(url, headers=headers, timeout=10)
        data = r.json()
        if "results" in data and len(data["results"]) > 0:
            return data["results"][0].get("urls", {}).get("regular", "")
    except Exception as e:
        print("Erro Unsplash:", e)
    return ""

def send_telegram(sections):
    if not TG_TOKEN or not TG_CHAT:
        print("Telegram não configurado.")
        return
    
    first_img = ""
    if sections and sections[0].get("blocos"):
        first_img = sections[0]["blocos"][0].get("image", "")

    # Monta o texto cortando em 950 caracteres para não quebrar no limite do Telegram (1024)
    text = f"<b>📡 Radar Global — {TODAY}</b>\n\n"
    for s in sections:
        for idx, bloco in enumerate(s.get("blocos", [])):
            if idx == 0: text += f"<b>{s['name']}</b>\n"
            text += f"<i>{bloco['manchete']}</i>\n"
            for item in bloco['itens'][:2]: # Mostra apenas 2 itens no Telegram
                text += f"• <a href='{item['link']}'>{item['titulo']}</a>\n"
            text += "\n"
    
    text += f"<a href='{SITE_URL}'>Ver portal completo</a>"
    
    if len(text) > 950: 
        text = text[:950]
        if text.rfind("<") > text.rfind(">"):
            text = text[:text.rfind("<")] + "..."

    try:
        if first_img:
            r = requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendPhoto",
                          json={"chat_id": TG_CHAT, "photo": first_img, "caption": text, "parse_mode": "HTML"}, timeout=30)
            
            # Se falhar a foto (ex: erro de formatação no texto), tenta enviar só o texto
            if r.status_code != 200:
                print("Erro ao enviar foto, tentando apenas texto. Detalhe:", r.text)
                r = requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                              json={"chat_id": TG_CHAT, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}, timeout=30)
        else:
            r = requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                          json={"chat_id": TG_CHAT, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}, timeout=30)

        if r.status_code == 200:
            print("Telegram enviado com sucesso!")
        else:
            print(f"Falha no Telegram: {r.status_code} - {r.text}")
            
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
        
        for e in feed.entries[:5]:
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
            break
            
    return out

def summarize(cat, items):
    listing = "\n".join(f"[{i}] {it['title']} — {it['source']}" for i, it in enumerate(items))
    user = f"""Categoria: {cat['name']}
Data: {TODAY}
Notícias coletadas (numeradas):
{listing}

Sua tarefa é criar DOIS blocos de resumo distintos (Manchete 1 e Manchete 2).
Agrupe as notícias de forma que cada bloco tenha 3 itens de fontes diferentes (se possível).
Produza um JSON com a chave "blocos", contendo uma lista de 2 objetos, cada um com:
- "manchete": até 90 caracteres, informativa, pode ter ironia leve;
- "resumo": 3 a 4 frases objetivas;
- "por_que_importa": 1 frase curta;
- "keyword": 1 a 3 palavras em INGLÊS que representem visualmente este bloco de notícias (ex: brazil election, football stadium, stock market).
- "itens": 3 objetos com as chaves "idx" (número), "titulo" (até 70 caracteres) e "comentario" (1 frase).

Exemplo de estrutura:
{{"blocos": [{{"manchete": "...", "resumo": "...", "por_que_importa": "...", "keyword": "elections", "itens": [{{"idx": 0, "titulo": "...", "comentario": "..."}}, ...]}}, {{"manchete": "...", "resumo": "...", "por_que_importa": "...", "keyword": "economy", "itens": [{{"idx": 3, "titulo": "...", "comentario": "..."}}, ...]}}]}}
"""
    data = safe_json(chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]))
    
    blocos_render = []
    for b in (data.get("blocos") or []):
        final_itens = []
        for it in (b.get("itens") or []):
            i = it.get("idx")
            if isinstance(i, int) and 0 <= i < len(items):
                final_itens.append({"titulo": it.get("titulo", items[i]["title"]), "comentario": it.get("comentario", ""), "link": items[i]["link"], "source": items[i]["source"]})
        
        if final_itens:
            kw = b.get("keyword", cat["name"])
            img_url = get_image(kw)

            blocos_render.append({
                "manchete": b.get("manchete", items[0]["title"]),
                "resumo": b.get("resumo", ""),
                "por_que_importa": b.get("por_que_importa", ""),
                "itens": final_itens,
                "image": img_url 
            })

    return {"slug": cat["slug"], "name": cat["name"], "color": cat["color"], "blocos": blocos_render}

def translate(block, lang):
    user = (f"Traduza para {LANGS[lang]['target']} o JSON abaixo. Mantenha exatamente as mesmas chaves e estrutura. Traduza os valores textuais. Não altere links, cores ou a chave 'image'.\n\n" + json.dumps(block, ensure_ascii=False))
    return safe_json(chat([{"role": "system", "content": "Você é um tradutor jornalístico preciso."}, {"role": "user", "content": user}]))

def get_header(lang, date_iso, updated):
    u = UI[lang]
    svg_logo = '<svg width="32" height="32" viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg"><circle cx="50" cy="50" r="45" fill="none" stroke="#F2B705" stroke-width="4"/><circle cx="50" cy="50" r="25" fill="none" stroke="#F2B705" stroke-width="2" opacity="0.6"/><circle cx="50" cy="50" r="8" fill="#F2B705"/><line x1="50" y1="50" x2="80" y2="20" stroke="#F2B705" stroke-width="4" stroke-linecap="round"/></svg>'
    langs = "".join(f'<a class="{"on" if c == lang else ""}" href="{rel(lang, c, "index.html")}">{LANGS[c]["label"]}</a>' for c in LANGS)
    return f"""
    <header class="site"><div class="wrap">
    <div class="brand">{svg_logo}<h1>Radar Global</h1></div>
    <p class="tagline">{u['tagline']}</p>
    <div class="meta"><span>{u['edition']} {date_iso} · {u['updated']} {updated} UTC</span>
    <span class="langs">{langs}</span></div>
    </div></header>"""

def get_nav(lang, sections):
    links = f'<a href="{rel(lang, lang, "index.html")}">Home</a>'
    links += "".join(f'<a href="{rel(lang, lang, s["slug"] + ".html")}">{s["name"]}</a>' for s in sections)
    return f'<nav class="top-nav"><div class="nav-scroll">{links}</div></nav>'

def render_home(lang, date_iso, sections, updated):
    u = UI[lang]
    highlights = ""
    for s in sections:
        if s.get("blocos"):
            b = s["blocos"][0] 
            img_tag = f'<img src="{b["image"]}" alt="{s["name"]}">' if b.get("image") else ""
            highlights += f'''
            <a href="{rel(lang, lang, s["slug"] + ".html")}" class="hl-card" style="--cat:{s["color"]}">
                {img_tag}
                <div class="hl-content">
                    <span class="hl-tag">{s["name"]}</span>
                    <h3>{b["manchete"]}</h3>
                    <p>{b["por_que_importa"]}</p>
                </div>
            </a>'''
    
    explore_cards = []
    for s in sections:
        explore_cards.append(
            f'<a href="{rel(lang, lang, s["slug"] + ".html")}" style="background:#fff;border:1px solid var(--line);border-top:4px solid {s["color"]};border-radius:12px;padding:20px;text-decoration:none;color:var(--ink);display:flex;align-items:center;justify-content:center;font-weight:700;font-family:Fraunces,Georgia,serif;font-size:18px;box-shadow:0 2px 8px rgba(0,0,0,.04);transition:.2s" onmouseover="this.style.transform=\'translateY(-2px)\'" onmouseout="this.style.transform=\'none\'">'
            f'{s["name"]}</a>'
        )
    
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Radar Global — {date_iso}</title><link rel="stylesheet" href="{'' if lang == 'pt' else '../'}style.css"></head><body>
    {get_header(lang, date_iso, updated)}
    {get_nav(lang, sections)}
    <section class="highlights"><div class="wrap">{highlights}</div></section>
    <main><div class="wrap">
        <h2 style="font-family:Fraunces,serif;font-size:24px;margin:20px 0 20px 0;text-align:center">{u['explore']}</h2>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%, 200px),1fr));gap:16px">
            {''.join(explore_cards)}
        </div>
    </div></main>
    <footer class="site"><div class="wrap"><p>{u['ai']}<br>{u['privacy']}</p>
    <p><a href="{rel(lang, lang, 'archive.html')}">{u['archive']}</a> · <a href="{rel(lang, lang, 'about.html')}">{u['about']}</a></p></div></footer></body></html>"""

def render_category(lang, date_iso, section, updated):
    u = UI[lang]
    cards_html = ""
    
    for b in section.get("blocos", []):
        lis = "".join(
            f'<li><a href="{html.escape(i["link"])}" target="_blank" rel="noopener">{html.escape(i["titulo"])}</a><span class="src">{html.escape(i["source"])}</span>' + (f'<p class="cm">{html.escape(i["comentario"])}</p>' if i.get("comentario") else "") + "</li>" for i in b["itens"])
        img_tag = f'<img src="{b["image"]}" alt="{section["name"]}">' if b.get("image") else ""
        
        cards_html += f"""
        <article class="card" style="--cat:{section['color']};margin-bottom:22px">
            {img_tag}
            <div class="card-content">
                <span class="tag">{section['name']}</span>
                <h2>{html.escape(b['manchete'])}</h2>
                <p class="lead">{html.escape(b['resumo'])}</p>
                <p class="why"><strong>{u['why']}</strong> {html.escape(b['por_que_importa'])}</p>
                <ul class="items">{lis}</ul>
            </div>
        </article>"""

    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>{section['name']} — Radar Global</title><link rel="stylesheet" href="{'' if lang == 'pt' else '../'}style.css"></head><body>
    {get_header(lang, date_iso, updated)}
    {get_nav(lang, [section])}
    <main><div class="wrap" style="max-width:800px">
    {cards_html}
    <p style="margin-top:20px"><a href="{rel(lang, lang, 'index.html')}">{u['back']}</a></p>
    </div></main>
    <footer class="site"><div class="wrap"><p>{u['ai']}</p></div></footer></body></html>"""

def render_static(lang, page, date_iso):
    u = UI[lang]
    if page == "about":
        title, body = u["about"], f"<p>{u['ai']}</p><p>{u['privacy']}</p>"
    else:
        folder = DOCS if lang == "pt" else DOCS / lang
        dates = sorted([p.stem for p in folder.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].html")], reverse=True)
        links = "".join(f'<li><a href="{d}.html">{u["edition"]} {d}</a></li>' for d in dates)
        title, body = u["archive"], f"<ul>{links}</ul>"
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>{title} — Radar Global</title><link rel="stylesheet" href="{'' if lang == 'pt' else '../'}style.css"></head><body>
    {get_header(lang, date_iso, "00:00")}
    <main><div class="wrap" style="max-width:760px"><h2 style="font-family:Fraunces,serif">{title}</h2>{body}
    <p><a href="{rel(lang, lang, 'index.html')}">{u['back']}</a></p></div></main></body></html>"""

def write_feed(lang, sections, date_iso):
    u = UI[lang]
    items = ""
    for s in sections:
        for b in s.get("blocos", []):
            items += f"<item><title>{html.escape(b['manchete'])}</title><link>{SITE_URL}/{rel(lang, lang, date_iso + '.html')}</link>"
            items += f"<guid isPermaLink=\"false\">{lang}-{date_iso}-{s['slug']}-{norm(b['manchete'])[:10]}</guid><description>{html.escape(b['resumo'])}</description><category>{html.escape(s['name'])}</category></item>"
            
    xml = (f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Radar Global ({lang})</title>'
           f'<link>{SITE_URL}/{rel(lang, lang, "index.html")}</link><description>{html.escape(u["tagline"])}</description>'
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
        try:
            items = fetch_category(cat, seen)
            if not items: continue
            print(f"  {len(items)} itens coletados.")
            pt_sections.append(summarize(cat, items))
        except Exception as e:
            print(f"  ERRO ao processar {cat['name']}: {e}")

    send_telegram(pt_sections)

    updated = NOW.strftime("%H:%M")
    for lang in LANGS:
        try:
            sections = pt_sections if lang == "pt" else [translate(s, lang) for s in pt_sections]
        except Exception as e:
            print(f"  ERRO ao traduzir para {lang}: {e}. Usando fallback PT.")
            sections = pt_sections

        folder = DOCS if lang == "pt" else DOCS / lang
        
        home_page = render_home(lang, TODAY, sections, updated)
        (folder / "index.html").write_text(home_page, encoding="utf-8")
        (folder / f"{TODAY}.html").write_text(home_page, encoding="utf-8")
        
        for s in sections:
            cat_page = render_category(lang, TODAY, s, updated)
            (folder / f"{s['slug']}.html").write_text(cat_page, encoding="utf-8")
            
        (folder / "about.html").write_text(render_static(lang, "about", TODAY), encoding="utf-8")
        (folder / "archive.html").write_text(render_static(lang, "archive", TODAY), encoding="utf-8")
        write_feed(lang, sections, TODAY)
        print(f"  {lang}: publicado")

if __name__ == "__main__":
    main()
