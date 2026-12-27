#!/usr/bin/env python3
"""Pulse IA - coleta (fetch) e renderização (render) do painel de notícias de IA.

Uso:
  python pulse.py fetch  [--date DD-MM-AAAA] [--out dados.json] [--limit 30]
  python pulse.py render --data curado.json [--outdir PASTA] [--no-open]

Somente biblioteca padrão do Python. Se uma fonte falhar, o script continua.
"""
import argparse, html, json, os, re, sys, time, webbrowser
import urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

ARXIV_LIST = "https://arxiv.org/list/cs.AI/recent"
ARXIV_API = "https://export.arxiv.org/api/query"
VB_CAT = "https://venturebeat.com/category/ai/"
VB_FEED = "https://venturebeat.com/category/ai/feed/"
VB_WP = "https://venturebeat.com/wp-json/wp/v2"
UA = "Mozilla/5.0 (compatible; PulseIA/1.0; +local-skill)"
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]
DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
        "sexta-feira", "sábado", "domingo"]

for s in (sys.stdout, sys.stderr):
    try:
        s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def log(msg, level="INFO"):
    print(f"[{datetime.now():%H:%M:%S}] [{level}] {msg}", flush=True)


BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


def http_get(url, timeout=25):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", errors="replace")
    except Exception as e:
        # Fallback: curl (usa o repositório de certificados do sistema)
        import shutil, subprocess
        curl = shutil.which("curl.exe") or shutil.which("curl")
        if not curl:
            raise
        log(f"urllib falhou ({type(e).__name__}); tentando curl para {url}", "WARN")
        r = subprocess.run([curl, "-sSL", "--fail", "--max-time", str(timeout), "-A", BROWSER_UA,
                            "-H", "Accept: text/html,application/xml,application/json,*/*", url],
                           capture_output=True)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.decode("utf-8", "replace").strip() or f"curl código {r.returncode}")
        return r.stdout.decode("utf-8", errors="replace")


def clean(t, n=None):
    t = re.sub(r"<[^>]+>", " ", t or "")
    t = html.unescape(re.sub(r"\s+", " ", t)).strip()
    if n and len(t) > n:
        t = t[:n].rsplit(" ", 1)[0] + "…"
    return t


# ---------------------------------------------------------------- arXiv
def arxiv_api(params):
    url = ARXIV_API + "?" + urllib.parse.urlencode(params)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(http_get(url))
    out = []
    for e in root.findall("a:entry", ns):
        link = (e.findtext("a:id", "", ns) or "").strip().replace("http://", "https://")
        out.append({
            "title": clean(e.findtext("a:title", "", ns)),
            "summary": clean(e.findtext("a:summary", "", ns), 420),
            "url": link,
            "source": "arXiv cs.AI",
            "date": (e.findtext("a:published", "", ns) or "")[:10],
        })
    return out


def fetch_arxiv_recent(limit):
    page = http_get(ARXIV_LIST)
    ids = []
    for chunk in page.split("<dt>")[1:]:
        m = re.search(r'/abs/([\w.\-/]+)"', chunk)
        if m and m.group(1) not in ids:
            ids.append(m.group(1))
    ids = ids[:limit]
    log(f"arXiv: {len(ids)} IDs na listagem recente")
    if not ids:
        return []
    items = arxiv_api({"id_list": ",".join(ids), "max_results": len(ids)})
    return items


def fetch_arxiv_date(d, window):
    a, b = d - timedelta(days=window), d + timedelta(days=window)
    q = f"cat:cs.AI AND submittedDate:[{a:%Y%m%d}0000 TO {b:%Y%m%d}2359]"
    return arxiv_api({"search_query": q, "start": 0, "max_results": 40,
                      "sortBy": "submittedDate", "sortOrder": "descending"})


# ----------------------------------------------------------- VentureBeat
def fetch_vb_recent(limit):
    items = []
    try:
        root = ET.fromstring(http_get(VB_FEED))
        for it in root.iter("item"):
            link = (it.findtext("link") or "").strip()
            pub = it.findtext("pubDate") or ""
            try:
                dt = datetime.strptime(pub[:25], "%a, %d %b %Y %H:%M:%S").strftime("%Y-%m-%d")
            except Exception:
                dt = ""
            items.append({"title": clean(it.findtext("title")),
                          "summary": clean(it.findtext("description"), 420),
                          "url": link, "source": "VentureBeat", "date": dt})
        log(f"VentureBeat: {len(items)} itens via RSS")
    except Exception as e:
        log(f"VentureBeat RSS falhou ({e}); tentando HTML da categoria", "WARN")
    if not items:
        page = http_get(VB_CAT)
        seen = set()
        for m in re.finditer(r'href="(https://venturebeat\.com/[a-z\-]+/[^"#?]+)"[^>]*>\s*([^<]{25,}?)\s*</a>', page):
            if m.group(1) not in seen:
                seen.add(m.group(1))
                items.append({"title": clean(m.group(2)), "summary": "", "url": m.group(1),
                              "source": "VentureBeat", "date": ""})
        log(f"VentureBeat: {len(items)} itens via HTML")
    return items[:limit]


def fetch_vb_date(d, window, limit):
    cats = json.loads(http_get(VB_WP + "/categories?slug=ai&_fields=id"))
    cid = cats[0]["id"]
    a = (d - timedelta(days=window)).strftime("%Y-%m-%dT00:00:00")
    b = (d + timedelta(days=window)).strftime("%Y-%m-%dT23:59:59")
    q = urllib.parse.urlencode({"categories": cid, "after": a, "before": b,
                                "per_page": limit, "_fields": "title,link,excerpt,date"})
    posts = json.loads(http_get(f"{VB_WP}/posts?{q}"))
    return [{"title": clean(p["title"]["rendered"]), "summary": clean(p["excerpt"]["rendered"], 420),
             "url": p["link"], "source": "VentureBeat", "date": p["date"][:10]} for p in posts]


# ------------------------------------------------------------------ fetch
def cmd_fetch(a):
    target = None
    if a.date:
        target = datetime.strptime(a.date, "%d-%m-%Y")
        log(f"Modo histórico: {a.date}")
    else:
        log("Modo recente (últimas atualizações)")
    items, sources = [], []

    def run(name, url, fn):
        t0 = time.time()
        try:
            got = fn()
            items.extend(got)
            sources.append({"name": name, "url": url, "status": "ok", "count": len(got)})
            log(f"{name}: OK ({len(got)} itens, {time.time()-t0:.1f}s)")
        except Exception as e:
            sources.append({"name": name, "url": url, "status": "falhou", "count": 0, "error": str(e)})
            log(f"{name}: FALHOU - {e} (continuando com as demais fontes)", "ERROR")

    for window in ([0, 2] if target else [None]):
        before = len(items)
        if target:
            if window:
                log(f"Poucos resultados na data exata; ampliando janela para ±{window} dias", "WARN")
                items.clear(); sources.clear()
            run("arXiv cs.AI", ARXIV_LIST, lambda: fetch_arxiv_date(target, window))
            run("VentureBeat AI", VB_CAT, lambda: fetch_vb_date(target, window, a.limit))
            if len(items) >= 8:
                break
        else:
            run("arXiv cs.AI", ARXIV_LIST, lambda: fetch_arxiv_recent(a.limit))
            run("VentureBeat AI", VB_CAT, lambda: fetch_vb_recent(a.limit))

    if not items:
        log("Nenhuma fonte retornou dados. Se for data histórica, use WebSearch como alternativa.", "ERROR")
    data = {"mode": "historico" if target else "recente",
            "date": (target or datetime.now()).strftime("%d-%m-%Y"),
            "generated_at": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "sources": sources, "items": items}
    out = a.out or "pulse-ia-dados.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    log(f"Dados salvos em {os.path.abspath(out)} ({len(items)} itens)")


# ----------------------------------------------------------------- render
E = lambda s: html.escape(str(s or ""), quote=True)


def bi(item, key):
    en = item.get(key) or ""
    pt = item.get(key + "_pt") or en
    return f'<span class="pt">{E(pt)}</span><span class="en">{E(en)}</span>'


def fmt_date(s):
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return s or ""


def translate_url(u):
    return "https://translate.google.com/translate?sl=auto&tl=pt&u=" + urllib.parse.quote(u, safe="")


def card(it, big=False):
    tag = it.get("tag") or ("Pesquisa" if "arxiv" in (it.get("source") or "").lower() else "Notícia")
    cls = "card big" if big else "card"
    alt = " alt" if tag.lower() in ("empresas", "tendência", "tendencia") else ""
    return f'''<article class="{cls}">
  <div class="meta"><span class="tag{alt}">{E(tag)}</span><span>{E(it.get("source"))}</span><span>{E(fmt_date(it.get("date")))}</span></div>
  <h3><a class="stretch" href="{E(it["url"])}" target="_blank" rel="noopener">{bi(it, "title")}</a></h3>
  <p>{bi(it, "summary")}</p>
  <a class="tr" href="{E(translate_url(it["url"]))}" target="_blank" rel="noopener">Abrir página traduzida ↗</a>
</article>'''


def row(it):
    tag = it.get("tag") or ("Pesquisa" if "arxiv" in (it.get("source") or "").lower() else "Notícia")
    return f'''<li><a href="{E(it["url"])}" target="_blank" rel="noopener">
  <span class="tag small">{E(tag)}</span>
  <span class="t">{bi(it, "title")}</span>
  <span class="meta"><span>{E(it.get("source"))}</span><span>{E(fmt_date(it.get("date")))}</span></span></a></li>'''


CSS = """
:root{--bg:#fffdf7;--tx:#2b2d42;--pu:#6d597a;--ye:#f2cc8f;--line:rgba(43,45,66,.12);--mut:rgba(43,45,66,.65)}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--tx);font-family:'Instrument Sans',system-ui,sans-serif;line-height:1.55}
.wrap{max-width:1120px;margin:0 auto;padding:0 20px}
h1,h2,h3{font-family:'Fraunces',Georgia,serif;font-weight:600;line-height:1.2;margin:0}
.meta,.tag,.foot,.btn,.tr{font-family:'Space Grotesk',system-ui,sans-serif}
header{padding:48px 0 28px;border-bottom:1px solid var(--line)}
.top{display:flex;justify-content:space-between;gap:16px;align-items:flex-start;flex-wrap:wrap}
.eyebrow{font-family:'Space Grotesk',sans-serif;font-size:.8rem;letter-spacing:.12em;text-transform:uppercase;color:var(--pu);margin-bottom:10px}
h1{font-size:clamp(2rem,5vw,3.4rem)}h1 em{color:var(--pu);font-style:italic}
.btn{border:1.5px solid var(--pu);background:transparent;color:var(--pu);padding:8px 16px;border-radius:999px;cursor:pointer;font-size:.85rem;font-weight:500}
.btn:hover{background:var(--pu);color:#fff}
.summary{margin-top:24px;background:var(--ye);background:linear-gradient(135deg,rgba(242,204,143,.55),rgba(242,204,143,.25));border-left:5px solid var(--pu);border-radius:10px;padding:20px 24px;font-size:1.06rem;max-width:860px}
.summary b{font-family:'Fraunces',serif;display:block;margin-bottom:6px;color:var(--pu)}
section{padding:36px 0 8px}
h2{font-size:1.6rem;margin-bottom:18px}h2::after{content:"";display:block;width:48px;height:4px;background:var(--ye);margin-top:8px;border-radius:2px}
.grid{display:grid;gap:18px;grid-template-columns:repeat(auto-fit,minmax(290px,1fr))}
.card{position:relative;background:#fff;border:1px solid var(--line);border-radius:14px;padding:22px;display:flex;flex-direction:column;gap:10px;transition:.2s}
.card:hover{transform:translateY(-3px);box-shadow:0 10px 26px rgba(109,89,122,.16);border-color:var(--pu)}
.card.big{grid-column:span 2;background:linear-gradient(160deg,#fff,rgba(242,204,143,.18))}
.card.big h3{font-size:1.6rem}.card h3{font-size:1.2rem}
.card p{margin:0;color:var(--tx);font-size:.97rem;flex:1}
.stretch{color:inherit;text-decoration:none}.stretch::after{content:"";position:absolute;inset:0;border-radius:14px}
.tr{position:relative;z-index:2;font-size:.78rem;color:var(--pu);text-decoration:none;align-self:flex-start}.tr:hover{text-decoration:underline}
.meta{display:flex;flex-wrap:wrap;gap:6px 12px;font-size:.78rem;color:var(--mut);align-items:center}
.tag{background:var(--pu);color:#fff;padding:2px 10px;border-radius:999px;font-size:.72rem;font-weight:500}
.tag.alt{background:var(--ye);color:var(--tx)}.tag.small{flex:none}
ul.list{list-style:none;margin:0;padding:0;border-top:1px solid var(--line)}
ul.list li{border-bottom:1px solid var(--line)}
ul.list a{display:grid;grid-template-columns:auto 1fr auto;gap:14px;align-items:center;padding:12px 8px;color:inherit;text-decoration:none;border-radius:6px}
ul.list a:hover{background:rgba(242,204,143,.3)}ul.list .t{font-weight:500}
footer{margin-top:48px;padding:28px 0 40px;border-top:1px solid var(--line);font-size:.85rem;color:var(--mut)}
.foot a{color:var(--pu)}.foot p{margin:4px 0}
body.lang-en .pt{display:none}body:not(.lang-en) .en{display:none}
@media(max-width:700px){.card.big{grid-column:span 1}.card.big h3{font-size:1.3rem}
ul.list a{grid-template-columns:1fr;gap:4px}header{padding-top:32px}}
"""


def cmd_render(a):
    with open(a.data, encoding="utf-8") as f:
        d = json.load(f)
    date = d.get("date") or datetime.now().strftime("%d-%m-%Y")
    dt = datetime.strptime(date, "%d-%m-%Y")
    long = f"{DIAS[dt.weekday()]}, {dt.day} de {MESES[dt.month-1]} de {dt.year}"
    feat, sec = d.get("featured", []), d.get("secondary", [])
    summ = d.get("summary_pt") or d.get("summary") or ""
    summ_en = d.get("summary") or summ
    srcs = "".join(
        f'<p><a href="{E(s["url"])}" target="_blank" rel="noopener">{E(s["name"])}</a> — '
        f'{"✓ " + str(s.get("count", 0)) + " itens coletados" if s.get("status") == "ok" else "✗ indisponível nesta execução"}</p>'
        for s in d.get("sources", []))
    kind = "Retrospectiva" if d.get("mode") == "historico" else "Radar de IA"
    page = f'''<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pulse IA — {date}</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,500;0,9..144,600;1,9..144,500&family=Instrument+Sans:wght@400;500;600&family=Space+Grotesk:wght@400;500&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body>
<header><div class="wrap"><div class="top"><div>
<div class="eyebrow">{kind} · {E(long)}</div>
<h1>Pulse <em>IA</em> — {date.replace("-", "/")}</h1></div>
<button class="btn" id="lang" type="button">Ver original (EN)</button></div>
<div class="summary"><b>Resumo do dia</b><span class="pt">{E(summ)}</span><span class="en">{E(summ_en)}</span></div></div></header>
<main class="wrap">
<section><h2>Principais notícias</h2><div class="grid">{"".join(card(it, i == 0) for i, it in enumerate(feat))}</div></section>
<section><h2>Mais para acompanhar</h2><ul class="list">{"".join(row(it) for it in sec)}</ul></section>
</main>
<footer><div class="wrap foot"><p><b>Gerado em:</b> {E(d.get("generated_at") or datetime.now().strftime("%d/%m/%Y %H:%M"))}</p>
<p><b>Fontes utilizadas:</b></p>{srcs}
<p>Títulos e resumos traduzidos para português; use o botão no topo para ver o original.</p></div></footer>
<script>
var b=document.getElementById('lang');
b.onclick=function(){{var en=document.body.classList.toggle('lang-en');b.textContent=en?'Ver em português':'Ver original (EN)';}};
</script></body></html>'''
    outdir = a.outdir or os.getcwd()
    os.makedirs(outdir, exist_ok=True)
    path = os.path.abspath(os.path.join(outdir, f"pulse-ia-{date}.html"))
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    log(f"Painel gerado: {path} ({len(feat)} destaques, {len(sec)} secundárias)")
    if not a.no_open:
        log("Abrindo no navegador...")
        try:
            os.startfile(path) if hasattr(os, "startfile") else webbrowser.open("file://" + path)
        except Exception as e:
            log(f"Não foi possível abrir automaticamente: {e}", "WARN")


def main():
    p = argparse.ArgumentParser(description="Pulse IA")
    sp = p.add_subparsers(dest="cmd", required=True)
    f = sp.add_parser("fetch"); f.add_argument("--date"); f.add_argument("--out"); f.add_argument("--limit", type=int, default=30)
    r = sp.add_parser("render"); r.add_argument("--data", required=True); r.add_argument("--outdir"); r.add_argument("--no-open", action="store_true")
    a = p.parse_args()
    {"fetch": cmd_fetch, "render": cmd_render}[a.cmd](a)


if __name__ == "__main__":
    main()
