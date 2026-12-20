# ui/tema.py - Aparência central do Point Lanches: tema do CustomTkinter e ícones
# =============================================================================
# As cores ficam em config.py. Aqui elas são aplicadas como padrão de todos os
# componentes, para as telas não precisarem repetir cor de borda, campo, etc.

import os
import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont

from config import (
    APPEARANCE_MODE, COLOR_THEME, FONTE_APP,
    COR_PRIMARIA, COR_PRIMARIA_HVR, COR_FUNDO, COR_CINZA_BARRA, COR_CINZA_CARD,
    COR_SELECAO, COR_BORDA, COR_CAMPO, COR_NEUTRO, COR_NEUTRO_HVR,
    COR_TEXTO, COR_TEXTO_SUAVE, COR_TEXTO_FRACO,
)


def aplicar_tema():
    """Define o padrão visual de todos os componentes. Chamar antes de criar qualquer janela."""
    ctk.set_appearance_mode(APPEARANCE_MODE)
    ctk.set_default_color_theme(COLOR_THEME)
    padrao = {
        "CTk": {"fg_color": COR_FUNDO},
        "CTkToplevel": {"fg_color": COR_FUNDO},
        "CTkFrame": {"corner_radius": 12, "fg_color": COR_CINZA_BARRA, "top_fg_color": COR_CINZA_BARRA,
                     "border_color": COR_BORDA},
        "CTkButton": {"corner_radius": 8, "fg_color": COR_PRIMARIA, "hover_color": COR_PRIMARIA_HVR,
                      "border_color": COR_BORDA, "text_color": COR_TEXTO, "text_color_disabled": COR_TEXTO_FRACO},
        "CTkLabel": {"text_color": COR_TEXTO},
        "CTkEntry": {"corner_radius": 8, "border_width": 1, "fg_color": COR_CAMPO, "border_color": COR_BORDA,
                     "text_color": COR_TEXTO, "placeholder_text_color": COR_TEXTO_FRACO},
        "CTkCheckBox": {"corner_radius": 5, "border_width": 2, "fg_color": COR_PRIMARIA, "border_color": COR_TEXTO_FRACO,
                        "hover_color": COR_PRIMARIA_HVR, "checkmark_color": COR_TEXTO, "text_color": COR_TEXTO},
        "CTkSwitch": {"fg_color": COR_NEUTRO_HVR, "progress_color": COR_PRIMARIA, "button_color": COR_TEXTO,
                      "button_hover_color": "#FFFFFF", "text_color": COR_TEXTO},
        "CTkRadioButton": {"border_width_unchecked": 2, "fg_color": COR_PRIMARIA, "border_color": COR_TEXTO_FRACO,
                           "hover_color": COR_PRIMARIA_HVR, "text_color": COR_TEXTO},
        "CTkProgressBar": {"fg_color": COR_CAMPO, "progress_color": COR_PRIMARIA},
        "CTkOptionMenu": {"corner_radius": 8, "fg_color": COR_NEUTRO, "button_color": COR_NEUTRO,
                          "button_hover_color": COR_NEUTRO_HVR, "text_color": COR_TEXTO},
        "CTkComboBox": {"corner_radius": 8, "border_width": 1, "fg_color": COR_CAMPO, "border_color": COR_BORDA,
                        "button_color": COR_BORDA, "button_hover_color": COR_NEUTRO_HVR, "text_color": COR_TEXTO},
        "CTkScrollbar": {"border_spacing": 5, "button_color": COR_BORDA, "button_hover_color": COR_TEXTO_FRACO},
        "CTkSegmentedButton": {"corner_radius": 8, "border_width": 3, "fg_color": COR_CAMPO,
                               "selected_color": COR_PRIMARIA, "selected_hover_color": COR_PRIMARIA_HVR,
                               "unselected_color": COR_CAMPO, "unselected_hover_color": COR_SELECAO,
                               "text_color": COR_TEXTO},
        "CTkTextbox": {"corner_radius": 8, "fg_color": COR_CAMPO, "text_color": COR_TEXTO, "border_color": COR_BORDA,
                       "scrollbar_button_color": COR_BORDA, "scrollbar_button_hover_color": COR_TEXTO_FRACO},
        "DropdownMenu": {"fg_color": COR_CINZA_CARD, "hover_color": COR_PRIMARIA, "text_color": COR_TEXTO},
        "CTkFont": {"family": FONTE_APP},
    }
    for componente, valores in padrao.items():
        ctk.ThemeManager.theme.setdefault(componente, {}).update(valores)


# ── Ícones ────────────────────────────────────────────────────────────────────
# Desenhados com a fonte de ícones que já vem no Windows 10 e 11. Sem a fonte,
# icone() devolve None e o botão aparece só com o texto.

_ARQUIVO_ICONES = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segmdl2.ttf")

_GLIFOS = {
    "carrinho": "\uE7BF", "busca": "\uE721", "lixeira": "\uE74D", "ajustes": "\uE713", "sincronizar": "\uE895",
    "atualizar": "\uE72C", "historico": "\uE81C", "nuvem": "\uE753", "mais": "\uE710", "menos": "\uE738",
    "fechar": "\uE711", "ok": "\uE73E", "voltar": "\uE72B", "avancar": "\uE72A", "impressora": "\uE749",
    "telefone": "\uE717", "pessoa": "\uE77B", "local": "\uE707", "casa": "\uE80F", "copiar": "\uE8C8",
    "salvar": "\uE74E", "baixar": "\uE896", "enviar": "\uE898", "aviso": "\uE7BA", "info": "\uE946",
    "erro": "\uE783", "olho": "\uE890", "calendario": "\uE787", "relogio": "\uE823", "cartao": "\uE8C7",
    "entrega": "\uE804", "lista": "\uE8FD", "relatorio": "\uE9F9", "grafico": "\uE9D2", "qrcode": "\uED14",
    "editar": "\uE70F", "etiqueta": "\uE8EC", "dica": "\uEA80", "bairro": "\uE913", "caixa": "\uE7B8",
    "desfazer": "\uE7A7", "rede": "\uE774", "usb": "\uE88E", "lanche": "\uED56", "sacola": "\uE719",
    "pedido": "\uF0E3", "calculadora": "\uE8EF", "sair": "\uF3B1", "raio": "\uE945",
}

_CACHE_ICONES: dict[tuple, ctk.CTkImage] = {}


def icone(nome: str, tamanho: int = 16, cor: str = COR_TEXTO):
    """Ícone como CTkImage, desenhado uma única vez por nome, tamanho e cor."""
    chave = (nome, tamanho, cor)
    if chave not in _CACHE_ICONES:
        try:
            px = tamanho * 4
            fonte = ImageFont.truetype(_ARQUIVO_ICONES, px)
            img = Image.new("RGBA", (px, px), cor + "00")
            d = ImageDraw.Draw(img)
            if nome == "dinheiro":  # cédula: a fonte do Windows não tem
                traco = max(2, px // 16)
                d.rounded_rectangle((0, px * .2, px - 1, px * .8), radius=px // 12, outline=cor, width=traco)
                d.ellipse((px * .36, px * .36, px * .64, px * .64), outline=cor, width=traco)
                for x in (.16, .84):
                    d.ellipse((px * x - traco * .7, px * .5 - traco * .7, px * x + traco * .7, px * .5 + traco * .7), fill=cor)
            else:
                d.text((px / 2, px / 2), _GLIFOS[nome], font=fonte, fill=cor, anchor="mm")
        except OSError:
            return None
        _CACHE_ICONES[chave] = ctk.CTkImage(light_image=img, dark_image=img, size=(tamanho, tamanho))
    return _CACHE_ICONES[chave]


def titulo_secao(master, texto: str, nome_icone: str = None, cor: str = COR_TEXTO_SUAVE, tamanho: int = 13):
    """Rótulo de seção com ícone à esquerda. Quem chama posiciona (pack/grid)."""
    img = icone(nome_icone, tamanho + 3, cor) if nome_icone else None
    return ctk.CTkLabel(
        master, text=f"  {texto}" if img else texto, image=img, compound="left",
        font=ctk.CTkFont(size=tamanho, weight="bold"), text_color=cor
    )


def divisor(master):
    """Linha fina de separação (um CTkFrame de 1 px não chega a ser desenhado)."""
    return tk.Frame(master, height=1, bg=COR_BORDA, bd=0)
