# ui/screen_payment.py - Tela 3: Forma de pagamento, PIX e impressão
# =============================================================================

import customtkinter as ctk
from database.db import salvar_pedido, get_pedido_com_itens
from printer.ticket_formatter import formatar_ticket
from printer.escpos_printer import imprimir_ticket, show_printer_error_popup
from ui.components.widgets import TopBar, habilitar_feedback_clique, linha_valor
from ui.tema import divisor, icone, titulo_secao
from config import (
    COR_AZUL_POINT, COR_BORDA, COR_CINZA_BARRA, COR_CINZA_CARD, COR_FUNDO, COR_NEUTRO,
    COR_NEUTRO_HVR, COR_PRIMARIA, COR_PRIMARIA_HVR, COR_SELECAO, COR_TEXTO_SUAVE, COR_VERDE,
    COR_VERDE_HVR, COR_VERDE_TXT, COR_VERMELHO, COR_VERMELHO_HVR, COR_VERMELHO_TXT,
    TROCOS_RAPIDOS,
    COR_DESTAQUE,
)


FORMAS_PGTO = [
    ("dinheiro", "Dinheiro"),
    ("qrcode", "PIX"),
    ("cartao", "Débito"),
    ("cartao", "Crédito"),
]


class ScreenPayment(ctk.CTkFrame):
    """
    Tela 3 – Forma de pagamento, status de PIX, troco e impressão do pedido.
    Após a impressão, limpa o carrinho e redireciona automaticamente para a tela inicial.
    """

    def __init__(self, master, state: dict,
                 on_back, on_admin, on_novo_pedido,
                 on_historico=None, on_balanco=None, on_despesas=None, **kwargs):
        super().__init__(master, fg_color=COR_FUNDO, **kwargs)
        self._state          = state
        self._on_back        = on_back
        self._on_novo        = on_novo_pedido
        self._on_historico   = on_historico
        self._on_balanco     = on_balanco
        self._on_despesas    = on_despesas
        self._forma_sel      = ctk.StringVar(value="")
        self._troco_para     = ctk.StringVar(value="")
        self._pix_status_var = ctk.StringVar(value="")  # "", "Pago", "Não Pago"

        self._pedido_salvo: dict | None = None  # venda já gravada: confirmar de novo só reimprime

        self._avisou_sem_forma = False    # o próximo Enter fecha sem forma de pagamento

        self._pgto_btns: dict[str, ctk.CTkButton] = {}
        self._pix_btns: dict[str, ctk.CTkButton] = {}

        self._build_ui(on_admin)

    # ── Build ─────────────────────────────────────────────────────────────────

    def _build_ui(self, on_admin):
        TopBar(
            self, "Pagamento",
            on_admin=on_admin,
            on_balanco=self._on_balanco,
            on_despesas=self._on_despesas,
            on_historico=self._on_historico,
        ).pack(fill="x")

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=12, pady=12)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        # ── Coluna esquerda: forma de pagamento ──
        left = ctk.CTkFrame(body, fg_color=COR_CINZA_BARRA)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left.columnconfigure(0, weight=1)

        titulo_secao(left, "Forma de pagamento", "cartao").grid(row=0, column=0, sticky="w", padx=16, pady=(14, 6))

        pgto_grid = ctk.CTkFrame(left, fg_color="transparent")
        pgto_grid.grid(row=1, column=0, padx=11, sticky="ew")
        for c in range(2):
            pgto_grid.columnconfigure(c, weight=1, uniform="pgto")

        for idx, (nome_icone, nome) in enumerate(FORMAS_PGTO):
            r, c = divmod(idx, 2)
            btn = ctk.CTkButton(
                pgto_grid, text=f"  {nome}", image=icone(nome_icone, 24), height=76,
                font=ctk.CTkFont(size=17, weight="bold"), corner_radius=12, border_width=1,
                command=lambda n=nome: self._selecionar_forma(n)
            )
            btn.grid(row=r, column=c, padx=5, pady=5, sticky="ew")
            self._pgto_btns[nome] = btn

        # ── Seção PIX (Status selecionável ou branco para caneta) ──
        self._pix_frame = ctk.CTkFrame(left, fg_color="transparent")
        self._pix_frame.grid(row=2, column=0, sticky="ew", padx=16, pady=14)
        self._pix_frame.grid_remove()  # oculto até selecionar PIX

        titulo_secao(self._pix_frame, "O PIX já foi pago? (opcional)", "qrcode").pack(anchor="w")
        pix_btns_row = ctk.CTkFrame(self._pix_frame, fg_color="transparent")
        pix_btns_row.pack(fill="x", pady=8)

        for status, nome_icone in (("Pago", "ok"), ("Não Pago", "fechar")):
            btn = ctk.CTkButton(
                pix_btns_row, text=status, image=icone(nome_icone, 15), height=42, width=130,
                font=ctk.CTkFont(size=14, weight="bold"),
                command=lambda s=status: self._toggle_pix_status(s)
            )
            btn.pack(side="left", padx=(0, 8))
            self._pix_btns[status] = btn

        self._btn_limpar_pix = ctk.CTkButton(
            pix_btns_row, text="Em branco", height=42, width=110, font=ctk.CTkFont(size=13),
            fg_color="transparent", hover_color=COR_SELECAO, border_width=1,
            text_color=COR_TEXTO_SUAVE, command=self._limpar_pix_status
        )
        self._btn_limpar_pix.pack(side="left")

        ctk.CTkLabel(
            self._pix_frame, text="Em branco, o cupom sai com as caixas [  ] para marcar com caneta.",
            font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE
        ).pack(anchor="w")

        # ── Seção troco (apenas para dinheiro) ──
        self._troco_frame = ctk.CTkFrame(left, fg_color="transparent")
        self._troco_frame.grid(row=3, column=0, sticky="ew", padx=16, pady=14)
        self._troco_frame.grid_remove()   # oculto até selecionar Dinheiro

        titulo_secao(self._troco_frame, "Troco para", "dinheiro").grid(row=0, column=0, sticky="w")

        troco_chips = ctk.CTkFrame(self._troco_frame, fg_color="transparent")
        troco_chips.grid(row=1, column=0, sticky="ew", pady=8)

        self._troco_chip_btns: list[ctk.CTkButton] = []
        for txt, val in [*((f"R$ {int(v)}", v) for v in TROCOS_RAPIDOS), ("Sem Troco", 0.0)]:
            btn = ctk.CTkButton(
                troco_chips, text=txt, height=42, width=88, font=ctk.CTkFont(size=14, weight="bold"),
                fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR,
                command=lambda v=val: self._selecionar_troco(v)
            )
            btn.pack(side="left", padx=(0, 8))
            self._troco_chip_btns.append(btn)

        # Campo livre de troco
        troco_entry_row = ctk.CTkFrame(self._troco_frame, fg_color="transparent")
        troco_entry_row.grid(row=2, column=0, sticky="ew")
        ctk.CTkLabel(
            troco_entry_row, text="Outro valor  R$", font=ctk.CTkFont(size=13), text_color=COR_TEXTO_SUAVE
        ).pack(side="left", padx=(0, 8))
        self._troco_entry = ctk.CTkEntry(
            troco_entry_row, textvariable=self._troco_para, width=120, height=38,
            font=ctk.CTkFont(size=15, weight="bold"), justify="right"
        )
        self._troco_entry.pack(side="left")
        self._troco_para.trace_add("write", self._atualizar_troco_calc)

        # Resultado do troco
        self._troco_result_lbl = ctk.CTkLabel(
            self._troco_frame, text="",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=COR_AZUL_POINT
        )
        self._troco_result_lbl.grid(row=3, column=0, sticky="w", pady=(10, 0))

        # ── Coluna direita: resumo + botão ──
        right = ctk.CTkFrame(body, width=440, fg_color=COR_CINZA_BARRA)
        right.grid(row=0, column=1, sticky="nsew")
        right.pack_propagate(False)

        titulo_secao(right, "Resumo do pedido", "pedido").pack(anchor="w", padx=16, pady=(14, 6))

        # ── Botões de ação (fixos embaixo) ──
        self._btn_imprimir = ctk.CTkButton(
            right, text="Confirmar e imprimir", image=icone("impressora", 20),
            height=54, font=ctk.CTkFont(size=17, weight="bold"), corner_radius=12,
            fg_color=COR_VERDE, hover_color=COR_VERDE_HVR,
            state="disabled", command=self._confirmar_e_imprimir
        )
        self._btn_imprimir.pack(side="bottom", fill="x", padx=16, pady=(0, 14))
        habilitar_feedback_clique(self._btn_imprimir, cor_flash=COR_VERDE_HVR, debounce_ms=400)

        self._btn_voltar = ctk.CTkButton(
            right, text="Voltar", image=icone("voltar", 15), height=40, corner_radius=10,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR, command=self._voltar
        )
        self._btn_voltar.pack(side="bottom", fill="x", padx=16, pady=(8, 8))
        habilitar_feedback_clique(self._btn_voltar, cor_flash=COR_NEUTRO_HVR, debounce_ms=200)

        self._aviso_lbl = ctk.CTkLabel(
            right, text="", height=32, font=ctk.CTkFont(size=12, weight="bold"), text_color=COR_DESTAQUE,
            justify="left", anchor="w", wraplength=400
        )
        self._aviso_lbl.pack(side="bottom", fill="x", padx=16, pady=(4, 0))

        totais = ctk.CTkFrame(right, fg_color="transparent")
        totais.pack(side="bottom", fill="x", padx=16)
        divisor(totais).pack(fill="x", pady=8)
        linha, self._sub_lbl = linha_valor(totais, "Subtotal")
        linha.pack(fill="x")
        linha, self._taxa_lbl = linha_valor(totais, "Taxa de entrega")
        linha.pack(fill="x")
        linha, self._total_lbl = linha_valor(totais, "Total", destaque=True)
        linha.pack(fill="x", pady=(6, 0))

        # Itens resumidos ocupam o espaço que sobrar
        self._itens_frame = ctk.CTkScrollableFrame(right, fg_color="transparent", corner_radius=0)
        self._itens_frame.pack(fill="both", expand=True, padx=(10, 2))

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _pintar_formas(self):
        """Destaca a forma escolhida."""
        for nome, btn in self._pgto_btns.items():
            ativo = nome == self._forma_sel.get()
            btn.configure(
                fg_color=COR_PRIMARIA if ativo else COR_CINZA_CARD,
                hover_color=COR_PRIMARIA_HVR if ativo else COR_SELECAO,
                border_color=COR_AZUL_POINT if ativo else COR_BORDA)

    def _selecionar_forma(self, nome: str):
        self._forma_sel.set(nome)
        self._pintar_formas()

        if nome == "Dinheiro":
            self._troco_frame.grid()
            self._pix_frame.grid_remove()
            self._pix_status_var.set("")
        elif nome == "PIX":
            self._troco_frame.grid_remove()
            self._troco_para.set("")
            self._pix_frame.grid()
            self._atualizar_pix_btns()
        else:
            self._troco_frame.grid_remove()
            self._troco_para.set("")
            self._pix_frame.grid_remove()
            self._pix_status_var.set("")

        self._validar_botao()

    def _toggle_pix_status(self, status: str):
        if self._pix_status_var.get() == status:
            self._pix_status_var.set("")  # desmarcar
        else:
            self._pix_status_var.set(status)
        self._atualizar_pix_btns()

    def _limpar_pix_status(self):
        self._pix_status_var.set("")
        self._atualizar_pix_btns()

    def _atualizar_pix_btns(self):
        cur = self._pix_status_var.get()
        for s, btn in self._pix_btns.items():
            if s == cur:
                cor = COR_VERDE if s == "Pago" else COR_VERMELHO
                hvr = COR_VERDE_HVR if s == "Pago" else COR_VERMELHO_HVR
                btn.configure(fg_color=cor, hover_color=hvr)
            else:
                btn.configure(fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR)

    def _selecionar_troco(self, valor: float):
        if valor == 0:
            self._troco_para.set("0")
        else:
            self._troco_para.set(str(int(valor)))
        for btn in self._troco_chip_btns:
            txt = btn.cget("text")
            is_match = (
                (txt == "Sem Troco" and valor == 0.0) or
                (txt != "Sem Troco" and abs(float(txt.replace("R$ ", "")) - valor) < 0.01)
            )
            btn.configure(fg_color=COR_PRIMARIA if is_match else COR_NEUTRO)

    def _atualizar_troco_calc(self, *_):
        total = self._state.get("total", 0)
        try:
            vp = float(self._troco_para.get().replace(",", "."))
        except ValueError:
            vp = 0
        troco = vp - total
        if self._forma_sel.get() == "Dinheiro" and vp > 0:
            if troco >= 0:
                self._troco_result_lbl.configure(
                    text=f"Troco: R$ {troco:.2f}".replace(".", ","),
                    text_color=COR_VERDE_TXT
                )
            else:
                self._troco_result_lbl.configure(
                    text=f"Valor insuficiente: faltam R$ {abs(troco):.2f}".replace(".", ","),
                    text_color=COR_VERMELHO_TXT
                )
        else:
            self._troco_result_lbl.configure(text="")
        self._validar_botao()

    def _validar_botao(self):
        self._limpar_aviso()
        # Sem forma selecionada a venda também avança: o recibo sai como
        # "FORMA DE PAGAMENTO NÃO DEFINIDA" (ver ticket_formatter).
        ok = True
        if self._forma_sel.get() == "Dinheiro":
            total = self._state.get("total", 0)
            try:
                vp = float(self._troco_para.get().replace(",", "."))
                ok = vp >= total or vp == 0
            except ValueError:
                ok = False
        self._btn_imprimir.configure(state="normal" if ok else "disabled")

    def _atualizar_resumo(self):
        sub   = self._state.get("subtotal", 0)
        taxa  = self._state.get("taxa_entrega", 0)
        total = self._state.get("total", 0)

        for w in self._itens_frame.winfo_children():
            w.destroy()

        for item in self._state.get("carrinho", []):
            val = f"R$ {item['quantidade'] * item['preco_unit']:.2f}".replace(".", ",")
            row_f = ctk.CTkFrame(self._itens_frame, fg_color="transparent")
            row_f.pack(fill="x", pady=(0, 8), padx=6)
            row_f.columnconfigure(1, weight=1)
            fonte = ctk.CTkFont(size=14, weight="bold")
            ctk.CTkLabel(row_f, text=f"{item['quantidade']}x", font=fonte, text_color=COR_AZUL_POINT, width=30, anchor="w").grid(row=0, column=0, sticky="nw")
            ctk.CTkLabel(row_f, text=item["nome"], font=fonte, anchor="w", justify="left", wraplength=265).grid(row=0, column=1, sticky="ew")
            ctk.CTkLabel(row_f, text=val, font=ctk.CTkFont(size=14), anchor="e").grid(row=0, column=2, sticky="ne", padx=(8, 0))
            if item.get("observacao"):
                ctk.CTkLabel(
                    row_f, text=item["observacao"], font=ctk.CTkFont(size=12),
                    text_color=COR_TEXTO_SUAVE, anchor="w", justify="left", wraplength=340, height=18
                ).grid(row=1, column=1, columnspan=2, sticky="ew")

        for lbl, valor in ((self._sub_lbl, sub), (self._taxa_lbl, taxa), (self._total_lbl, total)):
            lbl.configure(text=f"R$ {valor:.2f}".replace(".", ","))

    # ── Confirmar e Imprimir ──────────────────────────────────────────────────

    def _voltar(self):
        # Depois de gravada, a venda não volta para edição: isso geraria um segundo pedido
        if self._pedido_salvo:
            self._on_novo()
        else:
            self._on_back()

    def _atualizar_modo_salvo(self):
        """Com a venda já gravada, trava o pagamento e deixa só reimprimir ou iniciar novo pedido."""
        salvo = self._pedido_salvo
        estado = "disabled" if salvo else "normal"
        for btn in (*self._pgto_btns.values(), *self._pix_btns.values(), *self._troco_chip_btns,
                    self._btn_limpar_pix, self._troco_entry):
            btn.configure(state=estado)
        self._btn_voltar.configure(text="Novo pedido" if salvo else "Voltar", image=icone("mais" if salvo else "voltar", 15))
        self._btn_imprimir.configure(
            text=f"Imprimir pedido #{salvo['numero']:03d} (já salvo)" if salvo
            else "Confirmar e imprimir"
        )

    def avancar_com_enter(self):
        """Fecha o pedido. Sem forma de pagamento, avisa antes e fecha só no Enter seguinte."""
        if self._pedido_salvo:
            return  # já gravado: imprimir de novo só pelo botão
        if self._btn_imprimir.cget("state") == "disabled":
            self._aviso_lbl.configure(text="Informe o valor para o troco, ou marque Sem Troco.")
            self._troco_entry.focus_set()
        elif not self._forma_sel.get() and not self._avisou_sem_forma:
            self._avisou_sem_forma = True
            self._aviso_lbl.configure(text="Nenhuma forma de pagamento marcada.\nEnter de novo fecha o pedido assim mesmo.")
        else:
            self._confirmar_e_imprimir()

    def _limpar_aviso(self):
        self._avisou_sem_forma = False
        self._aviso_lbl.configure(text="")

    def _confirmar_e_imprimir(self):
        self._limpar_aviso()
        if self._pedido_salvo:
            self._imprimir_pedido_salvo()
            return

        forma = self._forma_sel.get()
        total = self._state.get("total", 0)

        try:
            vp = float(self._troco_para.get().replace(",", "."))
        except ValueError:
            vp = 0

        troco = max(0, vp - total) if forma == "Dinheiro" else 0

        # Tratar status do PIX
        pix_status = self._pix_status_var.get().strip() if forma == "PIX" else ""
        if forma == "PIX":
            if pix_status:
                forma_gravada = f"PIX ({pix_status.upper()})"
            else:
                forma_gravada = "PIX"
        else:
            forma_gravada = forma

        self._state["forma_pgto"] = forma_gravada
        self._state["pix_status"] = pix_status
        self._state["valor_pago"] = vp
        self._state["troco"]      = troco

        # 1. Salvar no banco SQLite
        carrinho_atual = list(self._state.get("carrinho", []))
        pedido_id = salvar_pedido(self._state, carrinho_atual)
        self._pedido_salvo = {"numero": pedido_id, "itens": carrinho_atual}
        # O cupom usa o mesmo número do Histórico e da nuvem (não o id da linha)
        pedido_gravado, _ = get_pedido_com_itens(pedido_id)
        self._pedido_salvo["numero"] = pedido_gravado["numero"]
        self._atualizar_modo_salvo()

        self._imprimir_pedido_salvo()

    def _imprimir_pedido_salvo(self):
        """Imprime a venda já gravada. Pode ser chamado de novo sem criar outro pedido."""
        # 2. Gerar bytes ESC/POS
        try:
            ticket_bytes = formatar_ticket(self._state, self._pedido_salvo["itens"], self._pedido_salvo["numero"])
        except Exception as e:
            self._pos_impressao_erro(f"Não foi possível montar o cupom: {e}")
            return

        self._btn_imprimir.configure(state="disabled", text="Imprimindo...")
        self._btn_voltar.configure(state="disabled")
        imprimir_ticket(
            ticket_bytes,
            on_success=lambda: self.after(0, self._pos_impressao_sucesso),
            on_error=lambda msg: self.after(0, lambda: self._pos_impressao_erro(msg))
        )

    def _pos_impressao_sucesso(self):
        self._mostrar_sucesso_e_redirecionar()

    def _pos_impressao_erro(self, msg: str):
        self._btn_imprimir.configure(state="normal")
        self._btn_voltar.configure(state="normal")
        self._atualizar_modo_salvo()
        show_printer_error_popup(
            self, msg,
            retry_callback=self._imprimir_pedido_salvo,
            skip_callback=self._mostrar_sucesso_e_redirecionar
        )

    def _mostrar_sucesso_e_redirecionar(self):
        """Notifica sucesso e redireciona automaticamente limpando o pedido."""
        win = ctk.CTkToplevel(self)
        win.title("Pedido Concluído")
        win.geometry("400x230")
        win.grab_set()
        win.resizable(False, False)

        win.update_idletasks()
        px = self.winfo_rootx() + self.winfo_width() // 2 - 200
        py = self.winfo_rooty() + self.winfo_height() // 2 - 115
        win.geometry(f"+{max(0, px)}+{max(0, py)}")

        ctk.CTkLabel(win, text="", image=icone("ok", 52, COR_VERDE_TXT)).pack(pady=(24, 8))
        ctk.CTkLabel(win, text="Pedido concluído!", font=ctk.CTkFont(size=19, weight="bold")).pack()
        ctk.CTkLabel(win, text="Voltando ao cardápio...", font=ctk.CTkFont(size=13), text_color=COR_TEXTO_SUAVE).pack(pady=(2, 10))

        def concluir():
            try:
                win.destroy()
            except Exception:
                pass
            self._on_novo()

        ctk.CTkButton(
            win, text="Novo pedido",
            height=40, font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COR_PRIMARIA, hover_color=COR_PRIMARIA_HVR,
            corner_radius=8,
            command=concluir
        ).pack(fill="x", padx=40, pady=(4, 16))

        win.after(1200, concluir)

    def on_show(self):
        """Chamado quando a tela fica visível."""
        self._pedido_salvo = None
        self._btn_voltar.configure(state="normal")
        self._atualizar_modo_salvo()
        try:
            from services.supabase_sync import atualizar_ultimo_numero_async
            atualizar_ultimo_numero_async()
        except Exception:
            pass
        self._atualizar_resumo()
        self._forma_sel.set("")
        self._troco_para.set("")
        self._troco_result_lbl.configure(text="")
        self._pix_status_var.set("")
        self._pix_frame.grid_remove()
        self._troco_frame.grid_remove()
        self._pintar_formas()
        self._atualizar_pix_btns()
        for btn in self._troco_chip_btns:
            btn.configure(fg_color=COR_NEUTRO)
        self._validar_botao()
