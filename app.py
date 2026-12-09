"""Domain Manager — ferramenta standalone para gerar sites CNPJ via Render + GitHub."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
import sqlite3
import time
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from consulta_cnpj_pdf import consultar_cnpj as _infosimples_query, PDFComprovante, limpar_cnpj
from site_html import generate_site_html

INFOSIMPLES_TOKEN: str = os.environ.get("INFOSIMPLES_TOKEN", "")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("domain-manager")

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "domain_manager.db"

RENDER_API = "https://api.render.com/v1"
GITHUB_API = "https://api.github.com"

# ---------------------------------------------------------------------------
# SQLite
# ---------------------------------------------------------------------------
def _get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def _init_db():
    conn = _get_db()
    need_recreate = False
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(sites)").fetchall()]
        if "domain" in cols and "render_id" not in cols:
            need_recreate = True
        if cols and "html_content" not in cols and "render_id" in cols:
            try:
                conn.execute("ALTER TABLE sites ADD COLUMN html_content TEXT DEFAULT ''")
                conn.commit()
            except Exception:
                pass
    except Exception:
        pass
    if need_recreate:
        conn.execute("ALTER TABLE sites RENAME TO _sites_old")
        conn.commit()
        log.info("Migrated old sites table to _sites_old")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS sites (
            slug         TEXT PRIMARY KEY,
            cnpj         TEXT NOT NULL DEFAULT '',
            fbtoken      TEXT DEFAULT '',
            empresa_json TEXT DEFAULT '',
            template     TEXT DEFAULT 'professional',
            source       TEXT DEFAULT 'manual',
            github_repo  TEXT DEFAULT '',
            render_id    TEXT DEFAULT '',
            render_url   TEXT DEFAULT '',
            html_content TEXT DEFAULT '',
            updated_at   REAL DEFAULT (unixepoch())
        );
        CREATE TABLE IF NOT EXISTS config (
            key   TEXT PRIMARY KEY,
            value TEXT DEFAULT ''
        );
    """)
    _load_persisted_config(conn)
    conn.close()

def _load_persisted_config(conn):
    global DEPLOY_CONFIG, SMS_CONFIG, INFOSIMPLES_TOKEN
    rows = conn.execute("SELECT key, value FROM config").fetchall()
    for r in rows:
        k, v = r["key"], r["value"]
        if k.startswith("deploy."):
            DEPLOY_CONFIG[k.replace("deploy.", "")] = v
        elif k.startswith("sms."):
            SMS_CONFIG[k.replace("sms.", "")] = v
        elif k == "infosimples.token":
            INFOSIMPLES_TOKEN = v
    env_map = {
        "DEPLOY_GITHUB_PAT": ("deploy", "github_pat"),
        "DEPLOY_GITHUB_USER": ("deploy", "github_user"),
        "DEPLOY_RENDER_KEY": ("deploy", "render_key"),
        "DEPLOY_RENDER_OWNER": ("deploy", "render_owner"),
        "SMS_RUSH_TOKEN": ("sms", "rushToken"),
        "SMS_24H_TOKEN": ("sms", "token24"),
        "INFOSIMPLES_TOKEN": ("infosimples", "token"),
    }
    for env_name, (prefix, key) in env_map.items():
        val = os.environ.get(env_name, "")
        if not val:
            continue
        if prefix == "deploy":
            DEPLOY_CONFIG.setdefault(key, val)
        elif prefix == "sms":
            SMS_CONFIG.setdefault(key, val)
        elif prefix == "infosimples":
            INFOSIMPLES_TOKEN = INFOSIMPLES_TOKEN or val
    global RENDER_ACCOUNTS
    idx = 2
    while True:
        rk = os.environ.get(f"RENDER_KEY_{idx}", "")
        ro = os.environ.get(f"RENDER_OWNER_{idx}", "")
        if not rk or not ro:
            break
        RENDER_ACCOUNTS.append({"key": rk, "owner": ro})
        idx += 1

def _save_config(prefix: str, data: dict):
    conn = _get_db()
    for k, v in data.items():
        if v:
            conn.execute("INSERT INTO config (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=?",
                         (f"{prefix}.{k}", str(v), str(v)))
    conn.commit()
    conn.close()

# ---------------------------------------------------------------------------
# CNPJ Lookup
# ---------------------------------------------------------------------------
async def _suplementar_endereco_fields(result: dict, digits: str):
    """Se o resultado nao tem logradouro, busca em CNPJA/ReceitaWS."""
    ni = "Não informado"
    if result.get("logradouro") and result["logradouro"] != ni:
        return
    headers = {"accept": "application/json", "user-agent": "Mozilla/5.0"}
    async with httpx.AsyncClient(timeout=15.0) as c:
        try:
            r = await c.get(f"https://open.cnpja.com/office/{digits}", headers=headers)
            if r.status_code == 200:
                addr = (r.json().get("address") or {})
                if addr.get("street"):
                    result["logradouro"] = addr["street"]
                    result["numero"] = addr.get("number") or "S/N"
                    result["complemento"] = addr.get("details") or ""
                    result["bairro"] = addr.get("district") or result.get("bairro", ni)
                    result["cidade"] = addr.get("city") or result.get("cidade", ni)
                    result["uf"] = addr.get("state") or result.get("uf", ni)
                    result["cep"] = addr.get("zip") or result.get("cep", ni)
                    return
        except Exception:
            pass
        try:
            r = await c.get(f"https://www.receitaws.com.br/v1/cnpj/{digits}", headers=headers)
            if r.status_code == 200:
                d = r.json()
                if d.get("logradouro"):
                    result["logradouro"] = d["logradouro"]
                    result["numero"] = d.get("numero") or "S/N"
                    result["complemento"] = d.get("complemento") or ""
                    result["bairro"] = d.get("bairro") or result.get("bairro", ni)
                    result["cidade"] = d.get("municipio") or result.get("cidade", ni)
                    result["uf"] = d.get("uf") or result.get("uf", ni)
                    result["cep"] = d.get("cep") or result.get("cep", ni)
                    return
        except Exception:
            pass


async def fetch_cnpj(digits: str) -> dict:
    """Busca CNPJ em BrasilAPI → CNPJA → ReceitaWS (fallback chain)."""
    headers = {"accept": "application/json", "user-agent": "Mozilla/5.0"}
    ni = "Não informado"
    result = None

    async with httpx.AsyncClient(timeout=15.0) as c:
        # BrasilAPI
        try:
            r = await c.get(f"https://brasilapi.com.br/api/cnpj/v1/{digits}", headers=headers)
            if r.status_code == 200:
                d = r.json()
                logr = " ".join(filter(None, [d.get("descricao_tipo_de_logradouro"), d.get("logradouro")]))
                tel = d.get("ddd_telefone_1") or d.get("ddd_telefone_2") or ""
                cnae = ""
                if d.get("cnae_fiscal") and d.get("cnae_fiscal_descricao"):
                    cnae = f"{d['cnae_fiscal']} - {d['cnae_fiscal_descricao']}"
                result = {
                    "razao_social": d.get("razao_social") or ni,
                    "nome_fantasia": d.get("nome_fantasia") or ni,
                    "situacao": d.get("descricao_situacao_cadastral") or ni,
                    "abertura": d.get("data_inicio_atividade") or ni,
                    "natureza_juridica": d.get("natureza_juridica") or ni,
                    "porte": d.get("descricao_porte") or d.get("porte") or ni,
                    "capital_social": str(d.get("capital_social") or ni),
                    "cnae_principal": cnae or ni,
                    "logradouro": logr or ni,
                    "numero": d.get("numero") or "S/N",
                    "complemento": d.get("complemento") or "",
                    "bairro": d.get("bairro") or ni,
                    "cidade": d.get("municipio") or ni,
                    "uf": d.get("uf") or ni,
                    "cep": d.get("cep") or ni,
                    "telefone": tel,
                    "email": d.get("email") or ni,
                }
        except Exception:
            pass

        if not result:
            # CNPJA
            try:
                r = await c.get(f"https://open.cnpja.com/office/{digits}", headers=headers)
                if r.status_code == 200:
                    d = r.json()
                    addr = d.get("address") or {}
                    comp = d.get("company") or {}
                    phones = d.get("phones") or []
                    emails = d.get("emails") or []
                    tel = f"{phones[0].get('area','')}{phones[0].get('number','')}" if phones else ""
                    email = emails[0].get("address", ni) if emails else ni
                    ma = d.get("mainActivity") or {}
                    cnae = f"{ma.get('id','')} - {ma.get('text','')}" if ma.get("text") else ni
                    result = {
                        "razao_social": comp.get("name") or ni,
                        "nome_fantasia": d.get("alias") or ni,
                        "situacao": (d.get("status") or {}).get("text") or ni,
                        "abertura": d.get("founded") or ni,
                        "natureza_juridica": (comp.get("nature") or {}).get("text") or ni,
                        "porte": (comp.get("size") or {}).get("text") or ni,
                        "capital_social": str(comp.get("equity") or ni),
                        "cnae_principal": cnae,
                        "logradouro": addr.get("street") or ni,
                        "numero": addr.get("number") or "S/N",
                        "complemento": addr.get("details") or "",
                        "bairro": addr.get("district") or ni,
                        "cidade": addr.get("city") or ni,
                        "uf": addr.get("state") or ni,
                        "cep": addr.get("zip") or ni,
                        "telefone": tel,
                        "email": email,
                    }
            except Exception:
                pass

        if not result:
            # ReceitaWS
            try:
                r = await c.get(f"https://www.receitaws.com.br/v1/cnpj/{digits}", headers=headers)
                if r.status_code == 200:
                    d = r.json()
                    if d.get("status") == "OK" or d.get("razao_social"):
                        pa = (d.get("atividade_principal") or [{}])[0] if d.get("atividade_principal") else {}
                        cnae = f"{pa.get('code','')} - {pa.get('text','')}" if pa.get("text") else ni
                        result = {
                            "razao_social": d.get("nome") or ni,
                            "nome_fantasia": d.get("fantasia") or ni,
                            "situacao": d.get("situacao") or ni,
                            "abertura": d.get("abertura") or ni,
                            "natureza_juridica": d.get("natureza_juridica") or ni,
                            "porte": d.get("porte") or ni,
                            "capital_social": str(d.get("capital_social") or ni),
                            "cnae_principal": cnae,
                            "logradouro": d.get("logradouro") or ni,
                            "numero": d.get("numero") or "S/N",
                            "complemento": d.get("complemento") or "",
                            "bairro": d.get("bairro") or ni,
                            "cidade": d.get("municipio") or ni,
                            "uf": d.get("uf") or ni,
                            "cep": d.get("cep") or ni,
                            "telefone": d.get("telefone") or "",
                            "email": d.get("email") or ni,
                        }
            except Exception:
                pass

    if not result:
        raise HTTPException(status_code=502, detail="Nenhum provedor de CNPJ respondeu.")

    await _suplementar_endereco_fields(result, digits)
    return result


def slugify(text: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", text.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:60] or "site"

def _build_empresa_json(fields: dict, digits: str) -> str:
    ni = "Não informado"
    v = lambda k, d="": (str(fields.get(k) or "").strip()) or d
    cnpj_fmt = f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}" if len(digits) == 14 else digits
    emp = {
        "cnpj": cnpj_fmt,
        "razaoSocial": v("razao_social", ni), "nomeFantasia": v("nome_fantasia", ni),
        "abertura": v("abertura", ni), "situacao": v("situacao", "Ativa"),
        "naturezaJuridica": v("natureza_juridica", ni), "porte": v("porte", ni),
        "mei": ni, "capitalSocial": v("capital_social", ni),
        "cnaePrincipal": v("cnae_principal", ni), "atividadesSecundarias": [],
        "endereco": {
            "logradouro": v("logradouro", ni), "numero": v("numero", "S/N"),
            "complemento": v("complemento"), "bairro": v("bairro", ni),
            "cidade": v("cidade", ni), "uf": v("uf", ni), "cep": v("cep", ni),
        },
        "contato": {"telefone": v("telefone", ni), "email": v("email", ni)},
    }
    return json.dumps(emp, ensure_ascii=False)

# ---------------------------------------------------------------------------
# Deploy config (Render + GitHub)
# ---------------------------------------------------------------------------
DEPLOY_CONFIG: dict = {}
RENDER_ACCOUNTS: list = []

def _gh_headers() -> dict:
    pat = DEPLOY_CONFIG.get("github_pat", "")
    if not pat:
        raise HTTPException(400, "GitHub PAT não configurado.")
    return {"Authorization": f"Bearer {pat}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"}

def _render_headers(key: str = "") -> dict:
    key = key or DEPLOY_CONFIG.get("render_key", "")
    if not key:
        raise HTTPException(400, "Render API Key não configurada.")
    return {"Authorization": f"Bearer {key}", "Accept": "application/json",
            "Content-Type": "application/json"}

def _get_render_accounts() -> list:
    accounts = []
    primary_key = DEPLOY_CONFIG.get("render_key", "")
    primary_owner = DEPLOY_CONFIG.get("render_owner", "")
    if primary_key and primary_owner:
        accounts.append({"key": primary_key, "owner": primary_owner})
    for acct in RENDER_ACCOUNTS:
        if acct.get("key") and acct.get("owner"):
            if not any(a["key"] == acct["key"] for a in accounts):
                accounts.append(acct)
    return accounts

async def _trigger_render_deploy(render_id: str):
    """Trigger a manual deploy on a Render service, trying all accounts."""
    accounts = _get_render_accounts()
    async with httpx.AsyncClient(timeout=30) as c:
        for acct in accounts:
            headers = _render_headers(acct["key"])
            r = await c.post(f"{RENDER_API}/services/{render_id}/deploys",
                             headers=headers, json={"clearCache": "do_not_clear"})
            if r.status_code in (200, 201):
                log.info("Deploy triggered on %s via account %s", render_id, acct["owner"][:12])
                return r.json()
            log.debug("Deploy trigger failed on account %s: %s", acct["owner"][:12], r.status_code)
    log.warning("Could not trigger deploy for %s on any account", render_id)

async def gh_create_repo(name: str) -> dict:
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{GITHUB_API}/user/repos", headers=_gh_headers(),
                         json={"name": name, "private": False, "auto_init": False})
        if r.status_code == 422:
            user = DEPLOY_CONFIG.get("github_user", "")
            r2 = await c.get(f"{GITHUB_API}/repos/{user}/{name}", headers=_gh_headers())
            if r2.status_code == 200:
                return r2.json()
        d = r.json()
        if r.status_code not in (200, 201):
            raise HTTPException(500, f"Criar repo GitHub falhou: {d.get('message', r.status_code)}")
        return d

async def gh_push_file(repo_full: str, path: str, content: str, message: str) -> dict:
    encoded = base64.b64encode(content.encode()).decode()
    url = f"{GITHUB_API}/repos/{repo_full}/contents/{path}"
    async with httpx.AsyncClient(timeout=30) as c:
        existing = await c.get(url, headers=_gh_headers())
        payload: dict = {"message": message, "content": encoded}
        if existing.status_code == 200:
            payload["sha"] = existing.json().get("sha")
        r = await c.put(url, headers=_gh_headers(), json=payload)
        d = r.json()
        if r.status_code not in (200, 201):
            raise HTTPException(500, f"Push GitHub falhou: {d.get('message', r.status_code)}")
        return d

async def gh_delete_repo(repo_full: str):
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.delete(f"{GITHUB_API}/repos/{repo_full}", headers=_gh_headers())
        return r.status_code in (204, 404)

async def render_create_site(name: str, repo_url: str) -> dict:
    accounts = _get_render_accounts()
    if not accounts:
        raise HTTPException(400, "Nenhuma conta Render configurada.")
    async with httpx.AsyncClient(timeout=30) as c:
        for acct in accounts:
            headers = _render_headers(acct["key"])
            r = await c.post(f"{RENDER_API}/services", headers=headers, json={
                "type": "static_site", "name": name, "ownerId": acct["owner"],
                "repo": repo_url, "branch": "main", "autoDeploy": "yes",
                "serviceDetails": {
                    "buildCommand": "echo 'Static site ready'",
                    "publishPath": ".",
                },
            })
            d = r.json()
            if r.status_code in (200, 201):
                log.info("Site criado na conta %s", acct["owner"][:12])
                return d
            msg = d.get("message") or d.get("error") or str(d)
            if "limited to" in msg.lower() or "limit" in msg.lower():
                log.warning("Conta %s cheia, tentando próxima...", acct["owner"][:12])
                continue
            raise HTTPException(500, f"Render falhou: {msg}")
    freed_acct = await _find_and_delete_oldest_site()
    if not freed_acct:
        raise HTTPException(500, "Todas as contas Render estão cheias e não foi possível liberar espaço.")
    headers = _render_headers(freed_acct["key"])
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{RENDER_API}/services", headers=headers, json={
            "type": "static_site", "name": name, "ownerId": freed_acct["owner"],
            "repo": repo_url, "branch": "main", "autoDeploy": "yes",
            "serviceDetails": {
                "buildCommand": "echo 'Static site ready'",
                "publishPath": ".",
            },
        })
        d = r.json()
        if r.status_code in (200, 201):
            log.info("Site criado na conta %s após liberar espaço", freed_acct["owner"][:12])
            return d
        msg = d.get("message") or d.get("error") or str(d)
        raise HTTPException(500, f"Render falhou após liberar espaço: {msg}")

async def render_delete_service(service_id: str):
    accounts = _get_render_accounts()
    async with httpx.AsyncClient(timeout=30) as c:
        for acct in accounts:
            headers = _render_headers(acct["key"])
            r = await c.delete(f"{RENDER_API}/services/{service_id}", headers=headers)
            if r.status_code in (200, 204):
                log.info("Service %s deleted via account %s", service_id, acct["owner"][:12])
                return True
            if r.status_code == 404:
                continue
        return True

DOMAIN_MANAGER_SERVICE_ID = "srv-dc78c5p5efls73fj7mjg"

async def _find_and_delete_oldest_site():
    """When all accounts are full, find the oldest static site, delete it (Render + GitHub), and return the freed account."""
    accounts = _get_render_accounts()
    oldest_svc = None
    oldest_acct = None
    oldest_time = None

    async with httpx.AsyncClient(timeout=30) as c:
        for acct in accounts:
            headers = _render_headers(acct["key"])
            cursor = ""
            while True:
                url = f"{RENDER_API}/services?type=static_site&limit=100"
                if cursor:
                    url += f"&cursor={cursor}"
                r = await c.get(url, headers=headers)
                if r.status_code != 200:
                    break
                items = r.json()
                if not items:
                    break
                for item in items:
                    svc = item.get("service") or item
                    svc_id = svc.get("id", "")
                    if svc_id == DOMAIN_MANAGER_SERVICE_ID:
                        continue
                    created = svc.get("createdAt", "")
                    if oldest_time is None or created < oldest_time:
                        oldest_time = created
                        oldest_svc = svc
                        oldest_acct = acct
                if len(items) < 100:
                    break
                last = items[-1]
                cursor_svc = last.get("service") or last
                cursor = cursor_svc.get("cursor") or cursor_svc.get("id", "")
                if not cursor:
                    break

    if not oldest_svc:
        return None

    svc_id = oldest_svc.get("id", "")
    svc_name = oldest_svc.get("name", "")
    log.info("Deleting oldest service: %s (%s) created %s", svc_name, svc_id, oldest_time)

    headers = _render_headers(oldest_acct["key"])
    async with httpx.AsyncClient(timeout=30) as c:
        await c.delete(f"{RENDER_API}/services/{svc_id}", headers=headers)

    github_user = DEPLOY_CONFIG.get("github_user", "")
    if github_user and svc_name:
        await gh_delete_repo(f"{github_user}/{svc_name}")

    conn = _get_db()
    conn.execute("DELETE FROM sites WHERE render_id = ?", (svc_id,))
    conn.commit()
    conn.close()

    log.info("Oldest site deleted, freed slot on account %s", oldest_acct["owner"][:12])
    return oldest_acct

# ---------------------------------------------------------------------------
# FastAPI
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    _init_db()
    log.info("Domain Manager iniciado em http://localhost:5050")
    yield

app = FastAPI(title="Domain Manager", lifespan=lifespan)

# -- CNPJ --
@app.get("/api/cnpj/{cnpj}")
async def api_cnpj(cnpj: str):
    digits = re.sub(r"\D", "", cnpj)
    if len(digits) != 14:
        raise HTTPException(400, "CNPJ precisa ter 14 dígitos.")
    fields = await fetch_cnpj(digits)
    slug = slugify(fields.get("razao_social") or "")
    return {"fields": fields, "slug": slug}

# -- Deploy config (Render + GitHub) --
@app.post("/api/deploy/config")
async def api_deploy_config_set(req: Request):
    global DEPLOY_CONFIG
    body = await req.json()
    clean = {k: v for k, v in body.items() if v and "***" not in str(v)}
    if clean:
        DEPLOY_CONFIG.update(clean)
        _save_config("deploy", clean)
    return {"ok": True}

@app.get("/api/deploy/config")
async def api_deploy_config_get():
    return {
        "render_key": ("***" + DEPLOY_CONFIG.get("render_key", "")[-4:]) if DEPLOY_CONFIG.get("render_key") else "",
        "render_owner": DEPLOY_CONFIG.get("render_owner", ""),
        "github_pat": ("***" + DEPLOY_CONFIG.get("github_pat", "")[-4:]) if DEPLOY_CONFIG.get("github_pat") else "",
        "github_user": DEPLOY_CONFIG.get("github_user", ""),
        "configured": bool(DEPLOY_CONFIG.get("render_key") and DEPLOY_CONFIG.get("github_pat")),
    }

@app.get("/api/deploy/test")
async def api_deploy_test():
    results = {"github": False, "render": False, "github_detail": "", "render_detail": ""}
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.get(f"{GITHUB_API}/user", headers=_gh_headers())
            if r.status_code == 200:
                results["github"] = True
                results["github_user"] = r.json().get("login", "")
                results["github_detail"] = f"OK — {results['github_user']}"
                DEPLOY_CONFIG["github_user"] = results["github_user"]
            else:
                results["github_detail"] = f"Erro {r.status_code}"
    except Exception as e:
        results["github_detail"] = str(e)
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.get(f"{RENDER_API}/owners", headers=_render_headers())
            if r.status_code == 200:
                results["render"] = True
                results["render_detail"] = "OK"
            else:
                results["render_detail"] = f"Erro {r.status_code}"
    except Exception as e:
        results["render_detail"] = str(e)
    return results

# -- Render services management --
@app.get("/api/render/services")
async def api_render_services():
    if not DEPLOY_CONFIG.get("render_key"):
        raise HTTPException(400, "Render API Key não configurada.")
    owner = DEPLOY_CONFIG.get("render_owner", "")
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(f"{RENDER_API}/services", headers=_render_headers(),
                        params={"ownerId": owner, "limit": "50"})
        if r.status_code != 200:
            raise HTTPException(500, f"Render API erro: {r.status_code}")
        items = r.json()
    result = []
    for item in items:
        svc = item.get("service") or item
        result.append({
            "id": svc.get("id", ""),
            "name": svc.get("name", ""),
            "type": svc.get("type", ""),
            "created": svc.get("createdAt", ""),
            "suspended": svc.get("suspended", ""),
        })
    return result

@app.post("/api/render/services/delete")
async def api_render_service_delete(req: Request):
    body = await req.json()
    service_id = body.get("service_id", "")
    repo_name = body.get("repo_name", "")
    if not service_id:
        raise HTTPException(400, "service_id obrigatório.")
    ok = await render_delete_service(service_id)
    gh_deleted = False
    if repo_name and DEPLOY_CONFIG.get("github_pat"):
        gh_user = DEPLOY_CONFIG.get("github_user", "")
        if gh_user:
            await gh_delete_repo(f"{gh_user}/{repo_name}")
            gh_deleted = True
    conn = _get_db()
    conn.execute("DELETE FROM sites WHERE render_id=?", (service_id,))
    conn.commit()
    conn.close()
    return {"ok": ok, "gh_deleted": gh_deleted}

# -- Sites --
@app.get("/api/sites")
async def api_sites():
    conn = _get_db()
    rows = conn.execute("SELECT * FROM sites ORDER BY updated_at DESC").fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        emp = {}
        try:
            emp = json.loads(d.get("empresa_json") or "{}")
        except Exception:
            pass
        d["razao_social"] = emp.get("razaoSocial") or ""
        d["telefone"] = (emp.get("contato") or {}).get("telefone") or ""
        d["email"] = (emp.get("contato") or {}).get("email") or ""
        d["logradouro"] = (emp.get("endereco") or {}).get("logradouro") or ""
        d["numero"] = (emp.get("endereco") or {}).get("numero") or ""
        d["bairro"] = (emp.get("endereco") or {}).get("bairro") or ""
        d["cidade"] = (emp.get("endereco") or {}).get("cidade") or ""
        d["uf"] = (emp.get("endereco") or {}).get("uf") or ""
        d["cep"] = (emp.get("endereco") or {}).get("cep") or ""
        d["url"] = d.get("render_url") or f"/site/{d.get('slug', '')}"
        result.append(d)
    return result

@app.post("/api/sites/publish")
async def api_site_publish(req: Request):
    body = await req.json()
    digits = re.sub(r"\D", "", body.get("cnpj") or "")
    if len(digits) != 14:
        raise HTTPException(400, "CNPJ inválido.")
    fields = body.get("fields") or {}
    template = body.get("template") or "professional"
    metatag = (body.get("metatag") or "").strip()
    slug = (body.get("slug") or "").strip().lower()
    if not slug:
        slug = slugify(fields.get("razao_social") or digits)
    slug = re.sub(r"[^a-z0-9-]", "", slug)[:60] or "site"

    fbtoken = ""
    if metatag:
        m = re.search(r'content=["\']([A-Za-z0-9_-]+)["\']', metatag)
        fbtoken = m.group(1) if m else metatag.strip()

    if not DEPLOY_CONFIG.get("github_pat"):
        raise HTTPException(400, "Configure GitHub PAT na aba Config.")

    empresa_json = _build_empresa_json(fields, digits)
    empresa = json.loads(empresa_json)
    html_content = generate_site_html(empresa, fbtoken, template)
    readme = f"# {empresa.get('razaoSocial', slug)}\n\nSite institucional — CNPJ {empresa.get('cnpj', digits)}\n"

    gh_user = DEPLOY_CONFIG.get("github_user", "")
    repo_name = slug
    repo_full = f"{gh_user}/{repo_name}"

    repo = await gh_create_repo(repo_name)
    await gh_push_file(repo_full, "index.html", html_content, f"publish {slug}")
    await gh_push_file(repo_full, "README.md", readme, "add README")

    conn = _get_db()
    existing = conn.execute("SELECT render_id, render_url FROM sites WHERE slug=?", (slug,)).fetchone()

    render_id = ""
    render_url = ""
    is_update = False
    if existing and existing["render_id"]:
        render_id = existing["render_id"]
        render_url = existing["render_url"] or ""
        is_update = True
    else:
        repo_url = f"https://github.com/{repo_full}"
        svc = await render_create_site(repo_name, repo_url)
        svc_data = svc.get("service") or svc
        render_id = svc_data.get("id", "")
        svc_details = svc_data.get("serviceDetails") or {}
        real_url = svc_details.get("url", "")
        render_slug = svc_data.get("slug", repo_name)
        render_url = real_url or f"https://{render_slug}.onrender.com"

    if is_update and render_id:
        await _trigger_render_deploy(render_id)

    conn.execute("""
        INSERT INTO sites (slug, cnpj, fbtoken, empresa_json, template, source, github_repo, render_id, render_url, html_content, updated_at)
        VALUES (?, ?, ?, ?, ?, 'manual', ?, ?, ?, ?, ?)
        ON CONFLICT(slug) DO UPDATE SET cnpj=excluded.cnpj, fbtoken=excluded.fbtoken,
            empresa_json=excluded.empresa_json, template=excluded.template,
            github_repo=excluded.github_repo, render_id=excluded.render_id,
            render_url=excluded.render_url, html_content=excluded.html_content,
            updated_at=excluded.updated_at
    """, (slug, digits, fbtoken, empresa_json, template, repo_full, render_id, render_url, html_content, time.time()))
    conn.commit()
    conn.close()

    if render_url and render_id:
        asyncio.create_task(_wait_deploy_and_scrape(render_id, render_url, fbtoken))

    return {"ok": True, "url": render_url, "slug": slug, "github_repo": repo_full,
            "render_id": render_id, "token": fbtoken,
            "message": f"Site publicado em {render_url}"}

async def _wait_deploy_and_scrape(render_id: str, render_url: str, fbtoken: str):
    """Wait for Render deploy to go live, then force Facebook to re-scrape the URL."""
    accounts = _get_render_accounts()
    try:
        for attempt in range(30):
            await asyncio.sleep(10)
            async with httpx.AsyncClient(timeout=15) as c:
                for acct in accounts:
                    headers = _render_headers(acct["key"])
                    r = await c.get(f"{RENDER_API}/services/{render_id}/deploys?limit=1", headers=headers)
                    if r.status_code == 200:
                        deploys = r.json()
                        if deploys:
                            d = deploys[0].get("deploy") or deploys[0]
                            status = d.get("status", "")
                            if status == "live":
                                log.info("Deploy %s is live, triggering Facebook scrape for %s", render_id, render_url)
                                await _facebook_scrape(render_url)
                                return
                            if status in ("deactivated", "build_failed", "canceled"):
                                log.warning("Deploy %s ended with status %s", render_id, status)
                                return
                        break
        log.warning("Deploy %s did not go live within 5 min", render_id)
    except Exception as e:
        log.warning("Error waiting for deploy: %s", e)

async def _facebook_scrape(url: str):
    """Force Facebook to re-scrape a URL to pick up meta tags immediately."""
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post("https://graph.facebook.com/", params={"id": url, "scrape": "true"})
            log.info("Facebook scrape for %s: %s", url, r.status_code)
            return r.status_code == 200
    except Exception as e:
        log.warning("Facebook scrape failed for %s: %s", url, e)
        return False

@app.post("/api/sites/scrape")
async def api_site_scrape(req: Request):
    """Manually trigger Facebook to re-scrape a site URL."""
    body = await req.json()
    url = body.get("url", "")
    if not url:
        raise HTTPException(400, "URL obrigatória.")
    ok = await _facebook_scrape(url)
    return {"ok": ok, "url": url}

@app.get("/site/{slug}")
async def api_site_serve(slug: str):
    conn = _get_db()
    row = conn.execute("SELECT html_content FROM sites WHERE slug=?", (slug,)).fetchone()
    conn.close()
    if not row or not row["html_content"]:
        raise HTTPException(404, "Site não encontrado.")
    from starlette.responses import HTMLResponse
    return HTMLResponse(content=row["html_content"])

@app.get("/api/sites/{slug}")
async def api_site_detail(slug: str):
    conn = _get_db()
    row = conn.execute("SELECT * FROM sites WHERE slug=?", (slug,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(404, "Site não encontrado.")
    d = dict(row)
    emp = {}
    try:
        emp = json.loads(d.get("empresa_json") or "{}")
    except Exception:
        pass
    fields = {
        "razao_social": emp.get("razaoSocial") or "",
        "nome_fantasia": emp.get("nomeFantasia") or "",
        "situacao": emp.get("situacao") or "",
        "abertura": emp.get("abertura") or "",
        "natureza_juridica": emp.get("naturezaJuridica") or "",
        "porte": emp.get("porte") or "",
        "capital_social": emp.get("capitalSocial") or "",
        "cnae_principal": emp.get("cnaePrincipal") or "",
        "logradouro": (emp.get("endereco") or {}).get("logradouro") or "",
        "numero": (emp.get("endereco") or {}).get("numero") or "",
        "complemento": (emp.get("endereco") or {}).get("complemento") or "",
        "bairro": (emp.get("endereco") or {}).get("bairro") or "",
        "cidade": (emp.get("endereco") or {}).get("cidade") or "",
        "uf": (emp.get("endereco") or {}).get("uf") or "",
        "cep": (emp.get("endereco") or {}).get("cep") or "",
        "telefone": (emp.get("contato") or {}).get("telefone") or "",
        "email": (emp.get("contato") or {}).get("email") or "",
    }
    return {"cnpj": d["cnpj"], "slug": d["slug"],
            "fbtoken": d["fbtoken"], "template": d["template"],
            "render_url": d.get("render_url") or "", "fields": fields}

@app.post("/api/sites/delete")
async def api_site_delete(req: Request):
    body = await req.json()
    slug = body.get("slug", "")
    conn = _get_db()
    row = conn.execute("SELECT render_id, github_repo FROM sites WHERE slug=?", (slug,)).fetchone()
    conn.execute("DELETE FROM sites WHERE slug=?", (slug,))
    conn.commit()
    conn.close()
    if row:
        d = dict(row)
        if d.get("render_id"):
            try:
                await render_delete_service(d["render_id"])
            except Exception as e:
                log.warning("Falha ao deletar Render service %s: %s", d["render_id"], e)
        if d.get("github_repo"):
            try:
                await gh_delete_repo(d["github_repo"])
            except Exception as e:
                log.warning("Falha ao deletar repo %s: %s", d["github_repo"], e)
    return {"ok": True}

# -- Consulta CNPJ (BrasilAPI gratuita + Info Simples fallback) --

def _fmt_cnpj(d: str) -> str:
    if len(d) == 14:
        return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
    return d

def _fmt_date(iso: str | None) -> str:
    if not iso or len(iso) < 10:
        return ""
    try:
        parts = iso[:10].split("-")
        return f"{parts[2]}/{parts[1]}/{parts[0]}"
    except Exception:
        return iso or ""

def _fmt_cnae(codigo, descricao: str) -> str:
    c = str(codigo or "")
    if len(c) == 7:
        c = f"{c[:2]}.{c[2:4]}-{c[4]}-{c[5:]}"
    elif len(c) >= 4:
        c = f"{c[:2]}.{c[2:4]}-{c[4:]}"
    return f"{c} - {descricao}" if c else descricao

def _brasilapi_to_comprovante(raw: dict) -> dict:
    digits = str(raw.get("cnpj", ""))
    secs = raw.get("cnaes_secundarios") or []
    sec_lista = [{"codigo": _fmt_cnae(s.get("codigo"), "").split(" - ")[0],
                  "descricao": s.get("descricao", "")} for s in secs if s.get("codigo")]
    sec_text = "\n".join(f"{_fmt_cnae(s.get('codigo'), s.get('descricao', ''))}" for s in secs) if secs else ""
    nat_cod = str(raw.get("codigo_natureza_juridica", ""))
    nat_desc = raw.get("natureza_juridica", "")
    nat = f"{nat_cod} - {nat_desc}" if nat_cod else nat_desc
    tel = raw.get("ddd_telefone_1") or ""
    if tel and len(tel) >= 10:
        tel = f"({tel[:2]}) {tel[2:]}" if not tel.startswith("(") else tel
    return {
        "cnpj": _fmt_cnpj(digits),
        "normalizado_cnpj": digits,
        "matriz_filial": raw.get("descricao_identificador_matriz_filial", "MATRIZ"),
        "inscricao_data": _fmt_date(raw.get("data_inicio_atividade")),
        "abertura_data": _fmt_date(raw.get("data_inicio_atividade")),
        "constituicao_data": _fmt_date(raw.get("data_inicio_atividade")),
        "razao_social": raw.get("razao_social", ""),
        "nome_fantasia": raw.get("nome_fantasia") or "",
        "porte": raw.get("porte", ""),
        "atividade_economica": _fmt_cnae(raw.get("cnae_fiscal"), raw.get("cnae_fiscal_descricao", "")),
        "atividade_economica_secundaria": sec_text,
        "atividade_economica_secundaria_lista": sec_lista,
        "natureza_juridica": nat,
        "endereco_logradouro": raw.get("logradouro", "") if (raw.get("logradouro") or "").upper().startswith((raw.get("descricao_tipo_de_logradouro") or "X").upper()) else " ".join(filter(None, [raw.get("descricao_tipo_de_logradouro", ""), raw.get("logradouro", "")])),
        "endereco_numero": raw.get("numero", ""),
        "endereco_complemento": raw.get("complemento", ""),
        "endereco_cep": raw.get("cep", ""),
        "endereco_bairro": raw.get("bairro", ""),
        "endereco_municipio": raw.get("municipio", ""),
        "endereco_uf": raw.get("uf", ""),
        "email": raw.get("email", ""),
        "telefone": tel,
        "efr": raw.get("ente_federativo_responsavel") or "********",
        "situacao_cadastral": raw.get("descricao_situacao_cadastral", ""),
        "situacao_cadastral_data": _fmt_date(raw.get("data_situacao_cadastral")),
        "situacao_cadastral_observacoes": raw.get("descricao_motivo_situacao_cadastral", ""),
        "situacao_especial": raw.get("situacao_especial") or "********",
        "situacao_especial_data": _fmt_date(raw.get("data_situacao_especial")) or "********",
    }

def _consultar_brasilapi(cnpj: str) -> dict:
    digits = limpar_cnpj(cnpj)
    if len(digits) != 14:
        raise ValueError(f"CNPJ inválido: {cnpj}")
    with httpx.Client(timeout=30) as client:
        resp = client.get(f"https://brasilapi.com.br/api/cnpj/v1/{digits}")
        resp.raise_for_status()
        return _brasilapi_to_comprovante(resp.json())

async def _suplementar_endereco(dados: dict, digits: str):
    """Se BrasilAPI retornou logradouro vazio, busca em CNPJA/ReceitaWS."""
    if dados.get("endereco_logradouro"):
        return
    headers = {"accept": "application/json", "user-agent": "Mozilla/5.0"}
    async with httpx.AsyncClient(timeout=15.0) as c:
        try:
            r = await c.get(f"https://open.cnpja.com/office/{digits}", headers=headers)
            if r.status_code == 200:
                d = r.json()
                addr = d.get("address") or {}
                if addr.get("street"):
                    dados["endereco_logradouro"] = addr["street"]
                    dados["endereco_numero"] = addr.get("number") or ""
                    dados["endereco_complemento"] = addr.get("details") or ""
                    if not dados.get("endereco_bairro") and addr.get("district"):
                        dados["endereco_bairro"] = addr["district"]
                    return
        except Exception:
            pass
        try:
            r = await c.get(f"https://www.receitaws.com.br/v1/cnpj/{digits}", headers=headers)
            if r.status_code == 200:
                d = r.json()
                if d.get("logradouro"):
                    dados["endereco_logradouro"] = d["logradouro"]
                    dados["endereco_numero"] = d.get("numero") or ""
                    dados["endereco_complemento"] = d.get("complemento") or ""
                    return
        except Exception:
            pass


async def _consultar_cnpj(cnpj: str) -> dict:
    dados = None
    try:
        dados = await asyncio.to_thread(_consultar_brasilapi, cnpj)
    except Exception as e:
        log.warning("BrasilAPI falhou (%s), tentando Info Simples...", e)
    if dados:
        await _suplementar_endereco(dados, limpar_cnpj(cnpj))
        return dados
    if INFOSIMPLES_TOKEN:
        return await asyncio.to_thread(_infosimples_query, cnpj, INFOSIMPLES_TOKEN)
    raise RuntimeError("Não foi possível consultar o CNPJ. BrasilAPI indisponível e token Info Simples não configurado.")

@app.post("/api/infosimples/token")
async def api_infosimples_set_token(req: Request):
    global INFOSIMPLES_TOKEN
    body = await req.json()
    INFOSIMPLES_TOKEN = (body.get("token") or "").strip()
    _save_config("infosimples", {"token": INFOSIMPLES_TOKEN})
    return {"ok": True, "configured": bool(INFOSIMPLES_TOKEN)}

@app.get("/api/infosimples/token")
async def api_infosimples_get_token():
    return {"configured": bool(INFOSIMPLES_TOKEN),
            "masked": INFOSIMPLES_TOKEN[:10] + "..." if len(INFOSIMPLES_TOKEN) > 10 else ("***" if INFOSIMPLES_TOKEN else "")}

@app.get("/api/infosimples/consultar")
async def api_infosimples_consultar(cnpj: str = Query(...)):
    try:
        dados = await _consultar_cnpj(cnpj)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(502, str(e))
    return dados

@app.post("/api/cnpj/pdf")
async def api_cnpj_pdf_post(req: Request):
    dados = await req.json()
    if not dados or not dados.get("cnpj"):
        raise HTTPException(400, "Dados do CNPJ não informados.")
    pdf = PDFComprovante()
    pdf_bytes = bytes(pdf.gerar_bytes(dados))
    digits = limpar_cnpj(dados.get("cnpj", ""))
    return Response(content=pdf_bytes, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="cnpj_{digits}.pdf"'})

@app.get("/api/infosimples/pdf")
async def api_infosimples_pdf(cnpj: str = Query(...)):
    try:
        dados = await _consultar_cnpj(cnpj)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(502, str(e))
    pdf = PDFComprovante()
    pdf_bytes = bytes(pdf.gerar_bytes(dados))
    digits = limpar_cnpj(cnpj)
    return Response(content=pdf_bytes, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="cnpj_{digits}.pdf"'})

# -- Save brasao PNG from browser canvas --
@app.post("/api/save-brasao")
async def api_save_brasao(req: Request):
    import base64
    body = await req.json()
    data = body.get("data", "")
    if not data:
        raise HTTPException(400, "No data")
    png_bytes = base64.b64decode(data)
    dest = BASE_DIR / "static" / "brasao.png"
    dest.write_bytes(png_bytes)
    return {"ok": True, "size": len(png_bytes), "path": str(dest)}

# ---------------------------------------------------------------------------
# SMS Rush API  (proxy para https://api.smsrush.com.br)
# ---------------------------------------------------------------------------
SMS_CONFIG: dict = {}
SMSRUSH_BASE = "https://api.smsrush.com.br"

@app.post("/api/sms/config")
async def api_sms_config(req: Request):
    global SMS_CONFIG
    body = await req.json()
    SMS_CONFIG.update(body)
    _save_config("sms", body)
    return {"ok": True}

@app.get("/api/sms/config")
async def api_sms_get_config():
    return {
        "rushToken": SMS_CONFIG.get("rushToken", ""),
        "token24": SMS_CONFIG.get("token24", ""),
    }

def _rush_headers():
    token = SMS_CONFIG.get("rushToken", "")
    if not token:
        raise HTTPException(400, detail="Token SMS Rush não configurado.")
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

@app.get("/api/sms/balance")
async def api_sms_balance():
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(f"{SMSRUSH_BASE}/api/v1/auth/balance", headers=_rush_headers())
        return r.json()

@app.get("/api/sms/profile")
async def api_sms_profile():
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(f"{SMSRUSH_BASE}/api/v1/auth/profile", headers=_rush_headers())
        return r.json()

@app.get("/api/sms/countries")
async def api_sms_countries():
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(f"{SMSRUSH_BASE}/api/v1/integrations/countries", headers=_rush_headers())
        return r.json()

@app.get("/api/sms/countries/{country_id}/servers")
async def api_sms_country_servers(country_id: str):
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(f"{SMSRUSH_BASE}/api/v1/integrations/countries/{country_id}/servers", headers=_rush_headers())
        return r.json()

@app.get("/api/sms/servers/{server_id}/services/{country_id}")
async def api_sms_server_services(server_id: str, country_id: str):
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(f"{SMSRUSH_BASE}/api/v1/integrations/servers/{server_id}/services/{country_id}", headers=_rush_headers())
        return r.json()

@app.get("/api/sms/numbers")
async def api_sms_numbers():
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(f"{SMSRUSH_BASE}/api/v1/virtual-numbers", headers=_rush_headers())
        return r.json()

@app.get("/api/sms/activations")
async def api_sms_activations():
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(f"{SMSRUSH_BASE}/api/v1/virtual-numbers/activations", headers=_rush_headers())
        return r.json()

@app.get("/api/sms/messages")
async def api_sms_messages():
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(f"{SMSRUSH_BASE}/api/v1/messages", headers=_rush_headers())
        return r.json()

@app.post("/api/sms/numbers/buy")
async def api_sms_buy_number(req: Request):
    body = await req.json()
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{SMSRUSH_BASE}/api/v1/virtual-numbers", headers=_rush_headers(), json=body)
        d = r.json()
        if r.status_code >= 400:
            raise HTTPException(r.status_code, detail=d.get("message") or str(d))
        return d

@app.delete("/api/sms/numbers/{num_id}")
async def api_sms_cancel_number(num_id: str):
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.delete(f"{SMSRUSH_BASE}/api/v1/virtual-numbers/{num_id}", headers=_rush_headers())
        d = r.json()
        return d

@app.get("/api/sms/numbers/{num_id}/status")
async def api_sms_number_status(num_id: str):
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(f"{SMSRUSH_BASE}/api/v1/virtual-numbers/{num_id}/status", headers=_rush_headers())
        return r.json()

@app.post("/api/sms/numbers/{num_id}/confirm")
async def api_sms_confirm(num_id: str):
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.post(f"{SMSRUSH_BASE}/api/v1/virtual-numbers/{num_id}/confirm", headers=_rush_headers())
        return r.json()

@app.post("/api/sms/numbers/{num_id}/new-code")
async def api_sms_new_code(num_id: str):
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.post(f"{SMSRUSH_BASE}/api/v1/virtual-numbers/{num_id}/new-code", headers=_rush_headers())
        return r.json()

# ---------------------------------------------------------------------------
# SMS 24H API  (sms-activate style: https://api.sms24h.org)
# ---------------------------------------------------------------------------
SMS24H_BASE = "https://api.sms24h.org/stubs/handler_api"

def _sms24h_key():
    token = SMS_CONFIG.get("token24", "")
    if not token:
        raise HTTPException(400, detail="Token SMS 24H não configurado.")
    return token

@app.get("/api/sms24h/balance")
async def api_sms24h_balance():
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(SMS24H_BASE, params={"api_key": _sms24h_key(), "action": "getBalance"})
        text = r.text.strip()
        if text.startswith("ACCESS_BALANCE:"):
            return {"balance": float(text.split(":")[1])}
        return {"balance": 0, "raw": text}

@app.get("/api/sms24h/prices")
async def api_sms24h_prices():
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(SMS24H_BASE, params={"api_key": _sms24h_key(), "action": "getPrices", "country": "73"})
        try:
            data = r.json()
            prices = data.get("73", data)
            services = []
            for code, info in prices.items():
                cost = float(info.get("cost", 0)) if isinstance(info, dict) else 0
                services.append({"code": code, "cost": cost})
            services.sort(key=lambda x: x["code"])
            return {"services": services}
        except Exception:
            return {"services": [], "raw": r.text}

@app.post("/api/sms24h/buy")
async def api_sms24h_buy(req: Request):
    body = await req.json()
    service = body.get("service", "fb")
    country = body.get("country", 73)
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(SMS24H_BASE, params={
            "api_key": _sms24h_key(), "action": "getNumber",
            "service": service, "country": str(country),
        })
        text = r.text.strip()
        if text.startswith("ACCESS_NUMBER:"):
            parts = text.split(":")
            return {"ok": True, "id": parts[1], "number": parts[2]}
        return {"ok": False, "error": text}

@app.get("/api/sms24h/status/{activation_id}")
async def api_sms24h_status(activation_id: str):
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(SMS24H_BASE, params={"api_key": _sms24h_key(), "action": "getStatus", "id": activation_id})
        text = r.text.strip()
        if text.startswith("STATUS_OK:"):
            return {"status": "CODE_RECEIVED", "code": text.split(":", 1)[1]}
        if text == "STATUS_WAIT_CODE":
            return {"status": "WAITING"}
        if text == "STATUS_WAIT_RETRY":
            return {"status": "WAITING_RETRY"}
        if text == "STATUS_CANCEL":
            return {"status": "CANCELLED"}
        return {"status": "UNKNOWN", "raw": text}

@app.post("/api/sms24h/action/{activation_id}")
async def api_sms24h_action(activation_id: str, req: Request):
    body = await req.json()
    status = body.get("status")
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(SMS24H_BASE, params={
            "api_key": _sms24h_key(), "action": "setStatus",
            "id": activation_id, "status": str(status),
        })
        return {"result": r.text.strip()}

# -- Self-deploy --
@app.post("/api/deploy/self")
async def api_deploy_self(req: Request):
    """Push this app to GitHub and create a Render Web Service."""
    body = await req.json()
    repo_name = body.get("repo_name", "domain-manager")
    if not DEPLOY_CONFIG.get("github_pat") or not DEPLOY_CONFIG.get("render_key"):
        raise HTTPException(400, "Configure GitHub PAT e Render API Key primeiro.")
    gh_user = DEPLOY_CONFIG.get("github_user", "")
    repo_full = f"{gh_user}/{repo_name}"
    results = {"steps": []}

    repo = await gh_create_repo(repo_name)
    results["steps"].append(f"Repo: {repo.get('full_name') or repo_full}")

    files_to_push = [
        "app.py", "site_html.py", "consulta_cnpj_pdf.py",
        "worker_template.py", "requirements.txt", ".gitignore",
        "static/index.html", "static/brasao.png",
    ]
    for repo_path in files_to_push:
        full = str(BASE_DIR / repo_path)
        if repo_path.endswith(".png"):
            with open(full, "rb") as f:
                encoded = base64.b64encode(f.read()).decode()
            url = f"{GITHUB_API}/repos/{repo_full}/contents/{repo_path}"
            async with httpx.AsyncClient(timeout=30) as c:
                existing = await c.get(url, headers=_gh_headers())
                payload = {"message": f"deploy {repo_path}", "content": encoded}
                if existing.status_code == 200:
                    payload["sha"] = existing.json().get("sha")
                await c.put(url, headers=_gh_headers(), json=payload)
        else:
            with open(full, "r", encoding="utf-8") as f:
                content = f.read()
            await gh_push_file(repo_full, repo_path, content, f"deploy {repo_path}")
        results["steps"].append(f"Push: {repo_path}")

    readme = f"# Domain Manager\n\nCNPJ site generator with Render + GitHub deploy.\n"
    await gh_push_file(repo_full, "README.md", readme, "add README")
    results["steps"].append("Push: README.md")

    repo_url = f"https://github.com/{repo_full}"
    try:
        svc = await render_create_web_service(repo_name, repo_url)
        svc_data = svc.get("service") or svc
        results["render_id"] = svc_data.get("id", "")
        results["url"] = f"https://{repo_name}.onrender.com"
        results["steps"].append(f"Render: {results['render_id']}")
    except HTTPException as e:
        if "limited to 25" in str(e.detail):
            results["steps"].append("Limite 25 atingido, removendo servico mais antigo...")
            oldest = await _find_oldest_render_service(repo_name)
            if oldest:
                await render_delete_service(oldest["id"])
                results["steps"].append(f"Deletado: {oldest['name']} ({oldest['id']})")
                try:
                    svc = await render_create_web_service(repo_name, repo_url)
                    svc_data = svc.get("service") or svc
                    results["render_id"] = svc_data.get("id", "")
                    results["url"] = f"https://{repo_name}.onrender.com"
                    results["steps"].append(f"Render: {results['render_id']}")
                except HTTPException as e2:
                    results["render_error"] = e2.detail
                    results["steps"].append(f"Render error: {e2.detail}")
            else:
                results["render_error"] = "Sem servicos para deletar"
        else:
            results["render_error"] = e.detail
            results["steps"].append(f"Render error: {e.detail}")

    results["ok"] = "render_id" in results
    return results

async def _find_oldest_render_service(exclude_name: str) -> dict | None:
    owner = DEPLOY_CONFIG.get("render_owner", "")
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(f"{RENDER_API}/services?limit=100&ownerId={owner}", headers=_render_headers())
        if r.status_code != 200:
            return None
        services = r.json()
        candidates = [s["service"] for s in services if s["service"]["name"] != exclude_name]
        if not candidates:
            return None
        candidates.sort(key=lambda s: s.get("createdAt", ""))
        return candidates[0]

async def render_create_web_service(name: str, repo_url: str) -> dict:
    owner = DEPLOY_CONFIG.get("render_owner", "")
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(f"{RENDER_API}/services", headers=_render_headers(), json={
            "type": "web_service", "name": name, "ownerId": owner,
            "repo": repo_url, "branch": "main", "autoDeploy": "yes",
            "serviceDetails": {
                "envSpecificDetails": {
                    "buildCommand": "pip install -r requirements.txt",
                    "startCommand": "uvicorn app:app --host 0.0.0.0 --port $PORT",
                },
                "runtime": "python",
                "plan": "starter",
            },
        })
        d = r.json()
        if r.status_code not in (200, 201):
            msg = d.get("message") or d.get("error") or str(d)
            raise HTTPException(500, f"Render falhou: {msg}")
        return d

# -- Static --
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

@app.get("/")
async def index():
    return FileResponse(str(BASE_DIR / "static" / "index.html"))

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 5050))
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=True)
