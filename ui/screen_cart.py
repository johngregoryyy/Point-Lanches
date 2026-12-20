# ui/screen_cart.py - Tela 1: Cardápio e Carrinho (v2)
# =============================================================================

import customtkinter as ctk
from database.db import listar_categorias, listar_produtos, listar_adicionais, listar_observacoes_padrao
from ui.components.grade import GradeCartoes
from ui.components.widgets import CartItem, ChipButton, Quantidade, TopBar, habilitar_feedback_clique
from ui.tema import divisor, icone, titulo_secao
from config import (
    COR_AZUL_POINT, COR_CINZA_BARRA, COR_FUNDO, COR_PRIMARIA, COR_PRIMARIA_HVR, COR_SELECAO,
    COR_TEXTO, COR_TEXTO_SUAVE, COR_VERDE, COR_VERDE_HVR,
    COR_DESTAQUE,
)

# Categorias que NÃO exibem adicionais
CATS_SEM_ADICIONAIS = {"bebidas", "pratos feitos", "alaminuta"}


class ScreenCart(ctk.CTkFrame):
    """Tela 1 – Cardápio por categorias + Carrinho lateral."""

    def __init__(self, master, state: dict, on_next, on_admin,
                 on_historico=None, on_balanco=None, on_despesas=None, on_logs=None, on_login=None, on_sync=None, **kwargs):
        super().__init__(master, fg_color=COR_FUNDO, **kwargs)
        self._state        = state
        self._on_next      = on_next
        self._on_historico = on_historico
        self._on_balanco   = on_balanco
        self._on_despesas  = on_despesas
        self._on_logs      = on_logs
        self._on_login     = on_login
        self._on_sync      = on_sync
        self._cat_atual    = None     # None = Todos

        self._build_ui(on_admin)
        self._carregar_categorias()

    def recarregar(self):
        """Redesenha categorias e produtos, só se o cardápio do banco mudou."""
        if self._ler_catalogo() != self._catalogo_exibido:
            self._carregar_categorias()
        if hasattr(self, "_topbar") and hasattr(self._topbar, "atualizar_status_auth"):
            self._topbar.atualizar_status_auth()

    def _ler_catalogo(self):
        return listar_categorias(), listar_produtos()

    def _ao_sincronizar(self):
        """Atualiza a tela de cardápio após sincronização com o banco."""
        self.recarregar()
        if self._on_sync:
            self._on_sync()

    # ── Construção da UI ──────────────────────────────────────────────────────

    def _build_ui(self, on_admin):
        self._topbar = TopBar(
            self, "Cardápio",
            on_admin=on_admin,
            on_logs=self._on_logs,
            on_balanco=self._on_balanco,
            on_despesas=self._on_despesas,
            on_historico=self._on_historico,
            on_login=self._on_login,
            on_sync=self._ao_sincronizar,
        )
        self._topbar.pack(fill="x")

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=12, pady=12)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        # ── Sidebar categorias ──
        self._sidebar = ctk.CTkScrollableFrame(body, width=150, fg_color=COR_CINZA_BARRA)
        self._sidebar.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        # ── Grade de produtos ──
        self._grade = GradeCartoes(body, ao_clicar=self._ao_clicar_produto, colunas=3, altura=76)
        self._grade.grid(row=0, column=1, sticky="nsew")

        # ── Carrinho ──
        cart_panel = ctk.CTkFrame(body, width=330, fg_color=COR_CINZA_BARRA)
        cart_panel.grid(row=0, column=2, sticky="nsew", padx=(8, 0))
        cart_panel.pack_propagate(False)

        topo = ctk.CTkFrame(cart_panel, fg_color="transparent")
        topo.pack(fill="x", padx=16, pady=(12, 6))
        titulo_secao(topo, "Pedido", "carrinho", COR_TEXTO, 15).pack(side="left")
        self._qtd_lbl = ctk.CTkLabel(topo, text="", font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE)
        self._qtd_lbl.pack(side="right")

        # Rodapé primeiro: o total e o botão nunca saem da tela
        cart_footer = ctk.CTkFrame(cart_panel, fg_color="transparent")
        cart_footer.pack(side="bottom", fill="x", padx=16, pady=(4, 14))
        divisor(cart_footer).pack(fill="x", pady=(0, 8))
        linha = ctk.CTkFrame(cart_footer, fg_color="transparent")
        linha.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(linha, text="Subtotal", font=ctk.CTkFont(size=14), text_color=COR_TEXTO_SUAVE).pack(side="left")
        self._subtotal_lbl = ctk.CTkLabel(linha, text="R$ 0,00", font=ctk.CTkFont(size=22, weight="bold"))
        self._subtotal_lbl.pack(side="right")

        self._btn_avancar = ctk.CTkButton(
            cart_footer, text="Avançar para entrega", image=icone("avancar", 16), compound="right",
            height=48, font=ctk.CTkFont(size=15, weight="bold"),
            fg_color=COR_VERDE, hover_color=COR_VERDE_HVR, corner_radius=10,
            state="disabled", command=self._avancar
        )
        self._btn_avancar.pack(fill="x")
        habilitar_feedback_clique(self._btn_avancar, cor_flash=COR_VERDE_HVR, debounce_ms=250)

        self._cart_scroll = ctk.CTkScrollableFrame(cart_panel, fg_color="transparent", corner_radius=0)
        self._cart_scroll.pack(fill="both", expand=True, padx=(8, 2))
        self._vazio_lbl = ctk.CTkLabel(
            self._cart_scroll, text="Nenhum item ainda.\nClique em um produto para adicionar.",
            font=ctk.CTkFont(size=13), text_color=COR_TEXTO_SUAVE
        )
        self._linhas_carrinho: list[tuple[dict, CartItem]] = []

    # ── Categorias ────────────────────────────────────────────────────────────

    def _carregar_categorias(self):
        self._catalogo_exibido = cats, produtos = self._ler_catalogo()
        self._cat_bebida_map = {c["nome"].lower(): bool(c.get("eh_bebida", 0)) for c in cats}
        por_categoria: dict[int, list[dict]] = {}
        for prod in produtos:
            por_categoria.setdefault(prod["categoria_id"], []).append({
                "chave": prod["id"], "titulo": prod["nome"],
                "sub": f"R$ {prod['preco']:.2f}".replace(".", ","), "produto": prod,
            })
        self._secoes = {c["id"]: (c["nome"], por_categoria.get(c["id"], [])) for c in cats}

        for w in self._sidebar.winfo_children():
            w.destroy()
        self._cat_btns: dict[int | None, ctk.CTkButton] = {}
        for cat_id, nome in [(None, "Todos"), *((c["id"], c["nome"]) for c in cats)]:
            btn = ctk.CTkButton(
                self._sidebar, text=nome, height=38, anchor="w", font=ctk.CTkFont(size=13, weight="bold"),
                fg_color="transparent", hover_color=COR_SELECAO, text_color=COR_TEXTO_SUAVE,
                command=lambda cid=cat_id: self._selecionar_categoria(cid)
            )
            btn.pack(fill="x", padx=2, pady=2)
            self._cat_btns[cat_id] = btn

        # Continua na categoria que estava aberta, se ela ainda existir
        self._selecionar_categoria(self._cat_atual if self._cat_atual in self._cat_btns else None)

    def _selecionar_categoria(self, cat_id: int | None):
        """Mostra uma categoria, ou todas quando cat_id é None."""
        for cid in {getattr(self, "_cat_marcada", None), cat_id}:
            if cid in self._cat_btns:
                ativo = cid == cat_id
                self._cat_btns[cid].configure(
                    fg_color=COR_PRIMARIA if ativo else "transparent",
                    hover_color=COR_PRIMARIA_HVR if ativo else COR_SELECAO,
                    text_color="#FFFFFF" if ativo else COR_TEXTO_SUAVE)
        self._cat_atual = self._cat_marcada = cat_id
        self._grade.mostrar(list(self._secoes.values()) if cat_id is None else [self._secoes[cat_id]])

    def _ao_clicar_produto(self, item: dict):
        prod = item["produto"]
        self._abrir_modal_item(
            prod["nome"], prod["preco"], prod.get("descricao") or "",
            prod.get("categoria") or "", bool(prod.get("eh_bebida", 0)))

    # ── Modal de adição ───────────────────────────────────────────────────────

    def _abrir_modal_item(self, nome: str, preco: float,
                          descricao: str, categoria: str, eh_bebida: bool = False):
        modal = ctk.CTkToplevel(self)
        modal.title(f"Adicionar: {nome}")

        is_bebida = bool(eh_bebida) or getattr(self, "_cat_bebida_map", {}).get(categoria.lower(), False) or ("bebida" in categoria.lower())

        modal.update_idletasks()
        sw = modal.winfo_screenwidth()
        sh = modal.winfo_screenheight()

        # Proporção adaptada: bebidas ficam com pop-up compacto e elegante
        if is_bebida:
            mw = min(540, sw - 30)
            mh = min(360, sh - 90)
            modal.minsize(440, 280)
        else:
            mw = min(660, sw - 30)
            mh = min(560, sh - 90)
            modal.minsize(520, 460)

        modal.resizable(True, True)
        modal.grab_set()

        px = max(10, (sw - mw) // 2)
        py = max(10, (sh - mh) // 2)
        modal.geometry(f"{mw}x{mh}+{px}+{py}")

        # ── Estado compartilhado do modal ──
        obs_selecionadas: list[str] = []
        adicionais_selecionados: list[dict] = []  # {"nome":..., "preco":...}
        preco_extra_var = ctk.DoubleVar(value=0.0)
        obs_var         = ctk.StringVar()
        obs_livre_var   = ctk.StringVar()
        qty_var         = ctk.IntVar(value=1)

        # ── 1. RODAPÉ FIXO NO FUNDO (SEMPRE VISÍVEL 100% DO TEMPO) ──
        footer = ctk.CTkFrame(modal, fg_color=COR_CINZA_BARRA, height=70, corner_radius=0)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)

        foot_row = ctk.CTkFrame(footer, fg_color="transparent")
        foot_row.pack(fill="both", expand=True, padx=16, pady=12)
        foot_row.columnconfigure(0, weight=0)
        foot_row.columnconfigure(1, weight=1)

        # Seletor de quantidade no rodapé
        def _mudar_qtd(valor: int):
            qty_var.set(valor)
            _recalcular_preco_total()

        seletor_qtd = Quantidade(foot_row, 1, _mudar_qtd, largura=150, altura=46, tamanho=18, cor_fundo=COR_CINZA_BARRA)
        seletor_qtd.grid(row=0, column=0, padx=(0, 14))
        # Teclado: um número antes do Enter define a quantidade. Clicar no seletor tira o foco da observação
        modal.bind("<Key>", seletor_qtd.digitar)
        seletor_qtd.bind("<Button-1>", lambda e: modal.focus_set(), add="+")

        # Botão confirmar no rodapé
        def confirmar():
            if not modal.winfo_exists():
                return
            extra = sum(a["preco"] for a in adicionais_selecionados)
            partes_obs = []
            if adicionais_selecionados:
                adicionais_str = ", ".join(f"+{a['nome']}" for a in adicionais_selecionados)
                partes_obs.append(f"Adicionais: {adicionais_str}")
            obs_livre = obs_var.get().strip()
            if obs_livre:
                partes_obs.append(obs_livre)
            obs_final = " | ".join(partes_obs)

            self._adicionar_ao_carrinho(
                nome=nome,
                preco=preco + extra,
                obs=obs_final,
                categoria=categoria,
                quantidade=qty_var.get(),
                eh_bebida=is_bebida
            )
            modal.destroy()
            self.winfo_toplevel().focus_force()  # o próximo Enter já vale para a tela

        btn_confirmar = ctk.CTkButton(
            foot_row,
            text="Adicionar",
            height=46,
            font=ctk.CTkFont(size=15, weight="bold"),
            fg_color=COR_VERDE, hover_color=COR_VERDE_HVR,
            corner_radius=10,
            command=confirmar
        )
        btn_confirmar.grid(row=0, column=1, sticky="ew")
        habilitar_feedback_clique(btn_confirmar, cor_flash=COR_VERDE_HVR, debounce_ms=250)

        # ── 2. ÁREA ROLÁVEL CENTRAL (CABEÇALHO + OBS + ADICIONAIS) ──
        scroll = ctk.CTkScrollableFrame(modal, fg_color="transparent", corner_radius=0)
        scroll.pack(side="top", fill="both", expand=True, padx=10, pady=(6, 2))

        topo = ctk.CTkFrame(scroll, fg_color="transparent")
        topo.pack(fill="x", padx=14, pady=(6, 0))
        preco_base_lbl = ctk.CTkLabel(topo, text="", font=ctk.CTkFont(size=18, weight="bold"), text_color=COR_AZUL_POINT)
        preco_base_lbl.pack(side="right", anchor="n")
        ctk.CTkLabel(
            topo, text=nome, font=ctk.CTkFont(size=20, weight="bold"), anchor="w", justify="left", wraplength=mw - 250
        ).pack(side="left")

        if descricao:
            ctk.CTkLabel(
                scroll, text=descricao, font=ctk.CTkFont(size=13), text_color=COR_TEXTO_SUAVE,
                anchor="w", justify="left", wraplength=mw - 70
            ).pack(fill="x", pady=(2, 8), padx=14)

        def _recalcular_preco_total():
            extra = sum(a["preco"] for a in adicionais_selecionados)
            preco_extra_var.set(extra)
            unit_total = preco + extra
            tot_geral = unit_total * qty_var.get()

            preco_base_lbl.configure(
                text=f"R$ {unit_total:.2f}".replace(".", ",") +
                     (f"  (+R$ {extra:.2f})".replace(".", ",") if extra > 0 else "")
            )
            btn_confirmar.configure(
                text=f"Adicionar ao pedido   R$ {tot_geral:.2f}".replace(".", ",")
            )

        def _atualizar_obs_field():
            partes = list(obs_selecionadas)
            livre = obs_livre_var.get().strip()
            if livre:
                partes.append(livre)
            obs_var.set(", ".join(partes))

        # ── Observações rápidas (3 colunas) ──
        # Bebidas NÃO exibem observações pré-definidas de lanches (como "Sem Maionese")
        if not is_bebida:
            obs_rapidas_db = listar_observacoes_padrao(apenas_ativas=True)
            if obs_rapidas_db:
                ctk.CTkLabel(
                    scroll, text="Observações rápidas",
                    font=ctk.CTkFont(size=13, weight="bold")
                ).pack(anchor="w", padx=14, pady=(4, 2))

                obs_frame = ctk.CTkFrame(scroll, fg_color="transparent")
                obs_frame.pack(fill="x", padx=10, pady=2)
                for c in range(3):
                    obs_frame.columnconfigure(c, weight=1)

                def on_obs_chip(texto: str, selecionado: bool):
                    if selecionado and texto not in obs_selecionadas:
                        obs_selecionadas.append(texto)
                    elif not selecionado and texto in obs_selecionadas:
                        obs_selecionadas.remove(texto)
                    _atualizar_obs_field()

                for idx, obs_item in enumerate(obs_rapidas_db):
                    chip = ChipButton(
                        obs_frame, text=obs_item["texto"],
                        on_select=on_obs_chip
                    )
                    chip.grid(row=idx // 3, column=idx % 3, padx=4, pady=3, sticky="ew")

        # Campo de observação livre
        ctk.CTkLabel(
            scroll, text="Outra observação",
            font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE
        ).pack(anchor="w", padx=14, pady=(8, 0))

        ph_obs = "Ex: bem gelada, com copo e gelo..." if is_bebida else "Ex: bem passado, sem sal..."
        ctk.CTkEntry(
            scroll, textvariable=obs_livre_var,
            placeholder_text=ph_obs,
            height=36, font=ctk.CTkFont(size=13)
        ).pack(fill="x", padx=14, pady=(2, 10))
        obs_livre_var.trace_add("write", lambda *_: _atualizar_obs_field())

        # ── Adicionais em 3 colunas (aproveita melhor o espaço) ──
        # Bebidas NÃO exibem adicionais
        if not is_bebida and categoria.lower() not in CATS_SEM_ADICIONAIS:
            adicionais_db = listar_adicionais()
            if adicionais_db:
                ctk.CTkLabel(
                    scroll,
                    text="Adicionais",
                    font=ctk.CTkFont(size=13, weight="bold")
                ).pack(anchor="w", padx=14, pady=(4, 2))

                add_frame = ctk.CTkFrame(scroll, fg_color="transparent")
                add_frame.pack(fill="x", padx=10, pady=2)
                for c in range(3):
                    add_frame.columnconfigure(c, weight=1)

                def on_adicional_chip(add: dict, texto: str, selecionado: bool):
                    if selecionado:
                        if add not in adicionais_selecionados:
                            adicionais_selecionados.append(add)
                    else:
                        if add in adicionais_selecionados:
                            adicionais_selecionados.remove(add)
                    _recalcular_preco_total()

                for idx, ad in enumerate(adicionais_db):
                    label_add = f"{ad['nome']}  + R$ {ad['preco']:.2f}".replace(".", ",")
                    chip = ChipButton(
                        add_frame,
                        text=label_add,
                        on_select=lambda t, s, a=ad: on_adicional_chip(a, t, s)
                    )
                    chip.grid(row=idx // 3, column=idx % 3, padx=4, pady=3, sticky="ew")

        # Inicializar cálculo de preço no botão
        _recalcular_preco_total()

        # ── Bind Enter → confirmar em todo o modal (v1.2.0) ──────────────────
        # Permite que o operador pressione Enter para confirmar sem usar o mouse
        # after_idle: a janela só fecha depois que o app registra a tecla (Enter segurado não avança de tela)
        modal.bind("<Return>", lambda e: modal.after_idle(confirmar))

    # ── Carrinho ──────────────────────────────────────────────────────────────

    def _adicionar_ao_carrinho(self, nome: str, preco: float,
                               obs: str, categoria: str, quantidade: int = 1,
                               eh_bebida: bool = False):
        item = {
            "nome":       nome,
            "preco_unit": preco,
            "quantidade": quantidade,
            "observacao": obs,
            "categoria":  categoria,
            "eh_bebida":  bool(eh_bebida),
        }
        self._state.setdefault("carrinho", []).append(item)
        self._renderizar_carrinho()

    def _renderizar_carrinho(self):
        """Deixa as linhas iguais ao carrinho, criando ou removendo só o que mudou."""
        carrinho = self._state.get("carrinho", [])
        novas = []
        for item, linha in self._linhas_carrinho:
            if any(item is atual for atual in carrinho):
                novas.append((item, linha))
            else:
                linha.destroy()
        for item in carrinho[len(novas):]:
            linha = CartItem(
                self._cart_scroll, item,
                on_change=self._atualizar_subtotal,
                on_remove=self._remover_item
            )
            linha.pack(fill="x", pady=(0, 8), padx=(4, 2))
            novas.append((item, linha))
        adicionou = len(novas) > len(self._linhas_carrinho)
        self._linhas_carrinho = novas

        if carrinho:
            self._vazio_lbl.pack_forget()
        elif not self._vazio_lbl.winfo_manager():
            self._vazio_lbl.pack(pady=60)
        self._atualizar_subtotal()
        if adicionou:  # o item novo entra no fim da lista: rola até ele
            self.after_idle(self._rolar_carrinho_ao_fim)

    def _rolar_carrinho_ao_fim(self):
        self._cart_scroll.update_idletasks()
        self._cart_scroll._parent_canvas.yview_moveto(1.0)

    def _atualizar_subtotal(self):
        carrinho = self._state.get("carrinho", [])
        sub = sum(i["quantidade"] * i["preco_unit"] for i in carrinho)
        qtd = sum(i["quantidade"] for i in carrinho)
        self._state["subtotal"] = sub
        self._subtotal_lbl.configure(text=f"R$ {sub:.2f}".replace(".", ","))
        self._qtd_lbl.configure(text=f"{qtd} {'item' if qtd == 1 else 'itens'}" if qtd else "")
        estado = "normal" if carrinho else "disabled"
        if self._btn_avancar.cget("state") != estado:
            self._btn_avancar.configure(state=estado)

    def _remover_item(self, item: dict):
        # Compara pelo próprio objeto: dois itens iguais são linhas diferentes
        self._state["carrinho"][:] = [i for i in self._state["carrinho"] if i is not item]
        self._renderizar_carrinho()

    def _avancar(self):
        self._on_next()

    def avancar_com_enter(self):
        if self._state.get("carrinho"):
            self._avancar()
            return
        # Pedido vazio: destaca o aviso que já está na tela
        self._vazio_lbl.configure(text_color=COR_DESTAQUE)
        self.after(1500, lambda: self._vazio_lbl.configure(text_color=COR_TEXTO_SUAVE))

    def on_show(self):
        """Chamado quando a tela fica visível (transição instantânea sem recriar widgets do catálogo)."""
        self._renderizar_carrinho()
        if hasattr(self, "_topbar") and hasattr(self._topbar, "atualizar_status_auth"):
            self._topbar.atualizar_status_auth()
