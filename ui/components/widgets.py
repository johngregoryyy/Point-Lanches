# ui/components/widgets.py - Componentes reutilizáveis (v2)
# =============================================================================

import tkinter as tk
import customtkinter as ctk
from version import __version__
from config import (
    COR_AZUL_POINT, COR_BORDA, COR_CAMPO, COR_CINZA_BARRA, COR_CINZA_CARD, COR_NEUTRO,
    COR_PRIMARIA, COR_PRIMARIA_HVR, COR_SELECAO, COR_TEXTO, COR_TEXTO_FRACO, COR_TEXTO_SUAVE, COR_VERMELHO_TXT,
    COR_VERDE, FONTE_APP,
)
from ui.tema import icone
from ui.components.grade import retangulo


# ── Utilitário de Feedback Visual e Prevenção de Duplo-Clique ──────────────────

def com_feedback_clique(botao: ctk.CTkButton, comando, cor_flash: str = None, debounce_ms: int = 180):
    """
    Envolve o comando de um botão para:
    1. Fornecer feedback visual/tátil imediato de clique (flash na cor de destaque).
    2. Bloquear cliques acidentais múltiplos (debounce de 180ms para operadores de caixa).
    """
    bloqueado = False

    def wrapper(*args, **kwargs):
        nonlocal bloqueado
        if bloqueado:
            return
        bloqueado = True

        try:
            cor_atual = botao.cget("fg_color")
            flash = cor_flash or (COR_VERDE if cor_atual != COR_VERDE else COR_PRIMARIA_HVR)
            botao.configure(fg_color=flash)
            botao.after(90, lambda: botao.configure(fg_color=cor_atual) if botao.winfo_exists() else None)
        except Exception:
            pass

        try:
            if comando:
                return comando(*args, **kwargs)
        finally:
            if botao.winfo_exists():
                botao.after(debounce_ms, _liberar)

    def _liberar():
        nonlocal bloqueado
        bloqueado = False

    return wrapper


def habilitar_feedback_clique(botao: ctk.CTkButton, cor_flash: str = None, debounce_ms: int = 180) -> ctk.CTkButton:
    """Aplica o wrapper com feedback tátil e debounce a um CTkButton já existente."""
    cmd_original = botao.cget("command")
    if not cmd_original:
        return botao
    botao.configure(command=com_feedback_clique(botao, cmd_original, cor_flash=cor_flash, debounce_ms=debounce_ms))
    return botao


class ChipButton(ctk.CTkButton):
    """Botão chip estilo pill com feedback tátil na seleção."""

    def __init__(self, master, text: str, on_select=None,
                 selected=False, **kwargs):
        self._selected  = selected
        self._on_select = on_select
        self._text      = text

        super().__init__(
            master,
            text=text,
            height=32,
            corner_radius=8,
            font=ctk.CTkFont(size=12),
            border_width=1,
            **kwargs
        )
        self._apply_state()
        self.configure(command=self._toggle)

    def _toggle(self):
        self._selected = not self._selected
        self._apply_state()
        if self._on_select:
            self._on_select(self._text, self._selected)

    def _apply_state(self):
        if self._selected:
            self.configure(
                fg_color=COR_PRIMARIA,
                hover_color=COR_PRIMARIA_HVR,
                text_color="#FFFFFF",
                border_color=COR_AZUL_POINT,
            )
        else:
            self.configure(
                fg_color=COR_CINZA_CARD,
                hover_color=COR_SELECAO,
                text_color=COR_TEXTO,
                border_color=COR_BORDA,
            )

    def set_selected(self, val: bool):
        if val == self._selected:
            return  # sem mudança, sem redesenho
        self._selected = val
        self._apply_state()

    @property
    def selected(self):
        return self._selected


class RadioChip(ctk.CTkFrame):
    """Grupo de chips de seleção única (radio-style)."""

    def __init__(self, master, opcoes: list, on_change=None,
                 selecionado=None, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self._on_change   = on_change
        self._selecionado = selecionado
        self._chips: dict[str, ChipButton] = {}

        for i, op in enumerate(opcoes):
            chip = ChipButton(
                self, text=str(op),
                selected=(str(op) == str(selecionado)),
                on_select=self._on_chip_select
            )
            chip.grid(row=0, column=i, padx=4, pady=4, sticky="w")
            self._chips[str(op)] = chip

    def _on_chip_select(self, texto: str, _estado: bool):
        for k, chip in self._chips.items():
            chip.set_selected(k == texto)
        self._selecionado = texto
        if self._on_change:
            self._on_change(texto)

    def get(self):
        return self._selecionado

    def set(self, val):
        self._on_chip_select(str(val), True)


class Quantidade(tk.Canvas):
    """Seletor de quantidade em uma peça só: [ −  2  + ]."""

    def __init__(self, master, valor: int, ao_mudar, largura=104, altura=32, tamanho=14, cor_fundo=COR_CINZA_CARD):
        self._esc = esc = ctk.ScalingTracker.get_widget_scaling(master)
        self._larg, self._alt = round(largura * esc), round(altura * esc)
        super().__init__(master, width=self._larg, height=self._alt, bg=cor_fundo, highlightthickness=0, bd=0, cursor="hand2")
        self._valor, self._ao_mudar = valor, ao_mudar
        self._lado_ativo = 0
        self._digitado, self._hora_digito = 0, 0

        raio, linha = round(8 * esc), max(1, round(esc))
        self._img_fundo = retangulo(self, self._larg, self._alt, raio, COR_CAMPO, COR_BORDA, cor_fundo, linha)
        folga = max(2, round(3 * esc))
        lado = self._alt - 2 * folga
        self._img_lado = {cor: retangulo(self, lado, lado, raio - folga // 2, cor, cor, COR_CAMPO)
                          for cor in (COR_NEUTRO, COR_PRIMARIA)}
        self.create_image(0, 0, image=self._img_fundo, anchor="nw")
        self._lados = {
            -1: self.create_image(folga, folga, image=self._img_lado[COR_NEUTRO], anchor="nw"),
            1: self.create_image(self._larg - folga, folga, image=self._img_lado[COR_NEUTRO], anchor="ne"),
        }
        # Sinais desenhados como traços, sempre centralizados e nítidos
        meio, braco, traco = self._alt // 2, round(5 * esc), max(2, round(1.6 * esc))
        self._menos = self.create_line(meio - braco, meio, meio + braco + 1, meio, width=traco, fill=COR_TEXTO)
        cx = self._larg - meio
        self.create_line(cx - braco, meio, cx + braco + 1, meio, width=traco, fill=COR_TEXTO)
        self.create_line(cx, meio - braco, cx, meio + braco + 1, width=traco, fill=COR_TEXTO)
        self._texto = self.create_text(self._larg // 2, meio, fill=COR_TEXTO, font=(FONTE_APP, -round(tamanho * esc), "bold"))
        self._mostrar()

        self.bind("<Motion>", lambda e: self._destacar(self._lado(e.x)))
        self.bind("<Leave>", lambda e: self._destacar(0))
        self.bind("<Button-1>", lambda e: self._mudar(self._lado(e.x)))
        self.bind("<Double-Button-1>", lambda e: self._mudar(self._lado(e.x)))  # cliques rápidos contam todos

    def _lado(self, x):
        return -1 if x < self._alt else 1 if x > self._larg - self._alt else 0

    def _destacar(self, lado):
        if lado == -1 and self._valor <= 1:
            lado = 0
        if lado != self._lado_ativo:
            for k, item in self._lados.items():
                self.itemconfigure(item, image=self._img_lado[COR_PRIMARIA if k == lado else COR_NEUTRO])
            self._lado_ativo = lado

    def _mudar(self, passo):
        if passo and self._valor + passo >= 1:
            self._valor += passo
            self._mostrar()
            self._ao_mudar(self._valor)

    def digitar(self, evento):
        """Números do teclado definem a quantidade: 5 vira 5; 1 e 2 em seguida viram 12. Backspace volta para 1."""
        if isinstance(evento.widget, tk.Entry):
            return  # está escrevendo em um campo de texto
        if evento.keysym == "BackSpace":
            novo = 1
        elif evento.char and evento.char in "0123456789":
            continua = evento.time - self._hora_digito < 1000 and self._digitado < 10
            self._digitado = (self._digitado * 10 if continua else 0) + int(evento.char)
            self._hora_digito = evento.time
            novo = self._digitado
        else:
            return
        if novo >= 1:
            self._valor = novo
            self._mostrar()
            self._ao_mudar(novo)

    def _mostrar(self):
        self.itemconfigure(self._texto, text=str(self._valor))
        self.itemconfigure(self._menos, fill=COR_TEXTO if self._valor > 1 else COR_TEXTO_FRACO)
        if self._valor <= 1:
            self._destacar(0)


class CartItem(ctk.CTkFrame):
    """Item do carrinho: nome e lixeira em cima, observação no meio, quantidade e preço embaixo."""

    def __init__(self, master, item: dict,
                 on_change=None, on_remove=None, **kwargs):
        super().__init__(master, fg_color=COR_CINZA_CARD, corner_radius=10, **kwargs)
        self._item      = item
        self._on_change = on_change
        self._on_remove = on_remove
        self.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self, text=item["nome"], font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w", justify="left", wraplength=225
        ).grid(row=0, column=0, padx=(12, 4), pady=(8, 0), sticky="ew")

        ctk.CTkButton(
            self, text="", image=icone("lixeira", 15, COR_TEXTO_SUAVE), width=28, height=26,
            fg_color="transparent", hover_color=COR_SELECAO, corner_radius=6, command=self._remove
        ).grid(row=0, column=1, padx=(0, 8), pady=(8, 0), sticky="ne")

        if item.get("observacao"):
            ctk.CTkLabel(
                self, text=item["observacao"], font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE,
                anchor="w", justify="left", wraplength=255
            ).grid(row=1, column=0, columnspan=2, padx=12, sticky="ew")

        rodape = ctk.CTkFrame(self, fg_color="transparent")
        rodape.grid(row=2, column=0, columnspan=2, padx=12, pady=(4, 10), sticky="ew")
        Quantidade(rodape, item["quantidade"], self._mudar_quantidade).pack(side="left")
        self._preco_lbl = ctk.CTkLabel(rodape, text="", font=ctk.CTkFont(size=15, weight="bold"), text_color=COR_AZUL_POINT)
        self._preco_lbl.pack(side="right")
        self._mostrar_preco()

    def _mostrar_preco(self):
        total = self._item["quantidade"] * self._item["preco_unit"]
        self._preco_lbl.configure(text=f"R$ {total:.2f}".replace(".", ","))

    def _mudar_quantidade(self, valor: int):
        self._item["quantidade"] = valor
        self._mostrar_preco()
        if self._on_change:
            self._on_change()

    def _remove(self):
        if self._on_remove:
            self._on_remove(self._item)


def linha_valor(master, rotulo: str, destaque=False):
    """Linha 'rótulo à esquerda, valor à direita'. Devolve (linha, label do valor)."""
    linha = ctk.CTkFrame(master, fg_color="transparent")
    ctk.CTkLabel(
        linha, text=rotulo, font=ctk.CTkFont(size=17 if destaque else 13, weight="bold" if destaque else "normal"),
        text_color=COR_TEXTO if destaque else COR_TEXTO_SUAVE
    ).pack(side="left")
    valor = ctk.CTkLabel(
        linha, text="R$ 0,00", font=ctk.CTkFont(size=24 if destaque else 14, weight="bold"),
        text_color=COR_AZUL_POINT if destaque else COR_TEXTO
    )
    valor.pack(side="right")
    return linha, valor


class TopBar(ctk.CTkFrame):
    """Barra superior com logo, etapa do pedido e botões de ação."""

    ETAPAS = ("Cardápio", "Entrega", "Pagamento")

    def __init__(self, master, titulo: str,
                 on_admin=None, on_historico=None, on_balanco=None, on_despesas=None, on_logs=None, on_login=None, on_sync=None, **kwargs):
        super().__init__(master, height=54, corner_radius=0,
                         fg_color=COR_CINZA_BARRA, **kwargs)
        self.pack_propagate(False)
        self._on_login = on_login
        self._on_sync = on_sync
        self._abrindo = False  # True enquanto a ação clicada carrega: cliques na barra são ignorados

        logo = ctk.CTkFrame(self, fg_color="transparent")
        logo.pack(side="left", padx=(16, 22))
        for texto, cor in (("Point", COR_TEXTO), (" Lanches", COR_AZUL_POINT)):
            ctk.CTkLabel(logo, text=texto, font=ctk.CTkFont(size=19, weight="bold"), text_color=cor).pack(side="left")
        ctk.CTkLabel(
            logo, text=f"v{__version__}", font=ctk.CTkFont(size=11), text_color=COR_TEXTO_FRACO
        ).pack(side="left", padx=(6, 0), pady=(5, 0))

        # Etapas do pedido, com a atual destacada
        atual = self.ETAPAS.index(titulo)
        self._etapas = ctk.CTkFrame(self, fg_color="transparent")
        self._etapas.pack(side="left")
        for i, etapa in enumerate(self.ETAPAS):
            ctk.CTkLabel(
                self._etapas, text=f"{i + 1}  {etapa}", height=28, corner_radius=8,
                font=ctk.CTkFont(size=13, weight="bold" if i == atual else "normal"),
                fg_color=COR_PRIMARIA if i == atual else "transparent",
                text_color="#FFFFFF" if i == atual else COR_TEXTO_SUAVE if i < atual else COR_TEXTO_FRACO
            ).pack(side="left", padx=2)

        # Botões à direita (ordem inversa com side=right)
        self._atalhos = []
        for texto, nome_icone, comando in (
            ("Ajustes", "ajustes", on_admin), ("Logs", "info", on_logs), ("Balanço", "grafico", on_balanco),
            ("Despesas", "dinheiro", on_despesas), ("Histórico", "historico", on_historico),
        ):
            if comando:
                self._atalho(texto, nome_icone, comando)
        if on_sync:
            self._btn_sync = self._atalho("Sincronizar", "sincronizar", self._disparar_sync)
        self.bind("<Configure>", self._ajustar_atalhos)

        # Botão de Login / Conectar Nuvem (visível em modo offline, oculto quando logado)
        self._btn_cloud_login = ctk.CTkButton(
            self, text="Conectar", image=icone("nuvem", 16), width=100, height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: self._clicar(self._btn_cloud_login, "nuvem", self._disparar_login)
        )

        # Listener para auto-ocultação quando logado no Supabase
        try:
            from services.supabase_auth import auth_manager
            auth_manager.add_auth_listener(self.atualizar_status_auth)
            # O botão só deve ser empacotado inicialmente se o usuário NÃO estiver logado
            if not auth_manager.is_authenticated() and self._on_login:
                self._btn_cloud_login.pack(side="right", padx=5)
        except Exception:
            if self._on_login:
                self._btn_cloud_login.pack(side="right", padx=5)

    def _atalho(self, texto, nome_icone, comando):
        btn = ctk.CTkButton(
            self, text=texto, image=icone(nome_icone, 16, COR_TEXTO_SUAVE), width=36, height=34,
            font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE,
            fg_color="transparent", hover_color=COR_SELECAO
        )
        btn.configure(command=lambda: self._clicar(btn, nome_icone, comando))
        btn.pack(side="right", padx=2)
        self._atalhos.append((btn, texto))
        return btn

    # ── Confirmação de clique ─────────────────────────────────────────────────

    def _clicar(self, btn, nome_icone, comando):
        """Esmaece e trava o botão na hora; a ação só roda depois que isso já está na tela."""
        if self._abrindo or btn.cget("state") == "disabled":
            return
        self._abrindo = True
        normal = {"fg_color": btn.cget("fg_color"), "image": btn.cget("image"), "state": "normal"}
        btn.configure(fg_color=COR_CAMPO, image=icone(nome_icone, 16, COR_TEXTO_FRACO), state="disabled")
        self.update_idletasks()
        self.after(10, lambda: self._executar(btn, normal, comando))

    def _executar(self, btn, normal, comando):
        def restaurar():
            if btn.winfo_exists():
                btn.configure(**normal)

        try:
            resultado = comando()
        except Exception:
            restaurar()
            raise
        finally:
            # A folga descarta os cliques feitos enquanto a janela carregava
            self.after(150, self._liberar_barra)

        if isinstance(resultado, tk.Toplevel) and resultado.winfo_exists():
            # O botão volta ao normal quando a janela que ele abriu for fechada
            resultado.bind("<Destroy>", lambda e: restaurar() if e.widget is resultado else None, add="+")
        elif btn is not getattr(self, "_btn_sync", None):  # o Sincronizar volta sozinho, quando termina
            self.after(400, restaurar)

    def _liberar_barra(self):
        self._abrindo = False

    def _ajustar_atalhos(self, evento):
        """Em janelas estreitas, os atalhos ficam só com o ícone."""
        compacto = evento.width / ctk.ScalingTracker.get_widget_scaling(self) < 1160
        if compacto != getattr(self, "_compacto", False):
            self._compacto = compacto
            for btn, texto in self._atalhos:
                btn.configure(text="" if compacto else texto)

    def _disparar_sync(self):
        """Dispara sincronização bidirecional em segundo plano com feedback visual."""
        if not hasattr(self, "_btn_sync"):
            return
        self._btn_sync.configure(image=icone("relogio", 16, COR_AZUL_POINT))

        def _worker():
            ok = False
            try:
                from services.supabase_sync import sincronizar_tudo_com_supabase
                ok = sincronizar_tudo_com_supabase(timeout=6)
            except Exception as e:
                print(f"Erro ao sincronizar manualmente: {e}")

            def _voltar_ao_normal():
                if self.winfo_exists():
                    self._btn_sync.configure(
                        text="" if getattr(self, "_compacto", False) else "Sincronizar", fg_color="transparent", state="normal",
                        image=icone("sincronizar", 16, COR_TEXTO_SUAVE), text_color_disabled=COR_TEXTO_FRACO)

            def _update_ui():
                if not self.winfo_exists():
                    return
                if ok:
                    self._btn_sync.configure(image=icone("ok", 16, COR_AZUL_POINT))
                else:
                    self._btn_sync.configure(text="Não sincronizou", image=icone("nuvem", 16, COR_VERMELHO_TXT), text_color_disabled=COR_VERMELHO_TXT)
                self.after(1200 if ok else 4000, _voltar_ao_normal)
                if self._on_sync:
                    self._on_sync()

            try:
                self.after(0, _update_ui)
            except Exception:
                pass

        import threading
        threading.Thread(target=_worker, daemon=True).start()

    def _disparar_login(self):
        if self._on_login:
            return self._on_login()

    def atualizar_status_auth(self, logado: bool = None):
        """Atualiza a visibilidade do botão de login: caso esteja logado, o ícone SOME."""
        def _apply():
            nonlocal logado
            if logado is None:
                try:
                    from services.supabase_auth import auth_manager
                    logado = auth_manager.is_authenticated()
                except Exception:
                    logado = False

            if not hasattr(self, "_btn_cloud_login") or not self._btn_cloud_login.winfo_exists():
                return

            if logado:
                # Caso esteja logado, remove o botão incondicionalmente
                try:
                    self._btn_cloud_login.pack_forget()
                except Exception:
                    pass
            else:
                # Caso esteja offline, exibe o ícone de login junto aos outros botões
                if self._on_login and self._btn_cloud_login.winfo_manager() != "pack":
                    try:
                        self._btn_cloud_login.pack(side="right", padx=5)
                    except Exception:
                        pass

        try:
            self.after(0, _apply)
        except Exception:
            _apply()
