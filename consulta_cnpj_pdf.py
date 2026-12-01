"""
Gerador de PDF de consultas de CNPJ via API Info Simples.

Uso CLI:
  python consulta_cnpj_pdf.py --token SEU_TOKEN --cnpj 00000000000100
  python consulta_cnpj_pdf.py --token SEU_TOKEN --arquivo cnpjs.txt

Uso Web (app.py):
  python app.py
"""
from __future__ import annotations

import argparse
import io
import re
import sys
from datetime import datetime
from pathlib import Path

import httpx
from fpdf import FPDF

API_URL = "https://api.infosimples.com/api/v2/consultas/receita-federal/cnpj"

BRASAO_PATH = Path(__file__).parent / "static" / "brasao.png"

_PORTE_ABREV = {
    "MICRO EMPRESA": "ME",
    "MICROEMPRESA": "ME",
    "EMPRESA DE PEQUENO PORTE": "EPP",
    "EMPRESA DE MEDIO PORTE": "MEDIO",
    "EMPRESA DE GRANDE PORTE": "GRANDE",
}


def _abreviar_porte(porte: str) -> str:
    if not porte or porte == "********":
        return porte or "********"
    up = porte.strip().upper()
    return _PORTE_ABREV.get(up, porte)


def limpar_cnpj(cnpj: str) -> str:
    return re.sub(r"\D", "", cnpj.strip())


def formatar_cnpj(digits: str) -> str:
    if len(digits) != 14:
        return digits
    return f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"


def formatar_cep(raw: str) -> str:
    d = re.sub(r"\D", "", raw or "")
    if len(d) == 8:
        return f"{d[:2]}.{d[2:5]}-{d[5:]}"
    return raw or ""


def consultar_cnpj(cnpj: str, token: str) -> dict:
    digits = limpar_cnpj(cnpj)
    if len(digits) != 14:
        raise ValueError(f"CNPJ invalido: {cnpj}")

    with httpx.Client(timeout=60) as client:
        resp = client.post(API_URL, data={"cnpj": digits, "token": token})
        resp.raise_for_status()
        payload = resp.json()

    code = payload.get("code")
    if code and code != 200:
        msg = payload.get("code_message", "Erro desconhecido")
        errors = payload.get("errors") or []
        raise RuntimeError(f"API retornou codigo {code}: {msg}. Erros: {errors}")

    data_list = payload.get("data") or []
    if not data_list:
        raise RuntimeError("API retornou dados vazios para este CNPJ.")

    return data_list[0] if isinstance(data_list, list) else data_list


def _gerar_qr_png(cnpj_digits: str) -> io.BytesIO | None:
    try:
        import qrcode
        url = (
            "https://solucoes.receita.fazenda.gov.br/Servicos/cnpjreva/"
            f"cnpjreva_Solicitacao.asp?cnpj={cnpj_digits}"
        )
        qr = qrcode.make(url, box_size=4, border=1)
        buf = io.BytesIO()
        qr.save(buf, format="PNG")
        buf.seek(0)
        return buf
    except ImportError:
        return None


def _gerar_barcode_png(cnpj_digits: str) -> io.BytesIO | None:
    try:
        import barcode
        from barcode.writer import ImageWriter
        code128 = barcode.get_barcode_class("code128")
        writer = ImageWriter()
        writer.set_options({
            "module_width": 0.25,
            "module_height": 8.0,
            "quiet_zone": 1.0,
            "write_text": False,
        })
        bc = code128(cnpj_digits, writer=writer)
        buf = io.BytesIO()
        bc.write(buf, options={"write_text": False})
        buf.seek(0)
        return buf
    except ImportError:
        return None


class PDFComprovante(FPDF):
    """Gera PDF identico ao Comprovante de Inscricao da Receita Federal."""

    LM = 20
    W = 170
    BW = 0.18
    RG = 3.0

    def __init__(self):
        super().__init__()
        self.set_auto_page_break(False)

    def _bs(self):
        self.set_draw_color(0, 0, 0)
        self.set_line_width(self.BW)

    def _cel(self, x, y, w, h, label, value, lsz=6, vsz=8, vstyle="B"):
        self._bs()
        self.rect(x, y, w, h)
        self.set_font("Helvetica", "", lsz)
        self.set_text_color(100, 100, 100)
        self.set_xy(x + 1.5, y + 0.5)
        self.cell(w - 2.5, 2.2, label)
        self.set_font("Helvetica", vstyle, vsz)
        self.set_text_color(0, 0, 0)
        self.set_xy(x + 1.5, y + 3.2)
        self.multi_cell(w - 2.5, 3.0, str(value) if value else "")

    def _header(self, brasao_path: Path | None = None):
        x, W = self.LM, self.W

        # Browser-style print header (date left, about:blank center)
        agora = datetime.now()
        data_header = agora.strftime("%d/%m/%Y, %H:%M")
        self.set_font("Helvetica", "", 7)
        self.set_text_color(128, 128, 128)
        self.set_xy(10, 3)
        self.cell(40, 3, data_header)
        self.cell(W - 40, 3, "about:blank", align="C")

        self.set_text_color(0, 0, 0)
        if brasao_path and brasao_path.exists():
            try:
                self.image(str(brasao_path), x=x + 2, y=10, w=16, h=16)
            except Exception:
                pass
        self.set_font("Helvetica", "B", 12)
        self.set_xy(x, 13)
        self.cell(W, 5, "REPÚBLICA FEDERATIVA DO BRASIL", align="C")
        self.set_font("Helvetica", "B", 10)
        self.set_xy(x, 22)
        self.cell(W, 5, "CADASTRO NACIONAL DA PESSOA JURÍDICA", align="C")

    def gerar_bytes(self, dados: dict) -> bytes:
        self.add_page()
        x, W, rg = self.LM, self.W, self.RG
        self._header(BRASAO_PATH)

        v = lambda k, d="": str(dados.get(k, "") or d)
        cnpj_fmt = v("cnpj") or formatar_cnpj(v("normalizado_cnpj"))
        cnpj_digits = limpar_cnpj(cnpj_fmt)
        matriz = v("matriz_filial", "MATRIZ").upper()
        inscricao = v("inscricao_data") or v("abertura_data")
        constituicao = v("constituicao_data") or v("abertura_data")

        g = round(W * 0.02)
        y = 34
        h = 10
        y_border_start = 8

        # Row 1: NUMERO | COMPROVANTE (centered) | DATA
        w1 = round(W * 0.24)
        w2 = round(W * 0.52)
        w3 = W - w1 - w2
        self._cel(x, y, w1, h, "NÚMERO DE INSCRIÇÃO", f"{cnpj_fmt}\n{matriz}")
        self._bs()
        self.rect(x + w1, y, w2, h)
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(0, 0, 0)
        self.set_xy(x + w1, y + 1.5)
        self.multi_cell(w2, 3.5, "COMPROVANTE DE INSCRIÇÃO E DE\nSITUAÇÃO CADASTRAL", align="C")
        self._cel(x + w1 + w2, y, w3, h, "DATA DE INSCRIÇÃO NO CNPJ", inscricao)

        # Row 2: NOME | DATA CONSTITUICAO
        y += h + rg
        h = 8
        c1 = round(W * 0.76)
        c2 = W - c1
        self._cel(x, y, c1, h, "NOME EMPRESARIAL", v("razao_social"))
        self._cel(x + c1, y, c2, h, "DATA DE CONSTITUIÇÃO", constituicao)

        # Row 3: TITULO | gap | PORTE
        y += h + rg
        c1 = round(W * 0.88)
        c2 = W - c1 - g
        self._cel(x, y, c1, h, "TÍTULO DO ESTABELECIMENTO (NOME DE FANTASIA)", v("nome_fantasia"))
        self._cel(x + c1 + g, y, c2, h, "PORTE", _abreviar_porte(v("porte")))

        # Row 4: ATIVIDADE PRINCIPAL
        y += h + rg
        self._cel(x, y, W, h, "CÓDIGO E DESCRIÇÃO DA ATIVIDADE ECONÔMICA PRINCIPAL (*)", v("atividade_economica"))

        # Row 5: ATIVIDADES SECUNDARIAS (variable height)
        y += h + rg
        sec_lista = dados.get("atividade_economica_secundaria_lista") or []
        sec_text = v("atividade_economica_secundaria")
        if sec_lista:
            linhas = []
            for item in sec_lista:
                if isinstance(item, dict):
                    cod = item.get("codigo", "")
                    desc = item.get("descricao", "")
                    linhas.append(f"{cod} - {desc}" if cod else desc)
                else:
                    linhas.append(str(item))
            sec_text = "\n".join(linhas)
        n_sec = max(1, sec_text.count("\n") + 1) if sec_text else 1
        h_sec = max(8, 4 + n_sec * 3.0)
        self._cel(x, y, W, h_sec, "CÓDIGO E DESCRIÇÃO DAS ATIVIDADES ECONÔMICAS SECUNDÁRIAS (*)", sec_text or "********")

        # Row 6: NATUREZA JURIDICA
        y += h_sec + rg
        h = 8
        self._cel(x, y, W, h, "CÓDIGO E DESCRIÇÃO DA NATUREZA JURÍDICA", v("natureza_juridica"))

        # Row 7: LOGRADOURO | gap | NUMERO | gap | COMPLEMENTO
        y += h + rg
        c1 = round(W * 0.50)
        c2 = round(W * 0.10)
        c3 = W - c1 - g - c2 - g
        self._cel(x, y, c1, h, "LOGRADOURO", v("endereco_logradouro"))
        self._cel(x + c1 + g, y, c2, h, "NÚMERO", v("endereco_numero"))
        self._cel(x + c1 + g + c2 + g, y, c3, h, "COMPLEMENTO", v("endereco_complemento"))

        # Row 8: CEP | gap | BAIRRO | gap | MUNICIPIO | gap | UF
        y += h + rg
        c1 = round(W * 0.18)
        c2 = round(W * 0.30)
        c3 = round(W * 0.36)
        c4 = W - c1 - g - c2 - g - c3 - g
        self._cel(x, y, c1, h, "CEP", formatar_cep(v("endereco_cep")))
        self._cel(x + c1 + g, y, c2, h, "BAIRRO/DISTRITO", v("endereco_bairro"))
        self._cel(x + c1 + g + c2 + g, y, c3, h, "MUNICÍPIO", v("endereco_municipio"))
        self._cel(x + c1 + g + c2 + g + c3 + g, y, c4, h, "UF", v("endereco_uf"))

        # Row 9: EMAIL | gap | TELEFONE
        y += h + rg
        c1 = round(W * 0.50)
        c2 = W - c1 - g
        self._cel(x, y, c1, h, "ENDEREÇO ELETRÔNICO", v("email"))
        self._cel(x + c1 + g, y, c2, h, "TELEFONE", v("telefone"))

        # Row 10: EFR
        y += h + rg
        self._cel(x, y, W, h, "ENTE FEDERATIVO RESPONSÁVEL (EFR)", v("efr"))

        # Row 11: SITUACAO | gap | DATA SITUACAO
        y += h + rg
        c1 = round(W * 0.64)
        c2 = W - c1 - g
        self._cel(x, y, c1, h, "SITUAÇÃO CADASTRAL", v("situacao_cadastral"))
        self._cel(x + c1 + g, y, c2, h, "DATA DA SITUAÇÃO CADASTRAL", v("situacao_cadastral_data"))

        # Row 12: MOTIVO
        y += h + rg
        self._cel(x, y, W, h, "MOTIVO DE SITUAÇÃO CADASTRAL", "")

        # Row 13: SITUACAO ESPECIAL | gap | DATA ESPECIAL
        y += h + rg
        c1 = round(W * 0.64)
        c2 = W - c1 - g
        self._cel(x, y, c1, h, "SITUAÇÃO ESPECIAL", v("situacao_especial"))
        self._cel(x + c1 + g, y, c2, h, "DATA DA SITUAÇÃO ESPECIAL", v("situacao_especial_data"))

        # Row 14: QR | gap | BARCODE (table-last: no margin after)
        y += h + rg
        qr_w = round(W * 0.28)
        bc_w = W - qr_w - g
        row_h = 30
        self._bs()
        self.rect(x, y, qr_w, row_h)
        self.rect(x + qr_w + g, y, bc_w, row_h)
        self.set_font("Helvetica", "", 6)
        self.set_text_color(100, 100, 100)
        self.set_xy(x + 1.5, y + 0.5)
        self.cell(qr_w - 2.5, 2.2, "CÓDIGO QR")
        self.set_xy(x + qr_w + g + 1.5, y + 0.5)
        self.cell(bc_w - 2.5, 2.2, "CÓDIGO DE BARRAS")
        self.set_text_color(0, 0, 0)

        qr_buf = _gerar_qr_png(cnpj_digits)
        if qr_buf:
            qr_sz = min(qr_w - 6, row_h - 6)
            self.image(qr_buf, x=x + (qr_w - qr_sz) / 2, y=y + (row_h - qr_sz) / 2 + 1, w=qr_sz, h=qr_sz)

        bc_buf = _gerar_barcode_png(cnpj_digits)
        if bc_buf:
            bc_img_w = bc_w - 10
            bc_img_h = row_h - 8
            bc_x = x + qr_w + g + (bc_w - bc_img_w) / 2
            self.image(bc_buf, x=bc_x, y=y + 5, w=bc_img_w, h=bc_img_h)

        y_border_end = y + row_h

        # Outer border around all content fields
        self.set_draw_color(0, 0, 0)
        self.set_line_width(0.4)
        self.rect(x - 1, y_border_start - 1, W + 2, y_border_end - y_border_start + 2)
        self.set_line_width(self.BW)

        # Disclaimer (below border)
        y = y_border_end + 3
        self.set_font("Helvetica", "I", 5.5)
        self.set_text_color(0, 0, 0)
        self.set_xy(x, y)
        self.multi_cell(W, 2.2, "(*) A dispensa de alvarás e licenças é direito do empreendedor que atende aos requisitos constantes na Resolução CGSIM nº 51, de 11 de junho de 2019, ou da legislação própria encaminhada ao CGSIM pelos entes federativos, não tendo a Receita Federal qualquer responsabilidade quanto às atividades dispensadas.")
        y = self.get_y() + 6

        # Footer (below disclaimer)
        self.set_font("Helvetica", "", 7)
        self.set_xy(x, y)
        self.cell(W, 3, "Aprovado pela Instrução Normativa RFB nº 2.119, de 06 de dezembro de 2022.")
        y += 5
        self.set_xy(x, y)
        agora_data = datetime.now().strftime("%d/%m/%Y")
        agora_hora = datetime.now().strftime("%H:%M:%S")
        self.cell(W / 2, 3, f"Emitido no dia {agora_data} às {agora_hora} (data e hora de Brasília).")
        self.set_xy(x + W / 2, y)
        self.cell(W / 2, 3, "Página: 1/1", align="R")

        return self.output()

    def gerar(self, dados: dict, caminho: str):
        pdf_bytes = self.gerar_bytes(dados)
        Path(caminho).write_bytes(pdf_bytes)


def main():
    parser = argparse.ArgumentParser(description="Consulta CNPJ via Info Simples e gera PDF")
    parser.add_argument("--token", required=True, help="Token da API Info Simples")
    parser.add_argument("--cnpj", nargs="*", help="Um ou mais CNPJs para consultar")
    parser.add_argument("--arquivo", help="Arquivo .txt com um CNPJ por linha")
    parser.add_argument("--saida", default="pdfs_cnpj", help="Pasta de saida (padrao: pdfs_cnpj)")
    args = parser.parse_args()

    cnpjs: list[str] = []
    if args.cnpj:
        cnpjs.extend(args.cnpj)
    if args.arquivo:
        path = Path(args.arquivo)
        if not path.exists():
            print(f"Arquivo nao encontrado: {args.arquivo}")
            sys.exit(1)
        cnpjs.extend(line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip())

    if not cnpjs:
        print("Nenhum CNPJ informado. Use --cnpj ou --arquivo.")
        sys.exit(1)

    pasta_saida = Path(args.saida)
    pasta_saida.mkdir(parents=True, exist_ok=True)

    total = len(cnpjs)
    ok = erros = 0

    for i, cnpj_raw in enumerate(cnpjs, 1):
        digits = limpar_cnpj(cnpj_raw)
        cnpj_fmt = formatar_cnpj(digits) if len(digits) == 14 else cnpj_raw
        print(f"\n[{i}/{total}] Consultando {cnpj_fmt} ...")

        try:
            dados = consultar_cnpj(cnpj_raw, args.token)
        except Exception as e:
            print(f"  ERRO na consulta: {e}")
            erros += 1
            continue

        caminho_pdf = pasta_saida / f"cnpj_{digits}.pdf"
        try:
            PDFComprovante().gerar(dados, str(caminho_pdf))
            print(f"  PDF salvo: {caminho_pdf}")
            ok += 1
        except Exception as e:
            print(f"  ERRO ao gerar PDF: {e}")
            erros += 1

    print(f"\nConcluido: {ok} PDF(s) gerado(s), {erros} erro(s).")
    if ok:
        print(f"Pasta de saida: {pasta_saida.resolve()}")


if __name__ == "__main__":
    main()
