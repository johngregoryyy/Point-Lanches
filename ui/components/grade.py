# ui/components/grade.py - Grade de cartões desenhada em um único Canvas
# =============================================================================
# Cada CTkButton são três widgets do Tk. Com dezenas de produtos, ruas ou pedidos
# isso pesa ao abrir, filtrar e rolar. Aqui todos os cartões são desenhados em um
# só Canvas: trocar de categoria ou filtrar ruas redesenha em poucos milissegundos.

import tkinter as tk
from tkinter import font as tkfont

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from config import (
    FONTE_APP, COR_PRIMARIA, COR_AZUL_POINT, COR_FUNDO, COR_CINZA_CARD, COR_SELECAO,
    COR_BORDA, COR_TEXTO, COR_TEXTO_SUAVE, COR_CAMPO, COR_CINZA_BARRA,
)

_FUNDOS: dict[tuple, ImageTk.PhotoImage] = {}


def retangulo(widget, largura, altura, raio, cor, borda, fundo, espessura=1):
    """Imagem de retângulo arredondado com cantos suaves, reaproveitada entre widgets."""
    chave = (str(widget.tk), largura, altura, raio, cor, borda, fundo, espessura)
    if chave not in _FUNDOS:
        if len(_FUNDOS) > 400:   # redimensionar a janela gera muitos tamanhos
            _FUNDOS.clear()
        k = 3
        img = Image.new("RGB", (largura * k, altura * k), fundo)
        ImageDraw.Draw(img).rounded_rectangle(
            (0, 0, largura * k - 1, altura * k - 1), radius=raio * k, fill=cor, outline=borda, width=espessura * k)
        _FUNDOS[chave] = ImageTk.PhotoImage(img.resize((largura, altura), Image.Resampling.BOX), master=widget)
    return _FUNDOS[chave]


class GradeCartoes(ctk.CTkFrame):
    """
    Lista rolável de cartões clicáveis.
    Cada item é um dict: chave (única), titulo, sub (linha de baixo), direita (texto à direita).
    """

    def __init__(self, master, ao_clicar, colunas=3, altura=74, espaco=10, tam_titulo=13, tam_sub=13,
                 cor_sub=COR_AZUL_POINT, cor_fundo=COR_FUNDO, centralizado=False, texto_vazio="", **kwargs):
        super().__init__(master, fg_color=cor_fundo, corner_radius=0, **kwargs)
        self._ao_clicar = ao_clicar
        self._colunas, self._altura, self._espaco = colunas, altura, espaco
        self._tam_titulo, self._tam_sub, self._cor_sub = tam_titulo, tam_sub, cor_sub
        self._cor_fundo, self._centralizado, self._texto_vazio = cor_fundo, centralizado, texto_vazio

        self._secoes: list[tuple[str | None, list[dict]]] = []
        self._cartoes: list[dict] = []      # {"item", "x", "y", "w", "h", "img"}
        self._selecionado = None
        self._sobre = None                  # cartão sob o mouse
        self._bloqueado = False
        self._largura_desenhada = 0
        self._alvo = None                   # destino da rolagem suave
        self._fundos = []                   # mantém as imagens em uso vivas

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self._canvas = tk.Canvas(self, highlightthickness=0, bd=0, bg=cor_fundo, yscrollincrement=1, width=1, height=1)
        self._canvas.grid(row=0, column=0, sticky="nsew")
        self._barra = ctk.CTkScrollbar(self, width=14, command=self._canvas.yview)
        self._barra.grid(row=0, column=1, sticky="ns")
        self._canvas.configure(yscrollcommand=self._barra.set)

        self._canvas.bind("<Configure>", self._ao_redimensionar)
        self._canvas.bind("<Motion>", self._ao_mover)
        self._canvas.bind("<Leave>", lambda _: self._destacar(None))
        self._canvas.bind("<Button-1>", self._ao_pressionar)
        self._canvas.bind("<MouseWheel>", self._ao_rolar)

    # ── API ───────────────────────────────────────────────────────────────────

    def mostrar(self, secoes, selecionado=None, manter_posicao=False):
        """Troca o conteúdo. secoes = [(título ou None, [itens])]."""
        secoes = [(titulo, list(itens)) for titulo, itens in secoes if itens]
        if secoes == self._secoes and self._largura_desenhada:
            self.selecionar(selecionado)
        else:
            self._secoes, self._selecionado = secoes, selecionado
            self._desenhar()
        if not manter_posicao:
            self._alvo = None
            self._canvas.yview_moveto(0)

    def itens(self) -> list[dict]:
        return [item for _, itens in self._secoes for item in itens]

    def selecionar(self, chave):
        if chave == self._selecionado:
            return
        anterior, self._selecionado = self._selecionado, chave
        for cartao in self._cartoes:
            if cartao["item"]["chave"] in (anterior, chave):
                self._pintar(cartao)

    # ── Desenho ───────────────────────────────────────────────────────────────

    def _ao_redimensionar(self, evento):
        if evento.width != self._largura_desenhada:
            self._desenhar()
        else:
            self._ajustar_rolagem()

    def _desenhar(self):
        c = self._canvas
        largura = c.winfo_width()
        if largura < 50:
            return  # ainda sem tamanho: o <Configure> desenha depois
        self._largura_desenhada = largura
        esc = self._esc = ctk.ScalingTracker.get_widget_scaling(self)
        px = lambda v: round(v * esc)
        c.delete("all")
        self._cartoes, self._sobre, self._fundos = [], None, []

        f_titulo = (FONTE_APP, -px(self._tam_titulo), "bold")
        f_sub = (FONTE_APP, -px(self._tam_sub), "bold" if self._cor_sub == COR_AZUL_POINT else "normal")
        medidor = tkfont.Font(root=c, font=f_titulo)
        esp, alt, margem = px(self._espaco), px(self._altura), px(12)
        larg = (largura - esp * (self._colunas - 1) - 2) // self._colunas
        y = 0

        if not self._secoes and self._texto_vazio:
            c.create_text(largura // 2, px(50), text=self._texto_vazio, fill=COR_TEXTO_SUAVE,
                          font=(FONTE_APP, -px(13)), width=largura - 2 * margem, justify="center")

        for titulo, itens in self._secoes:
            if titulo:
                y += px(14) if y else px(4)
                c.create_text(px(2), y, text=titulo, anchor="nw", fill=COR_TEXTO_SUAVE, font=(FONTE_APP, -px(13), "bold"))
                y += px(26)
            for i, item in enumerate(itens):
                linha, col = divmod(i, self._colunas)
                x0, y0 = col * (larg + esp), y + linha * (alt + esp)
                img = c.create_image(x0, y0, anchor="nw")
                cartao = {"item": item, "x": x0, "y": y0, "w": larg, "h": alt, "img": img, "sub": None}
                self._cartoes.append(cartao)
                cartao["sub"] = self._escrever(item, x0, y0, larg, alt, margem, f_titulo, f_sub, medidor)
                self._pintar(cartao)
            y += ((len(itens) - 1) // self._colunas + 1) * (alt + esp)

        self._altura_total = y
        self._ajustar_rolagem()

    def _escrever(self, item, x0, y0, larg, alt, margem, f_titulo, f_sub, medidor):
        c, sub, direita = self._canvas, item.get("sub"), item.get("direita")
        livre = larg - 2 * margem
        if direita:
            c.create_text(x0 + larg - margem, y0 + alt // 2, text=direita, anchor="e", fill=COR_TEXTO, font=f_titulo)
            livre -= medidor.measure(direita) + margem
        linhas = 2 if sub and not direita else 1
        titulo = item["titulo"]
        while medidor.measure(titulo) > livre * linhas * (0.9 if linhas > 1 else 1) and len(titulo) > 4:
            titulo = titulo.rstrip("…")[:-2].rstrip() + "…"
        if self._centralizado:
            c.create_text(x0 + larg // 2, y0 + alt // 2, text=titulo, fill=COR_TEXTO, font=f_titulo)
        elif not sub:
            c.create_text(x0 + margem, y0 + alt // 2, text=titulo, anchor="w", fill=COR_TEXTO, font=f_titulo)
        else:
            c.create_text(x0 + margem, y0 + round(margem * .75), text=titulo, anchor="nw", fill=COR_TEXTO,
                          font=f_titulo, width=livre if linhas > 1 else 0)
            return c.create_text(x0 + margem, y0 + alt - round(margem * .75), text=sub, anchor="sw", fill=self._cor_sub, font=f_sub)

    def _pintar(self, cartao):
        marcado = self._selecionado is not None and cartao["item"]["chave"] == self._selecionado
        if cartao["sub"]:
            self._canvas.itemconfigure(cartao["sub"], fill=COR_TEXTO if marcado else self._cor_sub)
        if marcado:
            cor, borda = COR_PRIMARIA, COR_AZUL_POINT
        elif cartao is self._sobre:
            cor, borda = COR_SELECAO, COR_PRIMARIA
        else:
            cor, borda = COR_CINZA_CARD, COR_BORDA
        esc = self._esc
        img = retangulo(self._canvas, cartao["w"], cartao["h"], round(9 * esc), cor, borda, self._cor_fundo, max(1, round(esc)))
        self._fundos.append(img)
        if len(self._fundos) > 2000:
            self._fundos = list({str(i): i for i in self._fundos}.values())
        self._canvas.itemconfigure(cartao["img"], image=img)

    # ── Mouse ─────────────────────────────────────────────────────────────────

    def _em(self, evento):
        x, y = evento.x, self._canvas.canvasy(evento.y)
        for cartao in self._cartoes:
            if cartao["y"] <= y <= cartao["y"] + cartao["h"] and cartao["x"] <= x <= cartao["x"] + cartao["w"]:
                return cartao
        return None

    def _destacar(self, cartao):
        if cartao is self._sobre:
            return
        anterior, self._sobre = self._sobre, cartao
        for alvo in (anterior, cartao):
            if alvo:
                self._pintar(alvo)
        self._canvas.configure(cursor="hand2" if cartao else "")

    def _ao_mover(self, evento):
        self._destacar(self._em(evento))

    def _ao_pressionar(self, evento):
        cartao = self._em(evento)
        if not cartao or self._bloqueado:
            return
        # Ignora o segundo clique de um clique duplo acidental
        self._bloqueado = True
        self.after(200, self._desbloquear)
        self._ao_clicar(cartao["item"])

    def _desbloquear(self):
        self._bloqueado = False

    # ── Rolagem ───────────────────────────────────────────────────────────────

    def _ajustar_rolagem(self):
        c, visivel = self._canvas, self._canvas.winfo_height()
        total = getattr(self, "_altura_total", 0)
        c.configure(scrollregion=(0, 0, self._largura_desenhada, max(total, visivel)))
        # A barra some sem mudar a largura da grade, para nada pular de lugar
        self._barra.configure(button_color=COR_BORDA if total > visivel else self._cor_fundo)

    def _ao_rolar(self, evento):
        maximo = max(0, getattr(self, "_altura_total", 0) - self._canvas.winfo_height())
        parado = self._alvo is None
        atual = self._canvas.canvasy(0) if parado else self._alvo
        self._alvo = min(maximo, max(0, atual - evento.delta / 120 * 90 * self._esc))
        if parado:
            self._animar_rolagem()
        return "break"

    def _animar_rolagem(self):
        if self._alvo is None or not self.winfo_exists():
            return
        falta = self._alvo - self._canvas.canvasy(0)
        if abs(falta) < 2:
            self._canvas.yview_scroll(round(falta), "units")
            self._alvo = None
            return
        self._canvas.yview_scroll(round(falta * 0.4) or (1 if falta > 0 else -1), "units")
        self.after(12, self._animar_rolagem)


class LinhaBarra(tk.Canvas):
    """Linha de gráfico em um widget só: rótulo, detalhe, barra, quantidade, participação e valor."""

    def __init__(self, master, rotulo, prop, cor, quantidade, participacao, valor, cor_texto=COR_TEXTO,
                 negrito=False, detalhe=None, cor_fundo=COR_CINZA_BARRA):
        self._esc = ctk.ScalingTracker.get_widget_scaling(master)
        super().__init__(master, height=round(30 * self._esc), width=1, bg=cor_fundo, highlightthickness=0, bd=0)
        self._dados = (rotulo, detalhe, prop, cor, quantidade, participacao, valor, cor_texto, negrito)
        self._cor_fundo, self._largura = cor_fundo, 0
        self.bind("<Configure>", self._desenhar)

    def _desenhar(self, evento):
        if evento.width == self._largura:
            return
        self._largura = evento.width
        self.delete("all")
        rotulo, detalhe, prop, cor, quantidade, participacao, valor, cor_texto, negrito = self._dados
        px = lambda v: round(v * self._esc)
        meio, dir_ = evento.height // 2, evento.width - px(4)
        normal, forte = (FONTE_APP, -px(13)), (FONTE_APP, -px(13), "bold")
        self.create_text(px(4), meio, text=rotulo, anchor="w", fill=cor_texto, font=forte if negrito else normal)
        if detalhe:
            self.create_text(px(250), meio, text=detalhe, anchor="w", fill=COR_TEXTO_SUAVE, font=normal)
        self.create_text(dir_, meio, text=valor, anchor="e", fill=cor_texto, font=forte)
        self.create_text(dir_ - px(115), meio, text=participacao, anchor="e", fill=COR_TEXTO_SUAVE, font=normal)
        self.create_text(dir_ - px(185), meio, text=quantidade, anchor="e", fill=COR_TEXTO_SUAVE, font=normal)

        x0, x1, alt = px(390 if detalhe else 230), dir_ - px(255), px(12)
        if x1 - x0 < px(40):
            return  # janela estreita: só os números
        trilho = retangulo(self, x1 - x0, alt, alt // 2, COR_CAMPO, COR_CAMPO, self._cor_fundo)
        self._imagens = [trilho]
        self.create_image(x0, meio, image=trilho, anchor="w")
        if prop > 0:
            barra = retangulo(self, max(alt, round((x1 - x0) * min(prop, 1))), alt, alt // 2, cor, cor, COR_CAMPO)
            self._imagens.append(barra)
            self.create_image(x0, meio, image=barra, anchor="w")
