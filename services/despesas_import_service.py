# services/despesas_import_service.py - Importação e Geração de Planilhas de Despesas
# =============================================================================

import os
import csv
import re
from datetime import datetime
from typing import List, Dict, Tuple, Any

EXEMPLOS_MODELO = [
    {
        "data": "2026-10-01",
        "categoria": "moto_manutencao",
        "descricao": "Troca de óleo Titan 160",
        "valor": "45.00",
        "numero_nf": "10293",
        "observacoes": "Troca preventiva oficina central"
    },
    {
        "data": "2026-10-02",
        "categoria": "insumos_nf",
        "descricao": "10kg Queijo Mussarela",
        "valor": "380.50",
        "numero_nf": "49201",
        "observacoes": "Atacadão Dois Irmãos"
    },
    {
        "data": "2026-10-03",
        "categoria": "combustivel",
        "descricao": "Gasolina entregas",
        "valor": "50.00",
        "numero_nf": "",
        "observacoes": "Comprovante tanque moto 01"
    }
]

MAPA_CATEGORIAS_NORMALIZACAO = {
    # Moto / Entregador
    "moto": "moto_manutencao",
    "moto_manutencao": "moto_manutencao",
    "manutencao moto": "moto_manutencao",
    "manutenção moto": "moto_manutencao",
    "entregador": "moto_manutencao",
    "moto / entregador": "moto_manutencao",
    "manutencao moto / entregador": "moto_manutencao",
    "manutenção moto / entregador": "moto_manutencao",

    # Combustível
    "combustivel": "combustivel",
    "combustível": "combustivel",
    "gasolina": "combustivel",
    "abastecimento": "combustivel",

    # Insumos / NF
    "insumo": "insumos_nf",
    "insumos": "insumos_nf",
    "insumos_nf": "insumos_nf",
    "nf": "insumos_nf",
    "nota fiscal": "insumos_nf",
    "fornecedor": "insumos_nf",
    "compras": "insumos_nf",
    "nf de insumos / fornecedor": "insumos_nf",
    "nf de insumos": "insumos_nf",

    # Custos Fixos
    "fixo": "fixo",
    "fixos": "fixo",
    "custos fixos": "fixo",
    "aluguel": "fixo",
    "luz": "fixo",
    "energia": "fixo",
    "agua": "fixo",
    "água": "fixo",
    "internet": "fixo",

    # Outros
    "outro": "outros",
    "outros": "outros",
    "outros gastos": "outros",
    "outros gastos operacionais": "outros",
}


def normalizar_categoria(cat_raw: str) -> str:
    """Normaliza o texto digitado na planilha para as chaves padrão do banco."""
    if not cat_raw:
        return "outros"
    clean = str(cat_raw).strip().lower()
    return MAPA_CATEGORIAS_NORMALIZACAO.get(clean, "outros")


def normalizar_data(data_raw: Any) -> str | None:
    """
    Normaliza datas nos formatos:
    - YYYY-MM-DD
    - DD/MM/YYYY
    - datetime / date de células Excel
    Retorna YYYY-MM-DD ou None se inválido.
    """
    if data_raw is None:
        return None

    if isinstance(data_raw, datetime):
        return data_raw.strftime("%Y-%m-%d")

    # Objeto date puro do Python
    if hasattr(data_raw, "strftime"):
        return data_raw.strftime("%Y-%m-%d")

    s = str(data_raw).strip().replace("\\", "-").replace("/", "-")
    if not s:
        return None

    # Cortar horas se vier timestamp YYYY-MM-DD HH:MM:SS
    if " " in s:
        s = s.split(" ")[0].strip()

    # Formato YYYY-MM-DD
    m_iso = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", s)
    if m_iso:
        y, m, d = m_iso.groups()
        return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"

    # Formato DD-MM-YYYY
    m_br = re.match(r"^(\d{1,2})-(\d{1,2})-(\d{4})$", s)
    if m_br:
        d, m, y = m_br.groups()
        return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"

    return None


def normalizar_valor(val_raw: Any) -> float | None:
    """
    Normaliza valores monetários aceitando float, int, '380.50', '380,50' ou 'R$ 380,50'.
    Retorna float positivo ou None se inválido.
    """
    if val_raw is None:
        return None

    if isinstance(val_raw, (int, float)):
        return float(val_raw) if val_raw > 0 else None

    s = str(val_raw).strip().replace("R$", "").replace("r$", "").replace(" ", "")
    if not s:
        return None

    try:
        # Se contiver vírgula como decimal (ex: 1.250,50 ou 380,50)
        if "," in s:
            s = s.replace(".", "").replace(",", ".")
        val = float(s)
        return val if val > 0 else None
    except Exception:
        return None


def gerar_modelo_despesas(caminho_destino: str) -> bool:
    """
    Gera a planilha modelo estruturada (Excel .xlsx ou CSV com fallback).
    """
    if not caminho_destino:
        return False

    caminho = str(caminho_destino).strip()
    ext = os.path.splitext(caminho)[1].lower()

    cabecalhos = ["data", "categoria", "descricao", "valor", "numero_nf", "observacoes"]

    if ext in [".xlsx", ".xls"]:
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Despesas Point Lanches"

            # Estilo do Cabeçalho (Azul Point #0284C7)
            fill_header = PatternFill(start_color="0284C7", end_color="0284C7", fill_type="solid")
            font_header = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
            align_center = Alignment(horizontal="center", vertical="center")
            align_left = Alignment(horizontal="left", vertical="center")
            align_right = Alignment(horizontal="right", vertical="center")

            border_thin = Side(style="thin", color="CCCCCC")
            box_border = Border(left=border_thin, right=border_thin, top=border_thin, bottom=border_thin)

            ws.append(cabecalhos)
            for col_idx in range(1, len(cabecalhos) + 1):
                cell = ws.cell(row=1, column=col_idx)
                cell.fill = fill_header
                cell.font = font_header
                cell.alignment = align_center

            # Linhas de exemplo
            font_exemplo = Font(name="Segoe UI", size=10, italic=False)
            for ex in EXEMPLOS_MODELO:
                ws.append([
                    ex["data"],
                    ex["categoria"],
                    ex["descricao"],
                    float(ex["valor"]),
                    ex["numero_nf"],
                    ex["observacoes"]
                ])
                cur_row = ws.max_row
                for col_idx in range(1, len(cabecalhos) + 1):
                    c = ws.cell(row=cur_row, column=col_idx)
                    c.font = font_exemplo
                    c.border = box_border
                    if col_idx in [1, 2, 5]:
                        c.alignment = align_center
                    elif col_idx == 4:
                        c.alignment = align_right
                        c.number_format = '#,##0.00'
                    else:
                        c.alignment = align_left

            # Ajuste de largura das colunas
            larguras = {"A": 14, "B": 24, "C": 35, "D": 15, "E": 18, "F": 40}
            for col_letter, w in larguras.items():
                ws.column_dimensions[col_letter].width = w

            wb.save(caminho)
            return True
        except Exception as e:
            print(f"Aviso: Erro ao gerar com openpyxl, gerando fallback CSV: {e}")
            caminho_csv = os.path.splitext(caminho)[0] + ".csv"
            return _gerar_modelo_csv(caminho_csv, cabecalhos)

    return _gerar_modelo_csv(caminho, cabecalhos)


def _gerar_modelo_csv(caminho: str, cabecalhos: list[str]) -> bool:
    """Gera o arquivo CSV com codificação UTF-8 com BOM para Excel no Windows."""
    with open(caminho, mode="w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(cabecalhos)
        for ex in EXEMPLOS_MODELO:
            writer.writerow([
                ex["data"],
                ex["categoria"],
                ex["descricao"],
                ex["valor"],
                ex["numero_nf"],
                ex["observacoes"]
            ])
    return True


def parse_planilha_despesas(caminho_arquivo: str) -> Tuple[List[Dict[str, Any]], List[str], float]:
    """
    Lê e valida uma planilha Excel (.xlsx) ou CSV.
    Retorna: (lista_despesas_validas, lista_avisos_linhas_ignoradas, valor_total_somado)
    """
    if not os.path.exists(caminho_arquivo):
        raise FileNotFoundError(f"Arquivo não encontrado: {caminho_arquivo}")

    ext = os.path.splitext(caminho_arquivo)[1].lower()
    linhas_brutas = []

    if ext in [".xlsx", ".xls"]:
        import openpyxl
        wb = openpyxl.load_workbook(caminho_arquivo, data_only=True)
        ws = wb.active
        for row in ws.iter_rows(values_only=True):
            if any(cell is not None and str(cell).strip() != "" for cell in row):
                linhas_brutas.append(list(row))
    else:
        # Tenta detectar delimitador ';' ou ','
        with open(caminho_arquivo, mode="r", encoding="utf-8-sig", errors="replace") as f:
            sample = f.read(2048)
            f.seek(0)
            delim = ";" if sample.count(";") >= sample.count(",") else ","
            reader = csv.reader(f, delimiter=delim)
            for row in reader:
                if any(str(c).strip() != "" for c in row):
                    linhas_brutas.append(row)

    if not linhas_brutas:
        return [], ["O arquivo informado está completamente vazio."], 0.0

    # Localizar cabeçalhos
    cabecalho_idx = 0
    headers_map = {}
    for idx, row in enumerate(linhas_brutas[:5]):
        str_row = [str(c or "").lower().strip() for c in row]
        if any(h in str_row for h in ["data", "descricao", "descrição", "valor"]):
            cabecalho_idx = idx
            for col_i, col_name in enumerate(str_row):
                if col_name in ["data", "dia", "data_pagamento"]:
                    headers_map["data"] = col_i
                elif col_name in ["categoria", "tipo", "tipo_categoria", "cat"]:
                    headers_map["categoria"] = col_i
                elif col_name in ["descricao", "descrição", "item", "motivo"]:
                    headers_map["descricao"] = col_i
                elif col_name in ["valor", "preco", "preço", "custo", "total"]:
                    headers_map["valor"] = col_i
                elif col_name in ["numero_nf", "nf", "nota", "recibo", "nota fiscal"]:
                    headers_map["numero_nf"] = col_i
                elif col_name in ["observacoes", "observações", "obs"]:
                    headers_map["observacoes"] = col_i
            break

    # Se não achou por nome, assume ordem padrão: data, categoria, descricao, valor, nf, obs
    if "descricao" not in headers_map or "valor" not in headers_map:
        headers_map = {
            "data": 0,
            "categoria": 1,
            "descricao": 2,
            "valor": 3,
            "numero_nf": 4,
            "observacoes": 5
        }

    despesas_validas = []
    avisos = []
    valor_total = 0.0

    linhas_dados = linhas_brutas[cabecalho_idx + 1:]
    for lin_no, row in enumerate(linhas_dados, start=cabecalho_idx + 2):
        def _get(col_key):
            idx = headers_map.get(col_key)
            if idx is not None and idx < len(row):
                return row[idx]
            return None

        data_val = _get("data")
        cat_val = _get("categoria")
        desc_val = _get("descricao")
        preco_val = _get("valor")
        nf_val = _get("numero_nf")
        obs_val = _get("observacoes")

        desc_str = str(desc_val or "").strip()
        if not desc_str:
            avisos.append(f"Linha {lin_no}: Ignorada (Descrição do gasto vazia).")
            continue

        valor_float = normalizar_valor(preco_val)
        if valor_float is None or valor_float <= 0:
            avisos.append(f"Linha {lin_no}: Ignorada ('{desc_str}' possui valor inválido '{preco_val}').")
            continue

        data_str = normalizar_data(data_val)
        if not data_str:
            data_str = datetime.now().strftime("%Y-%m-%d")
            avisos.append(f"Linha {lin_no}: Data '{data_val}' inválida, assumida a data de hoje ({data_str}).")

        cat_str = normalizar_categoria(cat_val)
        nf_str = str(nf_val or "").strip()
        obs_str = str(obs_val or "").strip()

        despesas_validas.append({
            "data_pagamento": data_str,
            "tipo_categoria": cat_str,
            "descricao": desc_str,
            "valor": valor_float,
            "numero_nf": nf_str,
            "observacoes": obs_str
        })
        valor_total += valor_float

    return despesas_validas, avisos, valor_total
