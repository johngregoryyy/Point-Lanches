# printer/ticket_formatter.py - Formatação ESC/POS Elgin i8 (80mm / 48 colunas / Destaque 2X)
# =============================================================================

import re
import textwrap
from datetime import datetime
from printer.escpos_printer import (
    _encode, CMD_INIT, CMD_ALIGN_LEFT, CMD_ALIGN_CENTER,
    CMD_BOLD_ON, CMD_BOLD_OFF, CMD_FEED_LINE, CMD_CUT,
    CMD_CODEPAGE_CP850
)
from config import ESTABELECIMENTO, TELEFONES, PRINTER_COLUMNS

COL     = PRINTER_COLUMNS          # 48 colunas (modo normal)

# Comandos ESC/POS de fonte aumentada para Itens do Pedido e Observações
# Utiliza Altura Dupla (GS ! \x01), aumentando a altura do caractere em 100% com
# largura de 48 colunas mantida para perfeita legibilidade na comanda da cozinha.
CMD_ITEM_ON  = b'\x1d!\x01\x1bE\x01'          # GS ! \x01 (Altura Dupla) + Negrito
CMD_OBS_ON   = b'\x1d!\x01\x1bE\x00'          # GS ! \x01 (Altura Dupla)
CMD_ITEM_OFF = b'\x1d!\x00\x1b!\x00\x1bE\x00' # Retorno à fonte padrão

# Letras brancas em fundo preto
CMD_INVERTIDO_ON  = b'\x1dB\x01'
CMD_INVERTIDO_OFF = b'\x1dB\x00'


def _linha(char="=") -> bytes:
    return _encode(char * COL) + CMD_FEED_LINE


def _centro(text: str, bold=False) -> bytes:
    text = text[:COL]
    data = CMD_ALIGN_CENTER
    if bold:
        data += CMD_BOLD_ON
    data += _encode(text.center(COL)) + CMD_FEED_LINE
    if bold:
        data += CMD_BOLD_OFF
    return data


def _esquerda(text: str, bold=False) -> bytes:
    text = text[:COL]
    data = CMD_ALIGN_LEFT
    if bold:
        data += CMD_BOLD_ON
    data += _encode(text) + CMD_FEED_LINE
    if bold:
        data += CMD_BOLD_OFF
    return data


def _col2(left: str, right: str, bold=False) -> bytes:
    right = right[-COL:]
    left  = left[:COL - len(right)]
    line  = left.ljust(COL - len(right)) + right
    data  = CMD_ALIGN_LEFT
    if bold:
        data += CMD_BOLD_ON
    data += _encode(line[:COL]) + CMD_FEED_LINE
    if bold:
        data += CMD_BOLD_OFF
    return data


def _col3(qty: str, name: str, val: str) -> bytes:
    """4 + (COL-12) + 8 = COL colunas."""
    qty_w  = 4
    val_w  = 8
    name_w = COL - qty_w - val_w
    line   = qty[:qty_w].ljust(qty_w) + name[:name_w].ljust(name_w) + val[:val_w].rjust(val_w)
    return CMD_ALIGN_LEFT + _encode(line[:COL]) + CMD_FEED_LINE


def _grande(texto: str, largura: int = 2, altura: int = 2, centro: bool = False, invertido: bool = False) -> bytes:
    """
    Texto em negrito, ampliado 'largura' x 'altura' vezes (GS ! n), quebrado sem cortar palavras.
    Invertido: letras brancas numa faixa preta de ponta a ponta (GS B 1).
    """
    col = COL // largura
    buf = CMD_ALIGN_LEFT + CMD_BOLD_ON + b"\x1d!" + bytes([(largura - 1) << 4 | (altura - 1)])
    if invertido:
        buf += CMD_INVERTIDO_ON
    for parte in textwrap.wrap(texto, width=col) or [""]:
        if centro or invertido:
            parte = parte.center(col)
        buf += _encode(parte if invertido else parte.rstrip()) + CMD_FEED_LINE
    if invertido:
        buf += CMD_INVERTIDO_OFF
    return buf + CMD_ITEM_OFF


def _grande_2_lados(esquerda: str, direita: str, largura: int = 2, altura: int = 2) -> bytes:
    """Texto à esquerda e valor à direita. Se não couber, o valor desce para a linha de baixo."""
    col = COL // largura
    linhas = textwrap.wrap(esquerda, width=col) or [""]
    if len(linhas[-1]) + 1 + len(direita) <= col:
        linhas[-1] = linhas[-1].ljust(col - len(direita)) + direita
    else:
        linhas.append(direita.rjust(col))
    return (CMD_ALIGN_LEFT + CMD_BOLD_ON + b"\x1d!" + bytes([(largura - 1) << 4 | (altura - 1)])
            + b"".join(_encode(l) + CMD_FEED_LINE for l in linhas) + CMD_ITEM_OFF)


def _destaque(texto: str) -> bytes:
    """Maior tamanho que cabe em uma linha: 3x3 até 16 letras; acima disso, 2x3."""
    return _grande(texto, 3 if len(texto) <= COL // 3 else 2, 3)


def _reais(valor) -> str:
    return f"R$ {float(valor or 0):.2f}".replace(".", ",")


def _formatar_item_aumentado(qtd_str: str, nome: str, val_str: str, obs: str = "") -> bytes:
    """
    Formata o item do pedido e suas observações em fonte aumentada (Altura Dupla GS ! \x01).
    A largura se mantém em 48 colunas na Elgin i8, permitindo que a linha inteira
    (Qtd, Nome do Item, Valor) apareça em tamanho aumentado e perfeitamente legível na cozinha.
    Nomes longos e observações são quebrados de forma inteligente sem cortar palavras.
    """
    qty_w  = 4
    val_w  = 8
    name_w = COL - qty_w - val_w  # 36 colunas

    buf = b""

    # Quebra inteligente do nome caso ultrapasse 36 colunas
    partes_nome = textwrap.wrap(nome, width=name_w)
    if not partes_nome:
        partes_nome = [nome[:name_w]]

    # Primeira linha: [QTD ] + [NOME (parte 1)] + [   VALOR]
    primeira_linha = qtd_str[:qty_w].ljust(qty_w) + partes_nome[0].ljust(name_w) + val_str[:val_w].rjust(val_w)
    buf += CMD_ALIGN_LEFT + CMD_ITEM_ON + _encode(primeira_linha[:COL]) + CMD_FEED_LINE

    # Linhas seguintes do nome (se o nome foi quebrado)
    for sobra in partes_nome[1:]:
        linha_sobra = (" " * qty_w) + sobra.ljust(name_w)
        buf += CMD_ITEM_ON + _encode(linha_sobra[:COL]) + CMD_FEED_LINE

    # Observações (em fonte aumentada também)
    if obs:
        prefixo = "  >> Obs: "
        largura_obs = COL - len(prefixo)
        partes_obs = textwrap.wrap(obs, width=largura_obs)
        if not partes_obs:
            partes_obs = [obs]

        for idx, p_obs in enumerate(partes_obs):
            prefix = prefixo if idx == 0 else (" " * len(prefixo))
            l_obs = prefix + p_obs
            buf += CMD_OBS_ON + _encode(l_obs[:COL]) + CMD_FEED_LINE

    buf += CMD_ITEM_OFF
    return buf


def _is_bebida(item: dict) -> bool:
    """Identifica se o item é da categoria Bebidas."""
    if item.get("eh_bebida"):
        return True
    cat = str(item.get("categoria", "")).lower().strip()
    if any(k in cat for k in ["bebida", "refrigerante", "cerveja", "suco", "agua", "água"]):
        return True
    nome = str(item.get("nome", "")).lower()
    palavras = ["coca", "pepsi", "guaraná", "guarana", "refrigerante", "água", "agua", "cerveja", "suco", "lata 350ml", "lata 475ml", "2 litros", "600 ml"]
    return any(p in nome for p in palavras)


def _is_combo(item: dict) -> bool:
    """Combo é comida que já vem com bebida: fica com os lanches, mas também pede o aviso de bebida."""
    return bool(re.search(r"\bcombos?\b", f"{item.get('categoria') or ''} {item.get('nome') or ''}", re.IGNORECASE))


def pedido_do_banco_para_ticket(p: dict) -> dict:
    """Converte uma linha da tabela 'pedidos' (endereco_rua, endereco_num...) para as chaves de formatar_ticket."""
    return {
        "cliente_nome": p.get("cliente_nome") or "",
        "cliente_fone": p.get("cliente_fone") or "",
        "rua":          p.get("endereco_rua") or "",
        "numero":       str(p.get("endereco_num") or ""),
        "complemento":  p.get("endereco_comp") or "",
        "bairro":       p.get("endereco_bairro") or "",
        "referencia":   p.get("endereco_ref") or "",
        "subtotal":     p.get("subtotal") or 0,
        "taxa_entrega": p.get("taxa_entrega") or 0,
        "total":        p.get("total") or 0,
        "forma_pgto":   p.get("forma_pgto") or "",
        "valor_pago":   p.get("valor_pago") or 0,
        "troco":        p.get("troco") or 0,
        "criado_em":    p.get("criado_em") or "",
    }


def formatar_ticket(pedido: dict, itens: list, numero: int) -> bytes:
    """
    Gera os bytes ESC/POS do cupom. O entregador precisa ler sem esforço: endereço, total e pagamento saem nas
    maiores letras, e pedido com bebida termina com um aviso em faixa preta.
    """
    try:  # Reimpressão: vale a data da venda
        data = datetime.strptime(str(pedido.get("criado_em") or "")[:16].replace("T", " "), "%Y-%m-%d %H:%M")
    except ValueError:
        data = datetime.now()

    bebidas = [i for i in itens if _is_bebida(i)]
    outros  = [i for i in itens if not _is_bebida(i)]

    buf = CMD_INIT + CMD_CODEPAGE_CP850  # CP850 garante ç, ã, õ, é, ê, ü na Elgin i8

    # ── 1. Cabeçalho ──
    buf += _grande(ESTABELECIMENTO, centro=True)
    buf += _centro(TELEFONES)
    buf += _centro("DOCUMENTO NÃO FISCAL")
    buf += _linha("=")
    buf += _grande_2_lados(f"PEDIDO #{numero:03d}", data.strftime("%H:%M"))
    buf += _esquerda(data.strftime("%d/%m/%Y"))

    # ── 2. Cliente (só o que foi informado) ──
    nome_cli = (pedido.get("cliente_nome") or "").strip().upper()
    fone_cli = (pedido.get("cliente_fone") or "").strip()
    if nome_cli:
        buf += _grande(nome_cli)
    if fone_cli:
        buf += _grande(f"FONE {fone_cli}")

    # ── 3. Endereço ──
    rua, num, comp, bairro, ref = (str(pedido.get(k) or "").strip().upper()
                                   for k in ("rua", "numero", "complemento", "bairro", "referencia"))
    retirada = not num and (re.search(r"\bRETIRA|\bBALC[ÃA]O\b", rua) or (not rua and not pedido.get("taxa_entrega")))
    if retirada:
        buf += _grande("RETIRADA NO BALCÃO", invertido=True)
    else:
        buf += _grande("ENTREGA", invertido=True)
        endereco = rua + (f", {num}" if num else "")
        if endereco:
            buf += _grande(endereco, 2, 3)
    if comp:
        buf += _grande(comp, 2, 3)
    if bairro:
        buf += _grande(f"BAIRRO {bairro}")
    if ref:
        buf += _grande(f"REF: {ref}")
    buf += _linha("-")

    # ── 4. Itens de comida ──
    for item in outros:
        qtd = item.get("quantidade", 1)
        buf += _formatar_item_aumentado(
            qtd_str=f"{qtd}x",
            nome=item.get("nome", ""),
            val_str=f"{qtd * item.get('preco_unit', 0.0):.2f}".replace(".", ","),
            obs=(item.get("observacao") or "").strip()
        )
        if _is_combo(item):
            buf += _grande("COMBO COM BEBIDA", invertido=True)

    # ── 5. Bebidas: faixa preta e letras no dobro do tamanho ──
    if bebidas:
        buf += _grande("BEBIDAS", invertido=True)
        for item in bebidas:
            qtd = item.get("quantidade", 1)
            buf += _grande_2_lados(f"{qtd}x {item.get('nome', '').upper()}",
                                   f"{qtd * item.get('preco_unit', 0.0):.2f}".replace(".", ","))
            obs = (item.get("observacao") or "").strip()
            if obs:
                buf += _grande(f"Obs: {obs}")

    # ── 6. Totais ──
    buf += _linha("-")
    buf += _grande_2_lados("Subtotal", _reais(pedido.get("subtotal")))
    buf += _grande_2_lados("Taxa entrega", _reais(pedido.get("taxa_entrega")))
    buf += _linha("=")
    total = _reais(pedido.get("total"))
    buf += _grande_2_lados("TOTAL", total, 3 if len(total) + 6 <= COL // 3 else 2, 3)
    buf += _linha("=")

    # ── 7. Pagamento ──
    forma      = str(pedido.get("forma_pgto") or "").strip().upper()
    pix_status = str(pedido.get("pix_status") or "").strip().upper()

    if not forma:
        buf += _grande("FORMA DE PAGAMENTO NÃO DEFINIDA", 2, 3)
    else:
        buf += _grande("PAGAMENTO")
        if "PIX" in forma:
            status = forma + " " + pix_status
            if "NÃO PAGO" in status or "NAO PAGO" in status:
                buf += _destaque("PIX - NÃO PAGO")
            elif "PAGO" in status:
                buf += _destaque("PIX (PAGO)")
            else:  # Em branco: caixas para marcar à caneta
                buf += _destaque("PIX")
                buf += _grande("[  ] PAGO  [  ] NÃO PAGO", 2, 2)
        else:
            buf += _destaque(forma)
            if "DINHEIRO" in forma:
                if (pedido.get("valor_pago") or 0) > 0:
                    buf += _grande(f"PAGA COM {_reais(pedido['valor_pago'])}", 2, 3)
                if (pedido.get("troco") or 0) > 0:
                    buf += _grande(f"TROCO {_reais(pedido['troco'])}", 2, 3)

    # ── 8. Aviso de bebida ──
    if bebidas or any(_is_combo(i) for i in outros):
        buf += CMD_FEED_LINE
        buf += _grande("ATENÇÃO", 3, 3, invertido=True)
        buf += _grande("PEDIDO COM BEBIDA", 2, 3, invertido=True)

    # ── 9. Rodapé e corte ──
    buf += CMD_FEED_LINE + _centro("Obrigado pela preferência!")
    buf += CMD_FEED_LINE * 4
    buf += CMD_CUT
    return buf
