"""Generate standalone HTML for a CNPJ company site (same visual as worker_template)."""
from __future__ import annotations
import html as _html
import json
import re
import urllib.parse
from datetime import datetime

def _e(v: str) -> str:
    return _html.escape(str(v or ""))

def _tel_href(v: str) -> str:
    d = re.sub(r"\D", "", str(v or ""))
    if not d:
        return ""
    e164 = f"+{d}" if d.startswith("55") and len(d) >= 12 else f"+55{d}"
    return f"tel:{e164}"

def _wa_url(v: str) -> str:
    d = re.sub(r"\D", "", str(v or ""))
    if not d:
        return ""
    num = d if d.startswith("55") and len(d) >= 12 else f"55{d}"
    return f"https://wa.me/{num}"

def _fmt_tel(v: str) -> str:
    d = re.sub(r"\D", "", str(v or ""))
    if len(d) == 10:
        return f"({d[:2]}) {d[2:6]}-{d[6:]}"
    if len(d) == 11:
        return f"({d[:2]}) {d[2:7]}-{d[7:]}"
    return str(v or "Não informado")

_CSS_CLASSIC = """* { margin: 0; padding: 0; box-sizing: border-box; }
:root { --bg: #0a0f14; --bg-2: #0f1720; --panel: rgba(17, 24, 39, 0.78); --panel-2: rgba(255, 255, 255, 0.03); --stroke: rgba(255, 255, 255, 0.08); --text: #e5e7eb; --muted: #94a3b8; --white: #ffffff; --primary: #19c37d; --primary-2: #14a86c; --glow: rgba(25, 195, 125, 0.18); --shadow: 0 20px 60px rgba(0, 0, 0, 0.35); --radius-xl: 26px; --radius-lg: 20px; --radius-md: 16px; --container: 1180px; }
html { scroll-behavior: smooth; }
body { font-family: Arial, Helvetica, sans-serif; color: var(--text); background: radial-gradient(circle at top left, rgba(25,195,125,0.16), transparent 30%), radial-gradient(circle at bottom right, rgba(25,195,125,0.10), transparent 28%), linear-gradient(180deg, #091018 0%, #0a0f14 100%); min-height: 100vh; line-height: 1.6; }
a { color: var(--primary); text-decoration: none; transition: 0.2s ease; } a:hover { color: #58efb1; }
.container { width: 100%; max-width: var(--container); margin: 0 auto; padding: 0 20px; }
.topbar { position: sticky; top: 0; z-index: 100; background: rgba(8, 13, 18, 0.72); backdrop-filter: blur(14px); border-bottom: 1px solid rgba(255,255,255,0.05); }
.topbar-inner { min-height: 78px; display: flex; align-items: center; justify-content: space-between; gap: 20px; flex-wrap: wrap; }
.logo-block { display: flex; flex-direction: column; gap: 4px; padding: 16px 0; } .logo-block strong { color: var(--white); font-size: 18px; line-height: 1.2; letter-spacing: 0.2px; } .logo-block span { color: var(--muted); font-size: 13px; }
.nav { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; padding: 12px 0; } .nav a { color: var(--text); font-size: 14px; padding: 10px 12px; border-radius: 12px; } .nav a:hover { background: rgba(255,255,255,0.04); color: var(--white); }
.hero { position: relative; padding: 70px 0 30px; } .hero-grid { display: grid; grid-template-columns: 1.2fr 0.8fr; gap: 24px; align-items: stretch; }
.glass-card { background: var(--panel); border: 1px solid var(--stroke); box-shadow: var(--shadow); border-radius: var(--radius-xl); overflow: hidden; }
.hero-main { padding: 38px; position: relative; } .hero-main::before { content: ""; position: absolute; inset: 0; background: linear-gradient(135deg, rgba(25,195,125,0.07), transparent 45%); pointer-events: none; }
.badge { display: inline-flex; align-items: center; gap: 8px; padding: 9px 14px; border: 1px solid rgba(25,195,125,0.22); background: rgba(25,195,125,0.10); color: #9df5cf; border-radius: 999px; font-size: 13px; margin-bottom: 18px; }
.hero h1 { font-size: 42px; line-height: 1.08; color: var(--white); max-width: 820px; margin-bottom: 14px; } .hero p { font-size: 16px; color: var(--muted); max-width: 760px; }
.hero-actions { display: flex; gap: 14px; flex-wrap: wrap; margin-top: 26px; }
.btn { display: inline-flex; align-items: center; justify-content: center; min-height: 48px; padding: 0 18px; border-radius: 14px; font-weight: 700; font-size: 14px; border: 1px solid transparent; transition: 0.2s ease; }
.btn-primary { background: var(--primary); color: #052416; box-shadow: 0 8px 24px var(--glow); } .btn-primary:hover { background: var(--primary-2); color: #041b11; transform: translateY(-1px); }
.btn-secondary { background: rgba(255,255,255,0.03); border-color: rgba(255,255,255,0.08); color: var(--white); } .btn-secondary:hover { background: rgba(255,255,255,0.06); color: var(--white); }
.hero-side { padding: 26px; display: grid; gap: 14px; align-content: center; }
.mini-stat { border-radius: 18px; border: 1px solid rgba(255,255,255,0.07); background: var(--panel-2); padding: 16px 18px; } .mini-stat .label { display: block; color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; margin-bottom: 8px; } .mini-stat .value { display: block; color: var(--white); font-size: 18px; font-weight: 700; line-height: 1.35; }
section { padding: 24px 0; } .section-head { margin-bottom: 20px; } .section-title { color: var(--white); font-size: 30px; line-height: 1.15; margin-bottom: 10px; } .section-text { color: var(--muted); max-width: 850px; font-size: 15px; }
.grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 22px; } .grid-2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 22px; }
.card { background: var(--panel); border: 1px solid var(--stroke); border-radius: var(--radius-lg); box-shadow: var(--shadow); padding: 24px; } .card h3 { color: var(--white); font-size: 20px; margin-bottom: 14px; } .card p { color: var(--muted); font-size: 15px; }
.info-list { display: grid; gap: 12px; } .info-item { background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.05); border-radius: 15px; padding: 13px 14px; } .info-item strong { display: block; color: var(--white); font-size: 14px; margin-bottom: 3px; } .info-item span { display: block; color: var(--muted); font-size: 14px; word-break: break-word; }
.card-large { grid-column: span 2; } .card-full { grid-column: 1 / -1; }
.highlight-box { display: grid; gap: 12px; margin-top: 18px; } .highlight { display: flex; gap: 12px; align-items: flex-start; padding: 14px; border-radius: 16px; background: rgba(25,195,125,0.06); border: 1px solid rgba(25,195,125,0.12); } .highlight-dot { width: 10px; height: 10px; border-radius: 999px; background: var(--primary); box-shadow: 0 0 0 6px rgba(25,195,125,0.10); margin-top: 7px; flex-shrink: 0; } .highlight div { color: var(--muted); font-size: 14px; } .highlight div strong { color: var(--white); }
.footer { margin-top: 34px; border-top: 1px solid rgba(255,255,255,0.06); background: rgba(255,255,255,0.02); } .footer-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 22px; padding: 34px 0 20px; } .footer-col h4 { color: var(--white); font-size: 16px; margin-bottom: 12px; } .footer-col p, .footer-col a { color: var(--muted); font-size: 14px; } .footer-col a { display: block; margin-bottom: 8px; }
.copyright { padding: 0 0 28px; color: #6b7280; font-size: 13px; }
.legal-section { padding: 56px 0; } .legal-card { background: var(--panel); border: 1px solid var(--stroke); border-radius: 24px; box-shadow: var(--shadow); padding: 34px; } .legal-card h2 { color: var(--white); font-size: 24px; margin-bottom: 10px; } .legal-card p { color: var(--muted); font-size: 15px; margin-bottom: 16px; } .legal-card h3 { color: var(--white); font-size: 18px; margin: 22px 0 10px; }
@media (max-width: 980px) { .hero-grid, .grid-3, .grid-2, .footer-grid { grid-template-columns: 1fr; } .card-large, .card-full { grid-column: auto; } .hero h1 { font-size: 33px; } }
@media (max-width: 640px) { .hero-main, .hero-side, .card, .legal-card { padding: 22px; } .hero { padding-top: 34px; } .section-title { font-size: 25px; } .hero h1 { font-size: 28px; } .topbar-inner { align-items: flex-start; } }
.wa-btn { display: inline-flex; align-items: center; gap: 8px; margin-top: 14px; padding: 10px 20px; background: #25d366; color: #fff; font-size: 14px; font-weight: 700; border-radius: 50px; text-decoration: none; transition: background .2s, transform .15s; box-shadow: 0 4px 14px rgba(37,211,102,0.3); } .wa-btn:hover { background: #1ebe5b; transform: translateY(-1px); } .wa-btn-sm { margin-top: 10px; padding: 7px 14px; font-size: 13px; } .wa-icon { width: 20px; height: 20px; flex-shrink: 0; }
.wa-float { position: fixed; bottom: 24px; right: 24px; width: 56px; height: 56px; background: #25d366; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: #fff; box-shadow: 0 4px 20px rgba(37,211,102,0.4); z-index: 9999; transition: transform .2s, box-shadow .2s; text-decoration: none; } .wa-float:hover { transform: scale(1.1); box-shadow: 0 6px 28px rgba(37,211,102,0.55); } .wa-float svg { filter: drop-shadow(0 1px 2px rgba(0,0,0,0.15)); }"""

_CSS_PRO = """* { margin: 0; padding: 0; box-sizing: border-box; }
:root { --bg: #ffffff; --bg-2: #f8fafc; --panel: #ffffff; --panel-2: #f1f5f9; --stroke: #e2e8f0; --text: #334155; --muted: #64748b; --white: #0f172a; --primary: #2563eb; --primary-2: #1d4ed8; --glow: rgba(37, 99, 235, 0.12); --shadow: 0 1px 3px rgba(0,0,0,0.06), 0 6px 16px rgba(0,0,0,0.04); --radius-xl: 16px; --radius-lg: 12px; --radius-md: 8px; --container: 1100px; }
html { scroll-behavior: smooth; }
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; color: var(--text); background: var(--bg); min-height: 100vh; line-height: 1.7; }
a { color: var(--primary); text-decoration: none; transition: 0.2s ease; } a:hover { color: var(--primary-2); }
.container { width: 100%; max-width: var(--container); margin: 0 auto; padding: 0 24px; }
.topbar { position: sticky; top: 0; z-index: 100; background: rgba(255,255,255,0.92); backdrop-filter: blur(12px); border-bottom: 1px solid var(--stroke); }
.topbar-inner { min-height: 70px; display: flex; align-items: center; justify-content: space-between; gap: 20px; flex-wrap: wrap; }
.logo-block { display: flex; flex-direction: column; gap: 2px; padding: 14px 0; } .logo-block strong { color: var(--white); font-size: 17px; line-height: 1.3; font-weight: 700; } .logo-block span { color: var(--muted); font-size: 13px; }
.nav { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; padding: 12px 0; } .nav a { color: var(--text); font-size: 14px; padding: 8px 14px; border-radius: 8px; font-weight: 500; } .nav a:hover { background: var(--panel-2); color: var(--white); }
.hero { position: relative; padding: 56px 0 32px; } .hero-grid { display: grid; grid-template-columns: 1.2fr 0.8fr; gap: 28px; align-items: stretch; }
.glass-card { background: var(--panel); border: 1px solid var(--stroke); box-shadow: var(--shadow); border-radius: var(--radius-xl); overflow: hidden; }
.hero-main { padding: 40px; position: relative; } .hero-main::before { content: ""; position: absolute; inset: 0; background: linear-gradient(135deg, rgba(37,99,235,0.03), transparent 50%); pointer-events: none; }
.badge { display: inline-flex; align-items: center; gap: 8px; padding: 8px 16px; border: 1px solid #bfdbfe; background: #eff6ff; color: #1e40af; border-radius: 999px; font-size: 13px; font-weight: 600; margin-bottom: 20px; }
.hero h1 { font-size: 36px; line-height: 1.15; color: var(--white); max-width: 820px; margin-bottom: 16px; font-weight: 800; } .hero p { font-size: 16px; color: var(--muted); max-width: 760px; line-height: 1.7; }
.hero-actions { display: flex; gap: 12px; flex-wrap: wrap; margin-top: 28px; }
.btn { display: inline-flex; align-items: center; justify-content: center; min-height: 46px; padding: 0 22px; border-radius: 10px; font-weight: 600; font-size: 14px; border: 1px solid transparent; transition: 0.2s ease; cursor: pointer; }
.btn-primary { background: var(--primary); color: #ffffff; box-shadow: 0 2px 8px var(--glow); } .btn-primary:hover { background: var(--primary-2); transform: translateY(-1px); box-shadow: 0 4px 12px var(--glow); }
.btn-secondary { background: var(--panel); border-color: var(--stroke); color: var(--white); } .btn-secondary:hover { background: var(--panel-2); }
.hero-side { padding: 28px; display: grid; gap: 14px; align-content: center; }
.mini-stat { border-radius: 12px; border: 1px solid var(--stroke); background: var(--panel-2); padding: 16px 18px; } .mini-stat .label { display: block; color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: 0.08em; font-weight: 600; margin-bottom: 6px; } .mini-stat .value { display: block; color: var(--white); font-size: 16px; font-weight: 700; line-height: 1.4; }
section { padding: 28px 0; } .section-head { margin-bottom: 24px; } .section-title { color: var(--white); font-size: 26px; line-height: 1.2; margin-bottom: 8px; font-weight: 700; } .section-text { color: var(--muted); max-width: 850px; font-size: 15px; }
.grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; } .grid-2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 20px; }
.card { background: var(--panel); border: 1px solid var(--stroke); border-radius: var(--radius-lg); box-shadow: var(--shadow); padding: 24px; } .card h3 { color: var(--white); font-size: 18px; margin-bottom: 12px; font-weight: 700; } .card p { color: var(--muted); font-size: 15px; }
.info-list { display: grid; gap: 10px; } .info-item { background: var(--panel-2); border: 1px solid var(--stroke); border-radius: 10px; padding: 14px 16px; } .info-item strong { display: block; color: var(--white); font-size: 13px; font-weight: 600; margin-bottom: 2px; } .info-item span { display: block; color: var(--text); font-size: 14px; word-break: break-word; }
.card-large { grid-column: span 2; } .card-full { grid-column: 1 / -1; }
.highlight-box { display: grid; gap: 10px; margin-top: 16px; } .highlight { display: flex; gap: 12px; align-items: flex-start; padding: 14px; border-radius: 10px; background: #eff6ff; border: 1px solid #bfdbfe; } .highlight-dot { width: 8px; height: 8px; border-radius: 999px; background: var(--primary); box-shadow: 0 0 0 4px rgba(37,99,235,0.12); margin-top: 7px; flex-shrink: 0; } .highlight div { color: var(--text); font-size: 14px; } .highlight div strong { color: var(--white); }
.footer { margin-top: 40px; border-top: 1px solid var(--stroke); background: #f8fafc; } .footer-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 24px; padding: 36px 0 20px; } .footer-col h4 { color: var(--white); font-size: 15px; font-weight: 700; margin-bottom: 12px; } .footer-col p, .footer-col a { color: var(--muted); font-size: 14px; } .footer-col a { display: block; margin-bottom: 8px; }
.copyright { padding: 0 0 28px; color: #94a3b8; font-size: 13px; }
.legal-section { padding: 56px 0; } .legal-card { background: var(--panel); border: 1px solid var(--stroke); border-radius: 16px; box-shadow: var(--shadow); padding: 36px; } .legal-card h2 { color: var(--white); font-size: 28px; margin-bottom: 10px; font-weight: 800; } .legal-card p { color: var(--text); font-size: 15px; margin-bottom: 16px; } .legal-card h3 { color: var(--white); font-size: 17px; font-weight: 700; margin: 22px 0 10px; }
@media (max-width: 980px) { .hero-grid, .grid-3, .grid-2, .footer-grid { grid-template-columns: 1fr; } .card-large, .card-full { grid-column: auto; } .hero h1 { font-size: 28px; } }
@media (max-width: 640px) { .hero-main, .hero-side, .card, .legal-card { padding: 22px; } .hero { padding-top: 32px; } .section-title { font-size: 22px; } .hero h1 { font-size: 24px; } .topbar-inner { align-items: flex-start; } }
.wa-btn { display: inline-flex; align-items: center; gap: 8px; margin-top: 14px; padding: 10px 20px; background: #25d366; color: #fff; font-size: 14px; font-weight: 700; border-radius: 50px; text-decoration: none; transition: background .2s, transform .15s; box-shadow: 0 4px 14px rgba(37,211,102,0.3); } .wa-btn:hover { background: #1ebe5b; transform: translateY(-1px); } .wa-btn-sm { margin-top: 10px; padding: 7px 14px; font-size: 13px; } .wa-icon { width: 20px; height: 20px; flex-shrink: 0; }
.wa-float { position: fixed; bottom: 24px; right: 24px; width: 56px; height: 56px; background: #25d366; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: #fff; box-shadow: 0 4px 20px rgba(37,211,102,0.4); z-index: 9999; transition: transform .2s, box-shadow .2s; text-decoration: none; } .wa-float:hover { transform: scale(1.1); box-shadow: 0 6px 28px rgba(37,211,102,0.55); } .wa-float svg { filter: drop-shadow(0 1px 2px rgba(0,0,0,0.15)); }"""


def generate_site_html(empresa: dict, fbtoken: str = "", template: str = "professional") -> str:
    e = empresa
    end = e.get("endereco") or {}
    cont = e.get("contato") or {}
    is_pro = template == "professional"
    css = _CSS_PRO if is_pro else _CSS_CLASSIC
    year = datetime.now().year

    razao = _e(e.get("razaoSocial", ""))
    cnpj = _e(e.get("cnpj", ""))
    fantasia = _e(e.get("nomeFantasia", "Não informado"))
    abertura = _e(e.get("abertura", ""))
    situacao = _e(e.get("situacao", ""))
    nat_jur = _e(e.get("naturezaJuridica", ""))
    porte = _e(e.get("porte", ""))
    mei = _e(e.get("mei", "Não informado"))
    capital = _e(e.get("capitalSocial", ""))
    cnae = _e(e.get("cnaePrincipal", ""))

    logr = _e(end.get("logradouro", ""))
    num = _e(end.get("numero", "S/N"))
    compl = _e(end.get("complemento", ""))
    bairro = _e(end.get("bairro", ""))
    cidade = _e(end.get("cidade", ""))
    uf = _e(end.get("uf", ""))
    cep = _e(end.get("cep", ""))

    telefone = cont.get("telefone", "")
    email = _e(cont.get("email", ""))
    tel_display = _e(_fmt_tel(telefone))
    tel_href = _tel_href(telefone)

    tel_link = f'<a href="{_e(tel_href)}">{tel_display}</a>' if tel_href else tel_display
    wa_link = _wa_url(telefone)
    endereco_completo = f"{logr}, {num} - {bairro}, {cidade} - {uf}, {cep}"
    maps_url = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(endereco_completo)}"

    fb_meta = f'<meta name="facebook-domain-verification" content="{_e(fbtoken)}" />' if fbtoken else ""

    secs = e.get("atividadesSecundarias") or []
    if secs:
        items = "".join(f"<li style='margin:6px 0'>{_e(a)}</li>" for a in secs)
        ativ_sec_html = f'<ul style="margin-top:10px;padding-left:18px;color:var(--muted)">{items}</ul>'
    else:
        ativ_sec_html = '<p style="color:var(--muted);font-size:15px">Não informado</p>'

    desc_hero = ("Empresa regularmente constituída e registrada junto à Receita Federal do Brasil, dedicada a oferecer soluções e serviços com transparência, responsabilidade e compromisso com a excelência no atendimento aos nossos clientes e parceiros comerciais." if is_pro
                 else "Página institucional desenvolvida para apresentar informações cadastrais, meios de contato e estrutura básica da empresa com visual dark moderno, navegação elegante e layout profissional.")
    desc_quem = ("Somos uma empresa comprometida com a qualidade e a integridade em todas as nossas operações. Atuamos de forma ética e transparente, buscando sempre a satisfação dos nossos clientes e o desenvolvimento sustentável dos nossos negócios." if is_pro
                 else "Informações gerais e cadastrais exibidas de forma clara, com foco institucional e navegação simples.")
    desc_dados = ("Informações oficiais registradas junto aos órgãos competentes, disponibilizadas para consulta pública e verificação de conformidade empresarial." if is_pro
                  else "Informações institucionais para referência, contato e validação cadastral.")
    desc_contato = ("Entre em contato conosco através dos canais oficiais abaixo. Nossa equipe está à disposição para atendê-lo." if is_pro
                    else "Utilize os canais abaixo para contato direto.")

    jsonld = json.dumps({
        "@context": "https://schema.org",
        "@type": "LocalBusiness",
        "name": e.get("razaoSocial", ""),
        "taxID": e.get("cnpj", ""),
        "address": {
            "@type": "PostalAddress",
            "streetAddress": f"{end.get('logradouro','')}, {end.get('numero','')}",
            "addressLocality": end.get("cidade", ""),
            "addressRegion": end.get("uf", ""),
            "postalCode": end.get("cep", ""),
            "addressCountry": "BR",
        },
        "telephone": cont.get("telefone", ""),
        "email": cont.get("email", ""),
    }, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1.0"/>
<title>{razao} | CNPJ {cnpj}</title>
<meta name="description" content="Página institucional da empresa {razao} (CNPJ {cnpj})."/>
<meta name="robots" content="index, follow"/>
<meta name="company:cnpj" content="{cnpj}"/>
<meta name="company:registration_status" content="{situacao}"/>
{fb_meta}
<style>{css}</style>
<script type="application/ld+json">{jsonld}</script>
</head>
<body>
<header class="topbar"><div class="container topbar-inner">
<div class="logo-block"><strong>{razao}</strong><span>CNPJ {cnpj}</span></div>
<nav class="nav">
<a href="#quem-somos">Sobre</a>
<a href="#dados">Dados da empresa</a>
<a href="#contato">Contato</a>
<a href="#privacidade">Privacidade</a>
<a href="#termos">Termos</a>
</nav>
</div></header>

<main>
<section class="hero"><div class="container"><div class="hero-grid">
<div class="glass-card hero-main">
<div class="badge">Empresa ativa &bull; {porte} &bull; {cidade} / {uf}</div>
<h1>{razao}</h1>
<p>{desc_hero}</p>
<div class="hero-actions">
<a href="#dados" class="btn btn-primary">Ver dados cadastrais</a>
<a href="#contato" class="btn btn-secondary">Entrar em contato</a>
</div>
<div class="highlight-box">
<div class="highlight"><span class="highlight-dot"></span><div><strong>Situação cadastral:</strong> {situacao}</div></div>
<div class="highlight"><span class="highlight-dot"></span><div><strong>Data de abertura:</strong> {abertura}</div></div>
<div class="highlight"><span class="highlight-dot"></span><div><strong>Atividade principal:</strong> {cnae}</div></div>
</div>
</div>
<div class="glass-card hero-side">
<div class="mini-stat"><span class="label">CNPJ</span><span class="value">{cnpj}</span></div>
<div class="mini-stat"><span class="label">Situação</span><span class="value">{situacao}</span></div>
<div class="mini-stat"><span class="label">Abertura</span><span class="value">{abertura}</span></div>
<div class="mini-stat"><span class="label">Capital Social</span><span class="value">{capital}</span></div>
</div>
</div></div></section>

<section id="quem-somos"><div class="container">
<div class="section-head"><h2 class="section-title">Quem Somos</h2><p class="section-text">{desc_quem}</p></div>
<div class="grid-3">
<div class="card"><h3>Natureza Jurídica</h3><p>{nat_jur}</p></div>
<div class="card"><h3>Porte</h3><p>{porte}</p></div>
<div class="card"><h3>MEI</h3><p>{mei}</p></div>
</div>
</div></section>

<section id="dados"><div class="container">
<div class="section-head"><h2 class="section-title">Dados Cadastrais</h2><p class="section-text">{desc_dados}</p></div>
<div class="grid-2">
<div class="card"><h3>Identificação</h3><div class="info-list">
<div class="info-item"><strong>Razão social</strong><span>{razao}</span></div>
<div class="info-item"><strong>Nome fantasia</strong><span>{fantasia}</span></div>
<div class="info-item"><strong>CNPJ</strong><span>{cnpj}</span></div>
<div class="info-item"><strong>Situação</strong><span>{situacao}</span></div>
<div class="info-item"><strong>Data de abertura</strong><span>{abertura}</span></div>
</div></div>
<div class="card"><h3>Atividades</h3><div class="info-list">
<div class="info-item"><strong>CNAE principal</strong><span>{cnae}</span></div>
<div class="info-item"><strong>Atividades secundárias</strong><span>{ativ_sec_html}</span></div>
</div></div>
<div class="card card-large"><h3>Endereço</h3><div class="info-list">
<div class="info-item"><strong>Logradouro</strong><span>{logr}</span></div>
<div class="info-item"><strong>Número</strong><span>{num}</span></div>
<div class="info-item"><strong>Complemento</strong><span>{compl or '—'}</span></div>
<div class="info-item"><strong>Bairro</strong><span>{bairro}</span></div>
<div class="info-item"><strong>Cidade / UF</strong><span>{cidade} / {uf}</span></div>
<div class="info-item"><strong>CEP</strong><span>{cep}</span></div>
<div class="hero-actions" style="margin-top:16px"><a class="btn btn-secondary" href="{_e(maps_url)}" target="_blank" rel="noopener noreferrer">Ver no mapa</a></div>
</div></div>
<div class="card"><h3>Enquadramento</h3><div class="info-list">
<div class="info-item"><strong>Capital social</strong><span>{capital}</span></div>
<div class="info-item"><strong>Porte</strong><span>{porte}</span></div>
<div class="info-item"><strong>MEI</strong><span>{mei}</span></div>
</div></div>
</div>
</div></section>

<section id="contato"><div class="container">
<div class="section-head"><h2 class="section-title">Contato</h2><p class="section-text">{desc_contato}</p></div>
<div class="grid-3">
<div class="card"><h3>Telefone</h3><p>{tel_link}</p>{f'<a href="{_e(wa_link)}" target="_blank" rel="noopener noreferrer" class="wa-btn"><svg class="wa-icon" viewBox="0 0 24 24" fill="currentColor"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347z"/><path d="M12 0C5.373 0 0 5.373 0 12c0 2.625.846 5.059 2.284 7.034L.789 23.492a.5.5 0 00.611.611l4.458-1.495A11.945 11.945 0 0012 24c6.627 0 12-5.373 12-12S18.627 0 12 0zm0 22c-2.344 0-4.504-.796-6.222-2.133l-.436-.343-3.297 1.105 1.105-3.297-.343-.436A9.958 9.958 0 012 12C2 6.486 6.486 2 12 2s10 4.486 10 10-4.486 10-10 10z"/></svg>WhatsApp</a>' if wa_link else ''}</div>
<div class="card"><h3>E-mail</h3><p><a href="mailto:{email}">{email}</a></p></div>
<div class="card"><h3>Endereço</h3><p>{_e(endereco_completo)}</p><div class="hero-actions" style="margin-top:14px"><a class="btn btn-primary" href="{_e(maps_url)}" target="_blank" rel="noopener noreferrer">Abrir no Google Maps</a></div></div>
</div>
</div></section>
</main>

<section id="privacidade" class="legal-section"><div class="container"><div class="legal-card">
<h2>Política de Privacidade</h2>
<p>Última atualização: {datetime.now().strftime('%d de %B de %Y').replace('January','janeiro').replace('February','fevereiro').replace('March','março').replace('April','abril').replace('May','maio').replace('June','junho').replace('July','julho').replace('August','agosto').replace('September','setembro').replace('October','outubro').replace('November','novembro').replace('December','dezembro')}</p>
<h3>1. Coleta de informações</h3><p>Poderão ser coletadas informações fornecidas voluntariamente pelo visitante em eventuais contatos, além de dados técnicos básicos de navegação.</p>
<h3>2. Utilização das informações</h3><p>As informações poderão ser utilizadas para atendimento, retorno de solicitações e funcionamento técnico do ambiente.</p>
<h3>3. Compartilhamento</h3><p>Não há comercialização de dados pessoais. Eventual compartilhamento poderá ocorrer somente quando necessário ao cumprimento de obrigação legal.</p>
<h3>4. Segurança</h3><p>São adotadas medidas técnicas e organizacionais razoáveis para preservação da integridade e da segurança das informações.</p>
<h3>5. Contato</h3><p>Para assuntos relacionados a esta política, utilize os canais informados na seção de contato.</p>
</div></div></section>

<section id="termos" class="legal-section"><div class="container"><div class="legal-card">
<h2>Termos de Uso</h2>
<h3>1. Finalidade do site</h3><p>Este ambiente possui caráter institucional e informativo, com a finalidade de apresentar dados cadastrais e formas de contato.</p>
<h3>2. Uso adequado</h3><p>O usuário compromete-se a utilizar o site de forma lícita, ética e sem qualquer prática que possa comprometer a disponibilidade ou segurança.</p>
<h3>3. Atualização de conteúdo</h3><p>As informações exibidas podem ser atualizadas ou removidas a qualquer tempo, sem aviso prévio.</p>
<h3>4. Limitações</h3><p>O conteúdo deste site possui natureza institucional e informativa, não substituindo validações formais.</p>
</div></div></section>

<footer class="footer"><div class="container">
<div class="footer-grid">
<div class="footer-col"><h4>Localização</h4><p>{logr}, {num}<br/>{bairro}<br/>{cidade} - {uf}<br/>CEP {cep}</p></div>
<div class="footer-col"><h4>Contato Direto</h4>{tel_link}<br/><a href="mailto:{email}">{email}</a>{f'<br/><a href="{_e(wa_link)}" target="_blank" rel="noopener noreferrer" class="wa-btn wa-btn-sm"><svg class="wa-icon" viewBox="0 0 24 24" fill="currentColor"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347z"/><path d="M12 0C5.373 0 0 5.373 0 12c0 2.625.846 5.059 2.284 7.034L.789 23.492a.5.5 0 00.611.611l4.458-1.495A11.945 11.945 0 0012 24c6.627 0 12-5.373 12-12S18.627 0 12 0zm0 22c-2.344 0-4.504-.796-6.222-2.133l-.436-.343-3.297 1.105 1.105-3.297-.343-.436A9.958 9.958 0 012 12C2 6.486 6.486 2 12 2s10 4.486 10 10-4.486 10-10 10z"/></svg>WhatsApp</a>' if wa_link else ''}<p class="top-space">CNPJ {cnpj}</p></div>
<div class="footer-col"><h4>Legal</h4><a href="#privacidade">Política de Privacidade</a><a href="#termos">Termos de Uso</a></div>
</div>
<div class="copyright">&copy; {year} {razao}. Todos os direitos reservados.</div>
</div></footer>
{f'<a href="{_e(wa_link)}" target="_blank" rel="noopener noreferrer" class="wa-float" aria-label="WhatsApp"><svg viewBox="0 0 24 24" fill="currentColor" width="28" height="28"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347z"/><path d="M12 0C5.373 0 0 5.373 0 12c0 2.625.846 5.059 2.284 7.034L.789 23.492a.5.5 0 00.611.611l4.458-1.495A11.945 11.945 0 0012 24c6.627 0 12-5.373 12-12S18.627 0 12 0zm0 22c-2.344 0-4.504-.796-6.222-2.133l-.436-.343-3.297 1.105 1.105-3.297-.343-.436A9.958 9.958 0 012 12C2 6.486 6.486 2 12 2s10 4.486 10 10-4.486 10-10 10z"/></svg></a>' if wa_link else ''}
</body>
</html>"""
