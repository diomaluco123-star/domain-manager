"""Worker JS template — o MESMO template do Sr-Vortex (duas variantes: classic + professional)."""
from __future__ import annotations

import json
import re
from typing import Any

WORKER_TEMPLATE = r"""
export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, "") || "/";

    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response("Method Not Allowed", { status: 405 });
    }

    const escapeHtml = (value) =>
      String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");

    const getFacebookDomainVerificationMeta = () => {
      const code =
        EMBEDDED_FACEBOOK_DOMAIN_VERIFICATION ||
        (env && (env.FACEBOOK_DOMAIN_VERIFICATION || env.FACEBOOK_VERIFICATION)) ||
        "";
      if (!code) return "";
      return `<meta name="facebook-domain-verification" content="${escapeHtml(code)}" />`;
    };

    const normalizeCnpj = (value) => String(value || "").replace(/\D/g, "");
    const EMBEDDED_DEFAULT_CNPJ = "65144276000199";
    const EMBEDDED_FACEBOOK_DOMAIN_VERIFICATION = "";
    const EMBEDDED_EMPRESA = null;
    const EMBEDDED_TEMPLATE = "classic";

    const formatCnpj = (digits) => {
      const d = normalizeCnpj(digits);
      if (d.length !== 14) return digits;
      return `${d.slice(0, 2)}.${d.slice(2, 5)}.${d.slice(5, 8)}/${d.slice(8, 12)}-${d.slice(12)}`;
    };

    const formatCep = (value) => {
      const d = String(value || "").replace(/\D/g, "");
      if (d.length !== 8) return value || "";
      return `${d.slice(0, 5)}-${d.slice(5)}`;
    };

    const formatDateBr = (iso) => {
      const value = String(iso || "");
      const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
      if (!match) return iso || "Não informado";
      return `${match[3]}/${match[2]}/${match[1]}`;
    };

    const formatCurrencyBr = (value) => {
      const numberValue = typeof value === "number" ? value : Number(String(value || "").replace(",", "."));
      if (!Number.isFinite(numberValue)) return value || "Não informado";
      return new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(numberValue);
    };

    const formatTelefoneBr = (value) => {
      const d = String(value || "").replace(/\D/g, "");
      if (d.length === 10) return `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}`;
      if (d.length === 11) return `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`;
      return value || "Não informado";
    };

    const toTelHref = (value) => {
      const d = String(value || "").replace(/\D/g, "");
      if (!d) return "";
      const e164 = d.startsWith("55") && d.length >= 12 ? `+${d}` : `+55${d}`;
      return `tel:${e164}`;
    };

    const formatCnaeId = (value) => {
      const d = String(value || "").replace(/\D/g, "");
      if (d.length !== 7) return "";
      return `${d.slice(0, 2)}.${d.slice(2, 4)}-${d.slice(4, 5)}-${d.slice(5)}`;
    };

    const fallbackEmpresa = {
      "cnpj": "65.144.276/0001-99",
      "razaoSocial": "65.144.276 MARIA APARECIDA DA SILVA",
      "nomeFantasia": "Não informado",
      "abertura": "15/02/2026",
      "situacao": "Ativa",
      "naturezaJuridica": "Empresário (Individual)",
      "porte": "Microempresa",
      "mei": "Sim",
      "capitalSocial": "R$ 2.000,00",
      "cnaePrincipal": "10.91-1-02 - Fabricação de produtos de padaria e confeitaria com predominância de produção própria",
      "atividadesSecundarias": [],
      "endereco": {
        "logradouro": "Rua Catao", "numero": "1094", "complemento": "", "bairro": "Vila Romana", "cidade": "São Paulo", "uf": "SP", "cep": "05049-000"
      },
      "contato": { "telefone": "(11) 9852-5285", "email": "mariaaparecida84259@gmail.com" }
    };

    const mapBrasilApiToEmpresa = (data) => {
      const logradouro = [data.descricao_tipo_de_logradouro, data.logradouro].filter(Boolean).join(" ").trim();
      const atividadesSecundarias = Array.isArray(data.cnaes_secundarios) ? data.cnaes_secundarios.map((item) => item && item.codigo && item.descricao ? `${item.codigo} - ${item.descricao}` : String(item || "")) : [];
      const telefoneRaw = data.ddd_telefone_1 || data.ddd_telefone_2 || "";
      return {
        cnpj: formatCnpj(data.cnpj),
        razaoSocial: data.razao_social || "Não informado",
        nomeFantasia: data.nome_fantasia || "Não informado",
        abertura: formatDateBr(data.data_inicio_atividade),
        situacao: data.descricao_situacao_cadastral || data.situacao_cadastral || "Não informado",
        naturezaJuridica: data.natureza_juridica || "Não informado",
        porte: data.descricao_porte || data.porte || "Não informado",
        mei: data.opcao_pelo_mei === true ? "Sim" : data.opcao_pelo_mei === false ? "Não" : "Não informado",
        capitalSocial: formatCurrencyBr(data.capital_social),
        cnaePrincipal: data.cnae_fiscal && data.cnae_fiscal_descricao ? `${data.cnae_fiscal} - ${data.cnae_fiscal_descricao}` : data.cnae_fiscal_descricao || "Não informado",
        atividadesSecundarias,
        endereco: {
          logradouro: logradouro || "Não informado", numero: data.numero || "S/N", complemento: data.complemento || "", bairro: data.bairro || "Não informado", cidade: data.municipio || "Não informado", uf: data.uf || "Não informado", cep: formatCep(data.cep),
        },
        contato: { telefone: formatTelefoneBr(telefoneRaw), email: data.email || "Não informado" },
      };
    };

    const mapCnpjaToEmpresa = (data) => {
      const address = data && data.address ? data.address : {};
      const company = data && data.company ? data.company : {};
      const status = data && data.status ? data.status : {};
      const telefone = Array.isArray(data?.phones) && data.phones.length ? formatTelefoneBr(`${data.phones[0].area || ""}${data.phones[0].number || ""}`) : "Não informado";
      const email = Array.isArray(data?.emails) && data.emails.length ? data.emails[0].address || "Não informado" : "Não informado";
      const cnaeCode = formatCnaeId(data?.mainActivity?.id);
      const cnaeText = data?.mainActivity?.text || "";
      const cnaePrincipal = cnaeCode && cnaeText ? `${cnaeCode} - ${cnaeText}` : cnaeText || "Não informado";
      const atividadesSecundarias = Array.isArray(data?.sideActivities) ? data.sideActivities.map((item) => { const code = formatCnaeId(item?.id); const text = item?.text || ""; if (code && text) return `${code} - ${text}`; return text || ""; }).filter(Boolean) : [];
      return {
        cnpj: formatCnpj(data?.taxId), razaoSocial: company?.name || "Não informado", nomeFantasia: data?.alias || "Não informado", abertura: formatDateBr(data?.founded), situacao: status?.text || "Não informado", naturezaJuridica: company?.nature?.text || "Não informado", porte: company?.size?.text || "Não informado",
        mei: company?.simei?.optant === true ? "Sim" : company?.simei?.optant === false ? "Não" : "Não informado", capitalSocial: formatCurrencyBr(company?.equity), cnaePrincipal, atividadesSecundarias,
        endereco: { logradouro: address?.street || "Não informado", numero: address?.number || "S/N", complemento: address?.details || "", bairro: address?.district || "Não informado", cidade: address?.city || "Não informado", uf: address?.state || "Não informado", cep: formatCep(address?.zip) },
        contato: { telefone, email },
      };
    };

    const htmlEntityDecode = (input) => {
      const text = String(input || "").replaceAll("&nbsp;", " ").replaceAll("&quot;", '"').replaceAll("&ldquo;", '"').replaceAll("&rdquo;", '"').replaceAll("&#039;", "'").replaceAll("&lt;", "<").replaceAll("&gt;", ">");
      return text.replace(/&#x([0-9a-fA-F]+);/g, (_, hex) => String.fromCodePoint(parseInt(hex, 16))).replace(/&#(\d+);/g, (_, dec) => String.fromCodePoint(parseInt(dec, 10)));
    };

    const stripHtmlToText = (html) => {
      const withoutScripts = String(html || "").replace(/<script[\s\S]*?<\/script>/gi, " ").replace(/<style[\s\S]*?<\/style>/gi, " ");
      const withNewlines = withoutScripts.replace(/<br\s*\/?>/gi, "\n").replace(/<\/p>/gi, "\n").replace(/<\/div>/gi, "\n").replace(/<\/li>/gi, "\n");
      const noTags = withNewlines.replace(/<[^>]+>/g, " ");
      return htmlEntityDecode(noTags).replace(/[ \t]+\n/g, "\n").trim();
    };

    const stateToUf = {
      acre: "AC", alagoas: "AL", amapa: "AP", "amapá": "AP", amazonas: "AM", bahia: "BA", ceara: "CE", "ceará": "CE", "distrito federal": "DF", "espirito santo": "ES", "espírito santo": "ES", goias: "GO", "goiás": "GO", maranhao: "MA", "maranhão": "MA", "mato grosso": "MT", "mato grosso do sul": "MS", "minas gerais": "MG", para: "PA", "pará": "PA", paraiba: "PB", "paraíba": "PB", parana: "PR", "paraná": "PR", pernambuco: "PE", piaui: "PI", "piauí": "PI", "rio de janeiro": "RJ", "rio grande do norte": "RN", "rio grande do sul": "RS", rondonia: "RO", "rondônia": "RO", roraima: "RR", "santa catarina": "SC", "sao paulo": "SP", "são paulo": "SP", sergipe: "SE", tocantins: "TO",
    };

    const mapCnpjBizTextToEmpresa = (text, cnpjDigits) => {
      const t = String(text || "");
      const capture = (re) => { const m = re.exec(t); return m ? m[1].trim() : ""; };
      const razaoSocial = capture(/Razão Social:\s*([\s\S]*?)\s*(Clique para copiar|Data da Abertura:)/i);
      const abertura = capture(/Data da Abertura:\s*(\d{2}\/\d{2}\/\d{4})/i);
      const porte = capture(/Porte:\s*([\s\S]*?)\s*Natureza Jurídica:/i);
      const naturezaJuridica = capture(/Natureza Jurídica:\s*([\s\S]*?)\s*(Clique para copiar|Opção pelo MEI:)/i);
      const mei = capture(/Opção pelo MEI:\s*(Sim|Não)/i);
      const situacao = capture(/Situação:\s*([\s\S]*?)\s*Data Situação Cadastral:/i);
      const capitalSocial = capture(/Capital Social:\s*(R\$\s*[\d\.\,]+)/i);
      const email = capture(/E-mail:\s*([\s\S]*?)\s*Clique para copiar/i);
      const telefoneMasked = capture(/Telefone\(s\):\s*([\s\S]*?)\s*Clique para copiar/i);
      const logradouroLine = capture(/Logradouro:\s*([\s\S]*?)\s*Bairro:/i);
      const bairro = capture(/Bairro:\s*([\s\S]*?)\s*CEP:/i);
      const cepRaw = capture(/CEP:\s*([0-9]{5}-?[0-9]{3})/i);
      const municipio = capture(/Município:\s*([\s\S]*?)\s*Estado:/i);
      const estado = capture(/Estado:\s*([\s\S]*?)\s*(Para correspondência:|Atividades|$)/i);

      let logradouro = logradouroLine; let numero = "S/N";
      const commaSplit = logradouroLine.split(",");
      if (commaSplit.length >= 2) {
        logradouro = commaSplit[0].trim(); numero = commaSplit.slice(1).join(",").trim() || "S/N";
      } else {
        const numMatch = /^(.*?)(\s+SN|\s+S\/N|\s+\d+[\w\-\/]*)$/i.exec(logradouroLine.trim());
        if (numMatch) { logradouro = numMatch[1].trim(); numero = numMatch[2].trim().replace(/^(\s+)/, "") || "S/N"; }
      }
      const uf = stateToUf[String(estado || "").toLowerCase().trim()] || (estado || "").slice(0, 2).toUpperCase();
      const principal = capture(/Principal:\s*([0-9.\-]+)\s*-\s*([^\n]+)/i); const cnaePrincipal = principal ? principal : "";
      const secundariasBlock = capture(/Secundária\(s\):\s*([\s\S]*?)\s*(Procurar no Google Maps|Atividades - CNAES|Sobre A empresa|$)/i);
      const atividadesSecundarias = secundariasBlock ? secundariasBlock.split("\n").map((line) => line.trim()).filter((line) => /^\d{2}\.\d{2}-\d-\d{2}\s*-/.test(line)) : [];

      return {
        cnpj: formatCnpj(cnpjDigits), razaoSocial: razaoSocial || "Não informado", nomeFantasia: "Não informado", abertura: abertura || "Não informado", situacao: situacao || "Não informado", naturezaJuridica: naturezaJuridica || "Não informado", porte: porte || "Não informado", mei: mei ? mei.charAt(0).toUpperCase() + mei.slice(1).toLowerCase() : "Não informado", capitalSocial: capitalSocial || "Não informado", cnaePrincipal: cnaePrincipal || "Não informado", atividadesSecundarias,
        endereco: { logradouro: logradouro || "Não informado", numero: numero || "S/N", complemento: "", bairro: bairro || "Não informado", cidade: municipio || "Não informado", uf: uf || "Não informado", cep: formatCep(cepRaw) },
        contato: { telefone: telefoneMasked || "Não informado", email: email || "Não informado" },
      };
    };

    const mapReceitaWsToEmpresa = (data) => {
      const principal = Array.isArray(data.atividade_principal) && data.atividade_principal.length ? data.atividade_principal[0] : null;
      const atividadesSecundarias = Array.isArray(data.atividades_secundarias) ? data.atividades_secundarias.map((item) => item && item.code && item.text ? `${item.code} - ${item.text}` : "").filter(Boolean) : [];
      return {
        cnpj: data.cnpj || formatCnpj(data.cnpj), razaoSocial: data.nome || "Não informado", nomeFantasia: data.fantasia || "Não informado", abertura: data.abertura || "Não informado", situacao: data.situacao || "Não informado", naturezaJuridica: data.natureza_juridica || "Não informado", porte: data.porte || "Não informado", mei: "Não informado", capitalSocial: formatCurrencyBr(data.capital_social),
        cnaePrincipal: principal ? `${principal.code} - ${principal.text}` : "Não informado", atividadesSecundarias,
        endereco: { logradouro: data.logradouro || "Não informado", numero: data.numero || "S/N", complemento: data.complemento || "", bairro: data.bairro || "Não informado", cidade: data.municipio || "Não informado", uf: data.uf || "Não informado", cep: formatCep(data.cep) },
        contato: { telefone: formatTelefoneBr(data.telefone), email: data.email || "Não informado" },
      };
    };

    const fetchEmpresaFromReceitaWs = async (cnpjDigits) => {
      const cacheKey = new Request(`https://cache.local/receitaws/${cnpjDigits}`);
      const cached = await caches.default.match(cacheKey); if (cached) return cached.json();
      const apiResponse = await fetch(`https://www.receitaws.com.br/v1/cnpj/${cnpjDigits}`, { headers: { accept: "application/json", "user-agent": "Mozilla/5.0" } });
      if (!apiResponse.ok) return null; const data = await apiResponse.json(); if (!data || data.status !== "OK") return null;
      const empresa = mapReceitaWsToEmpresa(data);
      if (ctx && typeof ctx.waitUntil === "function") {
        const responseToCache = new Response(JSON.stringify(empresa), { headers: { "content-type": "application/json; charset=UTF-8", "cache-control": "public, max-age=86400" } });
        ctx.waitUntil(caches.default.put(cacheKey, responseToCache));
      }
      return empresa;
    };

    const isEnderecoIncompleto = (empresaValue) => {
      if (!empresaValue || !empresaValue.endereco) return true; const e = empresaValue.endereco;
      return (!e.logradouro || e.logradouro === "Não informado" || !e.cidade || e.cidade === "Não informado" || !e.cep || e.cep === "Não informado");
    };

    const mergeEmpresa = (primary, secondary) => {
      if (!primary) return secondary; if (!secondary) return primary;
      const pick = (a, b) => (a && a !== "Não informado" ? a : b);
      return {
        cnpj: pick(primary.cnpj, secondary.cnpj), razaoSocial: pick(primary.razaoSocial, secondary.razaoSocial), nomeFantasia: pick(primary.nomeFantasia, secondary.nomeFantasia), abertura: pick(primary.abertura, secondary.abertura), situacao: pick(primary.situacao, secondary.situacao), naturezaJuridica: pick(primary.naturezaJuridica, secondary.naturezaJuridica), porte: pick(primary.porte, secondary.porte), mei: pick(primary.mei, secondary.mei), capitalSocial: pick(primary.capitalSocial, secondary.capitalSocial), cnaePrincipal: pick(primary.cnaePrincipal, secondary.cnaePrincipal),
        atividadesSecundarias: primary.atividadesSecundarias && primary.atividadesSecundarias.length ? primary.atividadesSecundarias : secondary.atividadesSecundarias || [],
        endereco: { logradouro: pick(primary.endereco?.logradouro, secondary.endereco?.logradouro), numero: pick(primary.endereco?.numero, secondary.endereco?.numero), complemento: pick(primary.endereco?.complemento, secondary.endereco?.complemento), bairro: pick(primary.endereco?.bairro, secondary.endereco?.bairro), cidade: pick(primary.endereco?.cidade, secondary.endereco?.cidade), uf: pick(primary.endereco?.uf, secondary.endereco?.uf), cep: pick(primary.endereco?.cep, secondary.endereco?.cep) },
        contato: { telefone: pick(primary.contato?.telefone, secondary.contato?.telefone), email: pick(primary.contato?.email, secondary.contato?.email) },
      };
    };

    const fetchEmpresaFromCnpjBiz = async (cnpjDigits) => {
      const cacheKey = new Request(`https://cache.local/cnpj-biz/${cnpjDigits}`);
      const cached = await caches.default.match(cacheKey); if (cached) return cached.json();
      const pageResponse = await fetch(`https://cnpj.biz/${cnpjDigits}`, { headers: { "user-agent": "Mozilla/5.0", accept: "text/html" } });
      if (!pageResponse.ok) return null; const html = await pageResponse.text(); const text = stripHtmlToText(html); const empresaBiz = mapCnpjBizTextToEmpresa(text, cnpjDigits);
      if (ctx && typeof ctx.waitUntil === "function") {
        const responseToCache = new Response(JSON.stringify(empresaBiz), { headers: { "content-type": "application/json; charset=UTF-8", "cache-control": "public, max-age=86400" } });
        ctx.waitUntil(caches.default.put(cacheKey, responseToCache));
      }
      return empresaBiz;
    };

    const fetchEmpresaFromCnpja = async (cnpjDigits) => {
      const cacheKey = new Request(`https://cache.local/cnpja/${cnpjDigits}`);
      const cached = await caches.default.match(cacheKey); if (cached) return cached.json();
      const apiResponse = await fetch(`https://open.cnpja.com/office/${cnpjDigits}`, { headers: { accept: "application/json", "user-agent": "Mozilla/5.0" } });
      if (!apiResponse.ok) return null; const data = await apiResponse.json(); const empresa = mapCnpjaToEmpresa(data);
      if (ctx && typeof ctx.waitUntil === "function") {
        const responseToCache = new Response(JSON.stringify(empresa), { headers: { "content-type": "application/json; charset=UTF-8", "cache-control": "public, max-age=86400" } });
        ctx.waitUntil(caches.default.put(cacheKey, responseToCache));
      }
      return empresa;
    };

    const fetchEmpresaByCnpj = async (cnpjValue) => {
      const cnpjDigits = normalizeCnpj(cnpjValue); if (cnpjDigits.length !== 14) return null;
      const empresaCnpja = await fetchEmpresaFromCnpja(cnpjDigits); if (empresaCnpja && !isEnderecoIncompleto(empresaCnpja)) return empresaCnpja;
      const cacheKey = new Request(`https://cache.local/cnpj/${cnpjDigits}`);
      const cached = await caches.default.match(cacheKey);
      if (cached) { const data = await cached.json(); const empresaBrasilApiCached = mapBrasilApiToEmpresa(data); return mergeEmpresa(empresaBrasilApiCached, empresaCnpja); }

      const apiUrl = `https://brasilapi.com.br/api/cnpj/v1/${cnpjDigits}`;
      const apiResponse = await fetch(apiUrl, { headers: { accept: "application/json", "user-agent": "Mozilla/5.0" } });
      let empresaBrasilApi = null;
      if (apiResponse.ok) {
        const data = await apiResponse.json(); empresaBrasilApi = mapBrasilApiToEmpresa(data);
        if (ctx && typeof ctx.waitUntil === "function") {
          const responseToCache = new Response(JSON.stringify(data), { headers: { "content-type": "application/json; charset=UTF-8", "cache-control": "public, max-age=86400" } });
          ctx.waitUntil(caches.default.put(cacheKey, responseToCache));
        }
      }
      const mergedBrasil = mergeEmpresa(empresaBrasilApi, empresaCnpja);
      if (!mergedBrasil || isEnderecoIncompleto(mergedBrasil)) {
        const empresaReceitaWs = await fetchEmpresaFromReceitaWs(cnpjDigits); const mergedReceita = mergeEmpresa(mergedBrasil, empresaReceitaWs);
        if (mergedReceita && !isEnderecoIncompleto(mergedReceita)) return mergedReceita;
        const empresaBiz = await fetchEmpresaFromCnpjBiz(cnpjDigits); return mergeEmpresa(mergedReceita, empresaBiz);
      }
      return mergedBrasil;
    };

    const requestedCnpj = url.searchParams.get("cnpj") || EMBEDDED_DEFAULT_CNPJ || (env && env.DEFAULT_CNPJ) || normalizeCnpj(fallbackEmpresa.cnpj);
    let __previewEmpresa = null;
    try {
      const __pv = url.searchParams.get("__preview");
      if (__pv) __previewEmpresa = JSON.parse(decodeURIComponent(escape(atob(__pv))));
    } catch (e) { __previewEmpresa = null; }
    const empresa = __previewEmpresa || EMBEDDED_EMPRESA || (await fetchEmpresaByCnpj(requestedCnpj)) || fallbackEmpresa;

    const _CSS_CLASSIC = `* { margin: 0; padding: 0; box-sizing: border-box; }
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
    .legal-wrapper { padding: 70px 0; } .legal-card { background: var(--panel); border: 1px solid var(--stroke); border-radius: 24px; box-shadow: var(--shadow); padding: 34px; } .legal-card h1 { color: var(--white); font-size: 36px; margin-bottom: 10px; } .legal-card p { color: var(--muted); font-size: 15px; margin-bottom: 16px; } .legal-card h2 { color: var(--white); font-size: 20px; margin: 26px 0 10px; }
    .top-space { margin-top: 12px; }
    @media (max-width: 980px) { .hero-grid, .grid-3, .grid-2, .footer-grid { grid-template-columns: 1fr; } .card-large, .card-full { grid-column: auto; } .hero h1 { font-size: 33px; } }
    @media (max-width: 640px) { .hero-main, .hero-side, .card, .legal-card { padding: 22px; } .hero { padding-top: 34px; } .section-title { font-size: 25px; } .hero h1 { font-size: 28px; } .topbar-inner { align-items: flex-start; } }`;

    const _CSS_PRO = `* { margin: 0; padding: 0; box-sizing: border-box; }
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
    .legal-wrapper { padding: 56px 0; } .legal-card { background: var(--panel); border: 1px solid var(--stroke); border-radius: 16px; box-shadow: var(--shadow); padding: 36px; } .legal-card h1 { color: var(--white); font-size: 32px; margin-bottom: 10px; font-weight: 800; } .legal-card p { color: var(--text); font-size: 15px; margin-bottom: 16px; } .legal-card h2 { color: var(--white); font-size: 18px; font-weight: 700; margin: 24px 0 10px; }
    .top-space { margin-top: 12px; }
    @media (max-width: 980px) { .hero-grid, .grid-3, .grid-2, .footer-grid { grid-template-columns: 1fr; } .card-large, .card-full { grid-column: auto; } .hero h1 { font-size: 28px; } }
    @media (max-width: 640px) { .hero-main, .hero-side, .card, .legal-card { padding: 22px; } .hero { padding-top: 32px; } .section-title { font-size: 22px; } .hero h1 { font-size: 24px; } .topbar-inner { align-items: flex-start; } }`;

    const _tmplOverride = url.searchParams.get("__template");
    const _isPro = (_tmplOverride || EMBEDDED_TEMPLATE) === "professional";

    function renderPage({ title, description, body, noindex = false }) {
      return new Response(
        `<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>${escapeHtml(title)}</title>
  <meta name="description" content="${escapeHtml(description)}" />
  ${noindex ? '<meta name="robots" content="noindex, nofollow" />' : '<meta name="robots" content="index, follow" />'}
  ${getFacebookDomainVerificationMeta()}
  <style>${_isPro ? _CSS_PRO : _CSS_CLASSIC}</style>
</head>
<body>
  ${body}
</body>
</html>`,
        { headers: { "content-type": "text/html; charset=UTF-8" } }
      );
    }

    function header() {
      return `
        <header class="topbar">
          <div class="container topbar-inner">
            <div class="logo-block">
              <strong>${escapeHtml(empresa.razaoSocial)}</strong>
              <span>CNPJ ${escapeHtml(empresa.cnpj)}</span>
            </div>
            <nav class="nav">
              <a href="/">Início</a>
              <a href="/#quem-somos">Quem Somos</a>
              <a href="/#dados">Dados Cadastrais</a>
              <a href="/#contato">Contato</a>
              <a href="/privacidade">Privacidade</a>
              <a href="/termos">Termos</a>
            </nav>
          </div>
        </header>
      `;
    }

    function footer() {
      return `
        <footer class="footer">
          <div class="container">
            <div class="footer-grid">
              <div class="footer-col">
                <h4>Localização</h4>
                <p>
                  ${escapeHtml(empresa.endereco.logradouro)}, ${escapeHtml(empresa.endereco.numero)}<br />
                  ${escapeHtml(empresa.endereco.bairro)}<br />
                  ${escapeHtml(empresa.endereco.cidade)} - ${escapeHtml(empresa.endereco.uf)}<br />
                  CEP ${escapeHtml(empresa.endereco.cep)}
                </p>
              </div>
              <div class="footer-col">
                <h4>Contato Direto</h4>
                ${toTelHref(empresa.contato.telefone) ? `<a href="${escapeHtml(toTelHref(empresa.contato.telefone))}">${escapeHtml(formatTelefoneBr(empresa.contato.telefone))}</a>` : `<span>${escapeHtml(formatTelefoneBr(empresa.contato.telefone))}</span>`}
                <a href="mailto:${escapeHtml(empresa.contato.email)}">${escapeHtml(empresa.contato.email)}</a>
                <p class="top-space">CNPJ ${escapeHtml(empresa.cnpj)}</p>
              </div>
              <div class="footer-col">
                <h4>Legal</h4>
                <a href="/privacidade">Política de Privacidade</a>
                <a href="/termos">Termos de Uso</a>
              </div>
            </div>
            <div class="copyright">
              &copy; ${new Date().getFullYear()} ${escapeHtml(empresa.razaoSocial)}. Todos os direitos reservados.
            </div>
          </div>
        </footer>
      `;
    }

    if (path === "/privacidade") {
      return renderPage({
        title: `Política de Privacidade | ${empresa.razaoSocial}`,
        description: `Política de privacidade institucional da empresa ${empresa.razaoSocial}.`,
        body: `
          ${header()}
          <main class="container legal-wrapper">
            <div class="legal-card">
              <h1>Política de Privacidade</h1>
              <p>Esta página apresenta informações gerais sobre práticas de privacidade, uso técnico do site e tratamento mínimo de informações necessárias para funcionamento, atendimento e segurança da navegação.</p>
              <h2>1. Coleta de informações</h2>
              <p>Poderão ser coletadas informações fornecidas voluntariamente pelo visitante em eventuais contatos, além de dados técnicos básicos de navegação, quando necessários para segurança, estabilidade e melhoria da experiência no site.</p>
              <h2>2. Utilização das informações</h2>
              <p>As informações poderão ser utilizadas para atendimento, retorno de solicitações, controle interno, funcionamento técnico do ambiente e proteção contra uso indevido.</p>
              <h2>3. Compartilhamento</h2>
              <p>Não há comercialização de dados pessoais. Eventual compartilhamento poderá ocorrer somente quando necessário ao cumprimento de obrigação legal, regulatória ou operação técnica indispensável.</p>
              <h2>4. Segurança</h2>
              <p>São adotadas medidas técnicas e organizacionais razoáveis para preservação da integridade e da segurança das informações tratadas neste ambiente digital.</p>
              <h2>5. Contato</h2>
              <p>Para assuntos relacionados a esta política, o visitante poderá utilizar os canais informados na página principal.</p>
            </div>
          </main>
          ${footer()}
        `,
      });
    }

    if (path === "/termos") {
      return renderPage({
        title: `Termos de Uso | ${empresa.razaoSocial}`,
        description: `Termos de uso institucionais da empresa ${empresa.razaoSocial}.`,
        body: `
          ${header()}
          <main class="container legal-wrapper">
            <div class="legal-card">
              <h1>Termos de Uso</h1>
              <p>Ao acessar este site, o visitante concorda com as condições gerais de navegação, uso responsável do conteúdo e observância da legislação aplicável.</p>
              <h2>1. Finalidade do site</h2>
              <p>Este ambiente possui caráter institucional e informativo, com a finalidade de apresentar dados cadastrais, formas de contato e informações gerais relacionadas à empresa.</p>
              <h2>2. Uso adequado</h2>
              <p>O usuário compromete-se a utilizar o site de forma lícita, ética e sem qualquer prática que possa comprometer a disponibilidade, a segurança ou a integridade da estrutura apresentada.</p>
              <h2>3. Atualização de conteúdo</h2>
              <p>As informações exibidas podem ser atualizadas, alteradas ou removidas a qualquer tempo, sem aviso prévio, sempre que necessário para manutenção, adequação ou revisão.</p>
              <h2>4. Limitações</h2>
              <p>O conteúdo deste site possui natureza institucional e informativa, não substituindo validações formais quando estas forem exigidas em situações específicas.</p>
              <h2>5. Contato</h2>
              <p>Para esclarecimentos adicionais, utilize os meios de contato apresentados na página inicial.</p>
            </div>
          </main>
          ${footer()}
        `,
      });
    }

    const enderecoCompleto = `${empresa.endereco.logradouro}, ${empresa.endereco.numero} - ${empresa.endereco.bairro}, ${empresa.endereco.cidade} - ${empresa.endereco.uf}, ${empresa.endereco.cep}`;
    const mapsUrl = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(enderecoCompleto)}`;

    const atividadesSecundariasHtml = empresa.atividadesSecundarias && empresa.atividadesSecundarias.length
        ? `<ul style="margin-top:10px; padding-left: 18px; color: var(--muted);"><li style="margin: 6px 0;">` + empresa.atividadesSecundarias.map((a) => `${escapeHtml(a)}`).join("</li><li style='margin: 6px 0;'>") + `</li></ul>`
        : `<p style="color: var(--muted); font-size: 15px;">Não informado</p>`;

    const homeBody = `
      ${header()}
      <main>
        <section class="hero">
          <div class="container">
            <div class="hero-grid">
              <div class="glass-card hero-main">
                <div class="badge">Empresa ativa &bull; MEI &bull; ${escapeHtml(empresa.endereco.cidade)} / ${escapeHtml(empresa.endereco.uf)}</div>
                <h1>${escapeHtml(empresa.razaoSocial)}</h1>
                <p>${_isPro
                  ? `Empresa regularmente constituída e registrada junto à Receita Federal do Brasil, dedicada a oferecer soluções e serviços com transparência, responsabilidade e compromisso com a excelência no atendimento aos nossos clientes e parceiros comerciais.`
                  : `Página institucional desenvolvida para apresentar informações cadastrais, meios de contato e estrutura básica da empresa com visual dark moderno, navegação elegante e layout profissional.`}</p>
                <div class="hero-actions">
                  <a href="#dados" class="btn btn-primary">Ver dados cadastrais</a>
                  <a href="#contato" class="btn btn-secondary">Entrar em contato</a>
                </div>
                <div class="highlight-box">
                  <div class="highlight"><span class="highlight-dot"></span><div><strong>Situação cadastral:</strong> ${escapeHtml(empresa.situacao)}</div></div>
                  <div class="highlight"><span class="highlight-dot"></span><div><strong>Data de abertura:</strong> ${escapeHtml(empresa.abertura)}</div></div>
                  <div class="highlight"><span class="highlight-dot"></span><div><strong>Atividade principal:</strong> ${escapeHtml(empresa.cnaePrincipal)}</div></div>
                </div>
              </div>
              <div class="glass-card hero-side">
                <div class="mini-stat"><span class="label">CNPJ</span><span class="value">${escapeHtml(empresa.cnpj)}</span></div>
                <div class="mini-stat"><span class="label">Situação</span><span class="value">${escapeHtml(empresa.situacao)}</span></div>
                <div class="mini-stat"><span class="label">Abertura</span><span class="value">${escapeHtml(empresa.abertura)}</span></div>
                <div class="mini-stat"><span class="label">Capital Social</span><span class="value">${escapeHtml(empresa.capitalSocial)}</span></div>
              </div>
            </div>
          </div>
        </section>
        <section id="quem-somos">
          <div class="container">
            <div class="section-head"><h2 class="section-title">Quem Somos</h2><p class="section-text">${_isPro
              ? `Somos uma empresa comprometida com a qualidade e a integridade em todas as nossas operações. Atuamos de forma ética e transparente, buscando sempre a satisfação dos nossos clientes e o desenvolvimento sustentável dos nossos negócios.`
              : `Informações gerais e cadastrais exibidas de forma clara, com foco institucional e navegação simples.`}</p></div>
            <div class="grid-3">
              <div class="card"><h3>Natureza Jurídica</h3><p>${escapeHtml(empresa.naturezaJuridica)}</p></div>
              <div class="card"><h3>Porte</h3><p>${escapeHtml(empresa.porte)}</p></div>
              <div class="card"><h3>MEI</h3><p>${escapeHtml(empresa.mei)}</p></div>
            </div>
          </div>
        </section>
        <section id="dados">
          <div class="container">
            <div class="section-head"><h2 class="section-title">Dados Cadastrais</h2><p class="section-text">${_isPro
              ? `Informações oficiais registradas junto aos órgãos competentes, disponibilizadas para consulta pública e verificação de conformidade empresarial.`
              : `Informações institucionais para referência, contato e validação cadastral.`}</p></div>
            <div class="grid-2">
              <div class="card">
                <h3>Identificação</h3>
                <div class="info-list">
                  <div class="info-item"><strong>Razão social</strong><span>${escapeHtml(empresa.razaoSocial)}</span></div>
                  <div class="info-item"><strong>Nome fantasia</strong><span>${escapeHtml(empresa.nomeFantasia)}</span></div>
                  <div class="info-item"><strong>CNPJ</strong><span>${escapeHtml(empresa.cnpj)}</span></div>
                  <div class="info-item"><strong>Situação</strong><span>${escapeHtml(empresa.situacao)}</span></div>
                  <div class="info-item"><strong>Data de abertura</strong><span>${escapeHtml(empresa.abertura)}</span></div>
                </div>
              </div>
              <div class="card">
                <h3>Atividades</h3>
                <div class="info-list">
                  <div class="info-item"><strong>CNAE principal</strong><span>${escapeHtml(empresa.cnaePrincipal)}</span></div>
                  <div class="info-item"><strong>Atividades secundárias</strong><span>${atividadesSecundariasHtml}</span></div>
                </div>
              </div>
              <div class="card card-large">
                <h3>Endereço</h3>
                <div class="info-list">
                  <div class="info-item"><strong>Logradouro</strong><span>${escapeHtml(empresa.endereco.logradouro)}</span></div>
                  <div class="info-item"><strong>Número</strong><span>${escapeHtml(empresa.endereco.numero)}</span></div>
                  <div class="info-item"><strong>Complemento</strong><span>${escapeHtml(empresa.endereco.complemento || "—")}</span></div>
                  <div class="info-item"><strong>Bairro</strong><span>${escapeHtml(empresa.endereco.bairro)}</span></div>
                  <div class="info-item"><strong>Cidade / UF</strong><span>${escapeHtml(empresa.endereco.cidade)} / ${escapeHtml(empresa.endereco.uf)}</span></div>
                  <div class="info-item"><strong>CEP</strong><span>${escapeHtml(empresa.endereco.cep)}</span></div>
                  <div class="hero-actions" style="margin-top: 16px;"><a class="btn btn-secondary" href="${mapsUrl}" target="_blank" rel="noopener noreferrer">Ver no mapa</a></div>
                </div>
              </div>
              <div class="card">
                <h3>Enquadramento</h3>
                <div class="info-list">
                  <div class="info-item"><strong>Capital social</strong><span>${escapeHtml(empresa.capitalSocial)}</span></div>
                  <div class="info-item"><strong>Porte</strong><span>${escapeHtml(empresa.porte)}</span></div>
                  <div class="info-item"><strong>MEI</strong><span>${escapeHtml(empresa.mei)}</span></div>
                </div>
              </div>
            </div>
          </div>
        </section>
        <section id="contato">
          <div class="container">
            <div class="section-head"><h2 class="section-title">Contato</h2><p class="section-text">${_isPro
              ? `Entre em contato conosco através dos canais oficiais abaixo. Nossa equipe está à disposição para atendê-lo.`
              : `Utilize os canais abaixo para contato direto.`}</p></div>
            <div class="grid-3">
              <div class="card"><h3>Telefone</h3><p>${toTelHref(empresa.contato.telefone) ? `<a href="${escapeHtml(toTelHref(empresa.contato.telefone))}">${escapeHtml(formatTelefoneBr(empresa.contato.telefone))}</a>` : `${escapeHtml(formatTelefoneBr(empresa.contato.telefone))}`}</p></div>
              <div class="card"><h3>E-mail</h3><p><a href="mailto:${escapeHtml(empresa.contato.email)}">${escapeHtml(empresa.contato.email)}</a></p></div>
              <div class="card"><h3>Endereço</h3><p>${escapeHtml(enderecoCompleto)}</p><div class="hero-actions" style="margin-top: 14px;"><a class="btn btn-primary" href="${mapsUrl}" target="_blank" rel="noopener noreferrer">Abrir no Google Maps</a></div></div>
            </div>
          </div>
        </section>
      </main>
      ${footer()}
    `;

    if (path === "/") {
      return renderPage({ title: `${empresa.razaoSocial} | CNPJ ${empresa.cnpj}`, description: `Página institucional da empresa ${empresa.razaoSocial} (CNPJ ${empresa.cnpj}).`, body: homeBody });
    }

    return renderPage({
      title: `Página não encontrada | ${empresa.razaoSocial}`, description: `Conteúdo não encontrado.`,
      body: `${header()}<main class="container legal-wrapper"><div class="legal-card"><h1>404 - Página não encontrada</h1><p>O conteúdo solicitado não está disponível.</p><div class="hero-actions"><a href="/" class="btn btn-primary">Voltar para o início</a></div></div></main>${footer()}`,
      noindex: true,
    });
  },
};
"""


def render_multi_worker_js(entries: Any) -> str:
    """Worker Cloudflare MULTI-CNPJ (Host-aware)."""
    m: dict[str, dict[str, str]] = {}
    items = entries.items() if isinstance(entries, dict) else (
        (e.get("slug"), e) for e in entries
    )
    for slug, e in items:
        slug = (slug or "").strip().lower()
        cnpj = "".join(c for c in str(e.get("cnpj") or "") if c.isdigit())
        token = str(e.get("token") or "").strip()
        if not slug:
            continue
        empresa = e.get("empresa")
        if isinstance(empresa, str) and empresa.strip():
            try:
                empresa = json.loads(empresa)
            except Exception:
                empresa = None
        if not isinstance(empresa, dict):
            empresa = None
        template = str(e.get("template") or "classic").strip()
        m[slug] = {"cnpj": cnpj, "token": token, "empresa": empresa, "template": template}

    base = WORKER_TEMPLATE
    map_js = json.dumps(m, ensure_ascii=False)
    anchor = "const url = new URL(request.url);"
    inject = (
        anchor
        + f"\n    const EMBEDDED_SITE_MAP = {map_js};"
        + '\n    const __host = (request.headers.get("host") || "").toLowerCase().split(":")[0];'
        + '\n    const __sub = __host.split(".")[0];'
        + "\n    const __entry = EMBEDDED_SITE_MAP[__sub] || {};"
    )
    base = base.replace(anchor, inject, 1)
    base = base.replace(
        'const EMBEDDED_DEFAULT_CNPJ = "65144276000199";',
        'const EMBEDDED_DEFAULT_CNPJ = __entry.cnpj || "";', 1,
    )
    base = base.replace(
        'const EMBEDDED_FACEBOOK_DOMAIN_VERIFICATION = "";',
        'const EMBEDDED_FACEBOOK_DOMAIN_VERIFICATION = __entry.token || "";', 1,
    )
    if 'const EMBEDDED_EMPRESA = null;' in base:
        base = base.replace(
            'const EMBEDDED_EMPRESA = null;',
            'const EMBEDDED_EMPRESA = (__entry && __entry.empresa) || null;', 1,
        )
    if 'const EMBEDDED_TEMPLATE = "classic";' in base:
        base = base.replace(
            'const EMBEDDED_TEMPLATE = "classic";',
            'const EMBEDDED_TEMPLATE = (__entry && __entry.template) || "classic";', 1,
        )
    return base
