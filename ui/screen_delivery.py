import re
import unicodedata
import customtkinter as ctk
from database.db import (
    listar_taxas, listar_ruas,
    registrar_callback_ruas_modificadas, desregistrar_callback_ruas_modificadas,
    obter_historico_endereco
)
from ui.components.grade import GradeCartoes
from ui.components.widgets import TopBar, ChipButton, habilitar_feedback_clique, linha_valor
from ui.tema import divisor, icone, titulo_secao
from config import (
    BAIRROS_DOIS_IRMAOS, COR_AZUL_POINT, COR_CINZA_BARRA, COR_FUNDO, COR_NEUTRO, COR_NEUTRO_HVR,
    COR_TEXTO_SUAVE, COR_VERDE, COR_VERDE_HVR, RUAS_DOIS_IRMAOS, TAXAS_RAPIDAS,
    COR_DESTAQUE,
)

# ── Gerador Dinâmico de Acrônimos e Siglas de Ruas ─────────────────────────────
GENERICOS_VIAS = {
    'rua', 'r', 'avenida', 'av', 'travessa', 'trav',
    'estrada', 'estr', 'alameda', 'al', 'beco', 'rodovia', 'rod'
}
PREPOSICOES_VIAS = {'de', 'da', 'do', 'dos', 'das', 'e'}


def _strip_accents(text: str) -> str:
    """Remove acentos e converte para minúsculas (ex: 'São' -> 'sao')."""
    nfkd = unicodedata.normalize('NFKD', text)
    return ''.join(c for c in nfkd if not unicodedata.combining(c)).lower()


def gerar_acronimos_rua(nome: str) -> set[str]:
    """
    Gera dinamicamente siglas e acrônimos automáticos para qualquer rua sem listas fixas.
    Exemplos:
      'Avenida São Miguel'   -> {'sm', 'asm'}
      'Rua Alberto Rübenich' -> {'ar', 'rar'}
      'Rua 10 de Setembro'   -> {'10', '10s', 'r10', 'r10s'}
      'Rua Novo Hamburgo'    -> {'nh', 'rnh'}
      'Rua São Leopoldo'     -> {'sl', 'rsl'}
      'Avenida Florestal'    -> {'fl', 'flo', 'af'}
      'Avenida Sapiranga'    -> {'sap', 'as', 'sa'}
    """
    clean = _strip_accents(nome)
    tokens = re.findall(r'[a-z0-9]+', clean)
    if not tokens:
        return set()

    acronyms = set()
    has_generic = tokens[0] in GENERICOS_VIAS
    gen_initial = tokens[0][0] if has_generic else ""
    sig_tokens = [t for t in (tokens[1:] if has_generic else tokens) if t not in PREPOSICOES_VIAS]

    if not sig_tokens:
        sig_tokens = tokens

    # 1. Sigla pelas palavras significativas restantes
    parts = [t if t.isdigit() else t[0] for t in sig_tokens]
    sigla_base = "".join(parts)
    if len(sigla_base) >= 2 or sigla_base.isdigit():
        acronyms.add(sigla_base)
        if gen_initial:
            acronyms.add(gen_initial + sigla_base)

    # 2. Casos com números (ex: 10, 25)
    for t in sig_tokens:
        if t.isdigit():
            acronyms.add(t)
            if gen_initial:
                acronyms.add(gen_initial + t)

    # 3. Se houver apenas 1 palavra significativa (ex: Florestal -> fl, flo, af)
    if len(sig_tokens) == 1:
        w = sig_tokens[0]
        if not w.isdigit():
            if len(w) >= 2:
                acronyms.add(w[:2])
            if len(w) >= 3:
                acronyms.add(w[:3])
            if gen_initial:
                acronyms.add(gen_initial + w[0])
    elif len(sig_tokens) >= 2:
        p1 = sig_tokens[0] if sig_tokens[0].isdigit() else sig_tokens[0][0]
        p2 = sig_tokens[1] if sig_tokens[1].isdigit() else sig_tokens[1][0]
        sigla_dupla = f"{p1}{p2}"
        acronyms.add(sigla_dupla)
        if gen_initial:
            acronyms.add(f"{gen_initial}{sigla_dupla}")

    return {a for a in acronyms if len(a) >= 2 or a.isdigit()}


class ScreenDelivery(ctk.CTkFrame):
    """
    Tela 2 – Dados de entrega + Taxa de tele com Multi-Grid de ruas e botões dinâmicos.
    """

    def __init__(self, master, state: dict, on_next, on_back, on_admin,
                 on_historico=None, on_balanco=None, on_despesas=None, **kwargs):
        super().__init__(master, fg_color=COR_FUNDO, **kwargs)
        self._state        = state
        self._on_next      = on_next
        self._on_back      = on_back
        self._on_historico = on_historico
        self._on_balanco   = on_balanco
        self._on_despesas  = on_despesas

        self._taxa_var     = ctk.StringVar(value="0")
        self._bairro_sel   = ctk.StringVar()
        self._rua_var      = ctk.StringVar()
        self._busca_rua    = ctk.StringVar()

        self._debounce_id = None
        self._hist_debounce_id = None
        self._endereco_consultado = None  # último (rua, número) pesquisado
        self._avisando = False            # o texto abaixo da taxa é um aviso de campo faltando
        self._taxa_auto = False           # taxa na tela veio do histórico, não do operador
        self._taxa_chips: list[ChipButton] = []
        self._taxas_exibidas = None       # opções de taxa já desenhadas
        self._bairro_chips: list[ChipButton] = []

        self._ruas_todas: list[str] = []
        self._ruas_indices: list[tuple[str, str, set[str]]] = []
        self._ruas_map: dict[str, dict] = {}
        self._carregar_ruas()

        # Inscrição para sincronização em tempo real de novas ruas
        registrar_callback_ruas_modificadas(self._ao_notificar_ruas_modificadas)

        self._build_ui(on_admin)

    def _ao_notificar_ruas_modificadas(self):
        try:
            self.after(0, self._carregar_ruas)
        except Exception:
            pass

    def destroy(self):
        try:
            desregistrar_callback_ruas_modificadas(self._ao_notificar_ruas_modificadas)
        except Exception:
            pass
        super().destroy()

    # ── Build ─────────────────────────────────────────────────────────────────

    def _build_ui(self, on_admin):
        TopBar(
            self, "Entrega",
            on_admin=on_admin,
            on_balanco=self._on_balanco,
            on_despesas=self._on_despesas,
            on_historico=self._on_historico,
        ).pack(fill="x")

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=12, pady=12)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        # ── Coluna Esquerda: Cliente e Endereço ──
        left = ctk.CTkFrame(body, fg_color=COR_CINZA_BARRA)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(4, weight=1)  # a lista de ruas ocupa a altura que sobrar

        self._nome_var = ctk.StringVar()
        self._fone_var = ctk.StringVar()
        self._num_var  = ctk.StringVar()
        self._comp_var = ctk.StringVar()
        self._ref_var  = ctk.StringVar()

        titulo_secao(left, "Cliente", "pessoa").grid(row=0, column=0, sticky="w", padx=16, pady=(12, 4))
        cliente = ctk.CTkFrame(left, fg_color="transparent")
        cliente.grid(row=1, column=0, sticky="ew", padx=12)
        self._nome_entry = self._campo(cliente, 0, 3, "Nome", self._nome_var)
        self._campo(cliente, 1, 2, "Telefone / WhatsApp", self._fone_var)

        titulo_secao(left, "Endereço", "local").grid(row=2, column=0, sticky="w", padx=16, pady=(12, 4))
        endereco = ctk.CTkFrame(left, fg_color="transparent")
        endereco.grid(row=3, column=0, sticky="ew", padx=12)
        self._entry_rua = self._campo(endereco, 0, 5, "Rua (digite para buscar ou clique abaixo)", self._rua_var)
        self._num_entry = self._campo(endereco, 1, 1, "Número", self._num_var)
        self._campo(endereco, 2, 2, "Compl. / Apto", self._comp_var)
        self._campo(endereco, 3, 3, "Ponto de referência", self._ref_var)
        self._rua_var.trace_add("write", self._filtrar_grid_ruas)
        self._num_var.trace_add("write", self._on_num_change_debounce)

        self._grade_ruas = GradeCartoes(
            left, ao_clicar=lambda item: self._selecionar_rua(item["chave"]), colunas=3, altura=34, espaco=6,
            tam_titulo=12, cor_fundo=COR_CINZA_BARRA)
        self._grade_ruas.grid(row=4, column=0, sticky="nsew", padx=(16, 8), pady=(10, 4))
        self._renderizar_grid_ruas(self._ruas_todas[:30])

        # ── Bairros (Chips Rápidos) ──
        titulo_secao(left, "Bairro", "bairro").grid(row=5, column=0, sticky="w", padx=16, pady=(6, 4))
        bairro_frame = ctk.CTkFrame(left, fg_color="transparent")
        bairro_frame.grid(row=6, column=0, sticky="ew", padx=13, pady=(0, 12))
        for c in range(5):
            bairro_frame.columnconfigure(c, weight=1, uniform="bairro")

        for idx, b in enumerate(BAIRROS_DOIS_IRMAOS):
            chip = ChipButton(
                bairro_frame, text=b, width=80,
                on_select=lambda t, s, bairro=b: self._selecionar_bairro(bairro, s)
            )
            chip.grid(row=idx // 5, column=idx % 5, padx=3, pady=3, sticky="ew")
            self._bairro_chips.append(chip)

        # ── Coluna Direita: Taxa de Tele e Resumo do Pedido ──
        right = ctk.CTkFrame(body, width=380, fg_color=COR_CINZA_BARRA)
        right.grid(row=0, column=1, sticky="nsew")
        right.pack_propagate(False)

        titulo_secao(right, "Taxa de entrega", "entrega").pack(anchor="w", padx=16, pady=(12, 4))

        # Container dinâmico dos botões de taxa rápida (carregados do DB)
        self._taxas_chips_frame = ctk.CTkFrame(right, fg_color="transparent")
        self._taxas_chips_frame.pack(fill="x", padx=13)
        for c in range(3):
            self._taxas_chips_frame.columnconfigure(c, weight=1, uniform="taxa")
        self._carregar_chips_taxas()

        # Campo personalizado de taxa
        taxa_custom_frame = ctk.CTkFrame(right, fg_color="transparent")
        taxa_custom_frame.pack(fill="x", padx=16, pady=(8, 4))
        ctk.CTkLabel(taxa_custom_frame, text="Outro valor  R$", font=ctk.CTkFont(size=13), text_color=COR_TEXTO_SUAVE).pack(side="left", padx=(0, 8))
        self._taxa_entry = ctk.CTkEntry(
            taxa_custom_frame, textvariable=self._taxa_var,
            width=110, height=36, font=ctk.CTkFont(size=15, weight="bold"), justify="right"
        )
        self._taxa_entry.pack(side="left")
        self._taxa_var.trace_add("write", self._on_taxa_change)

        # Feedback visual de taxa memorizada por endereço (Rua + Número)
        self._hist_taxa_lbl = ctk.CTkLabel(
            right, text="", font=ctk.CTkFont(size=12, weight="bold"), height=36,
            text_color=COR_AZUL_POINT, anchor="nw", justify="left", wraplength=345
        )
        self._hist_taxa_lbl.pack(fill="x", padx=16, pady=(2, 0))

        # ── Navegação (fixa embaixo) ──
        nav_frame = ctk.CTkFrame(right, fg_color="transparent")
        nav_frame.pack(side="bottom", fill="x", padx=16, pady=(8, 14))
        nav_frame.columnconfigure(1, weight=1)

        btn_voltar = ctk.CTkButton(
            nav_frame, text="Voltar", image=icone("voltar", 16), width=100, height=48,
            font=ctk.CTkFont(size=14, weight="bold"), corner_radius=10,
            fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR, command=self._on_back
        )
        btn_voltar.grid(row=0, column=0, padx=(0, 8))
        habilitar_feedback_clique(btn_voltar, cor_flash=COR_NEUTRO_HVR, debounce_ms=200)

        btn_avancar = ctk.CTkButton(
            nav_frame, text="Ir para pagamento", image=icone("avancar", 16), compound="right", height=48,
            font=ctk.CTkFont(size=15, weight="bold"), corner_radius=10,
            fg_color=COR_VERDE, hover_color=COR_VERDE_HVR, command=self._avancar
        )
        btn_avancar.grid(row=0, column=1, sticky="ew")
        habilitar_feedback_clique(btn_avancar, cor_flash=COR_VERDE_HVR, debounce_ms=250)

        # ── Resumo do Pedido ──
        resumo = ctk.CTkFrame(right, fg_color="transparent")
        resumo.pack(side="bottom", fill="x", padx=16)
        divisor(resumo).pack(fill="x", pady=(0, 8))
        linha, self._sub_lbl = linha_valor(resumo, "Subtotal")
        linha.pack(fill="x")
        linha, self._taxa_lbl = linha_valor(resumo, "Taxa de entrega")
        linha.pack(fill="x")
        linha, self._total_lbl = linha_valor(resumo, "Total", destaque=True)
        linha.pack(fill="x", pady=(6, 4))

    # ── Helpers e Grid de Ruas ────────────────────────────────────────────────

    def _campo(self, parent, coluna: int, peso: int, rotulo: str, var) -> ctk.CTkEntry:
        """Campo com rótulo em cima, lado a lado com os outros do mesmo quadro."""
        parent.columnconfigure(coluna, weight=peso)
        ctk.CTkLabel(
            parent, text=rotulo, font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE, height=20
        ).grid(row=0, column=coluna, sticky="w", padx=5)
        entry = ctk.CTkEntry(parent, textvariable=var, width=60, height=34, font=ctk.CTkFont(size=14))
        entry.grid(row=1, column=coluna, sticky="ew", padx=4)
        return entry

    def _renderizar_grid_ruas(self, ruas: list[str]):
        """Mostra as ruas na grade, com a rua escolhida em destaque."""
        rua_atual = self._rua_var.get().strip().lower()
        escolhida = next((r for r in ruas if r.lower() == rua_atual), None)
        self._grade_ruas.mostrar([(None, [{"chave": r, "titulo": r} for r in ruas])], selecionado=escolhida)

    def _carregar_ruas(self, force=False):
        """Carrega ruas do SQLite local e indexa com algoritmo dinâmico de siglas (em memória)."""
        if self._ruas_todas and not force:
            return

        try:
            ruas_db = listar_ruas(apenas_ativas=True)
            if ruas_db:
                self._ruas_todas = [r["nome"] for r in ruas_db]
                self._ruas_map = {r["nome"]: r for r in ruas_db}
            else:
                self._ruas_todas = list(RUAS_DOIS_IRMAOS)
                self._ruas_map = {}
        except Exception:
            self._ruas_todas = list(RUAS_DOIS_IRMAOS)
            self._ruas_map = {}

        self._ruas_indices = [
            (rua, _strip_accents(rua), gerar_acronimos_rua(rua))
            for rua in self._ruas_todas
        ]

    def _filtrar_grid_ruas(self, *_):
        """Filtro com debounce de 180ms para evitar engasgos da UI ao digitar."""
        if self._debounce_id:
            self.after_cancel(self._debounce_id)
        self._debounce_id = self.after(180, self._executar_filtro_ruas)

    def _executar_filtro_ruas(self):
        """
        Executa a busca inteligente de ruas combinando:
        1. Busca textual parcial (sem distinção de maiúsculas/minúsculas e sem acentos).
        2. Busca por siglas e acrônimos gerados automaticamente para cada via.
        3. Limite de renderização aos 30 resultados mais relevantes (performance CustomTkinter).
        """
        self._debounce_id = None
        self._consultar_e_aplicar_historico_endereco()
        filtro_raw = self._rua_var.get().strip()
        if not filtro_raw:
            self._renderizar_grid_ruas(self._ruas_todas[:30])
            return

        filtro_norm = _strip_accents(filtro_raw)

        scored_matches = []
        for rua, rua_norm, acronyms in self._ruas_indices:
            score = 0
            if filtro_norm in acronyms:
                score += 100
            words_norm = rua_norm.split()
            if any(w.startswith(filtro_norm) for w in words_norm):
                score += 50
            elif filtro_norm in rua_norm:
                score += 10

            if score > 0:
                scored_matches.append((score, rua))

        if scored_matches:
            scored_matches.sort(key=lambda x: (-x[0], x[1]))
            ruas_filtradas = [m[1] for m in scored_matches[:30]]
        else:
            ruas_filtradas = self._ruas_todas[:30]

        self._renderizar_grid_ruas(ruas_filtradas)

    def _selecionar_rua(self, rua: str):
        self._rua_var.set(rua)
        self._grade_ruas.selecionar(rua)

        # 1. Se o número já estiver preenchido, prioriza a busca no histórico exato (Rua + Número)
        num_atual = self._num_var.get().strip()
        if num_atual:
            self._consultar_e_aplicar_historico_endereco()
            return

        # 2. Só a rua não define a taxa (há ruas com dois valores): aqui só o bairro é sugerido
        self._consultar_e_aplicar_historico_endereco()
        rua_info = getattr(self, "_ruas_map", {}).get(rua)
        if rua_info:
            bairro_rua = rua_info.get("bairro")
            if bairro_rua and not self._bairro_sel.get():
                self._selecionar_bairro(bairro_rua)

    def _on_num_change_debounce(self, *_):
        """Debounce de 200ms para consulta automática de histórico de frete ao digitar número."""
        if hasattr(self, "_hist_debounce_id") and self._hist_debounce_id:
            self.after_cancel(self._hist_debounce_id)
        self._hist_debounce_id = self.after(200, self._consultar_e_aplicar_historico_endereco)

    def _consultar_e_aplicar_historico_endereco(self):
        """Consulta o banco de dados para recuperar o frete e bairro praticados anteriormente."""
        if self._hist_debounce_id:
            self.after_cancel(self._hist_debounce_id)
            self._hist_debounce_id = None
        rua = self._rua_var.get().strip()
        num = self._num_var.get().strip()

        if (rua, num) == self._endereco_consultado:
            return  # Mesmo endereço: não sobrescreve a taxa que o operador ajustou
        self._endereco_consultado = (rua, num)
        self._limpar_aviso()

        hist = None
        if rua and num:
            try:
                hist = obter_historico_endereco(rua, num)
            except Exception:
                pass

        if hist:
            taxa_hist = float(hist.get("taxa_frete") or 0.0)
            bairro_hist = hist.get("bairro")
            if bairro_hist and not self._bairro_sel.get():
                self._selecionar_bairro(bairro_hist)

            self._selecionar_taxa(taxa_hist)
            self._taxa_auto = True
            taxa_fmt = f"R$ {taxa_hist:.2f}".replace(".", ",")
            self._hist_taxa_lbl.configure(text=f"Última taxa deste endereço (nº {num}): {taxa_fmt}")
            return

        # Endereço mudou: a taxa trazida do endereço anterior não vale mais
        if self._taxa_auto:
            for chip in self._taxa_chips:
                chip.set_selected(False)
            self._taxa_var.set("0")
        self._hist_taxa_lbl.configure(
            text="Sem taxa anterior para esta rua e número. Informe a taxa." if rua and num else ""
        )

    def _selecionar_bairro(self, bairro: str, selecionado: bool = True):
        if selecionado:
            self._bairro_sel.set(bairro)
            for chip in self._bairro_chips:
                chip.set_selected(chip._text == bairro)
        else:
            if self._bairro_sel.get() == bairro:
                self._bairro_sel.set("")
            for chip in self._bairro_chips:
                if chip._text == bairro:
                    chip.set_selected(False)

    def _carregar_chips_taxas(self):
        taxas_db = listar_taxas(apenas_ativas=True)
        if not taxas_db:
            opcoes = [(0.0, "Grátis")] + [(t, f"R$ {int(t) if t == int(t) else t}") for t in TAXAS_RAPIDAS]
        else:
            opcoes = [(t["valor"], t["label"]) for t in taxas_db]

        if opcoes == self._taxas_exibidas:
            # Mesmas opções: só desmarca, como em uma tela recém-aberta
            for chip in self._taxa_chips:
                chip.set_selected(False)
            return
        self._taxas_exibidas = opcoes
        for chip in self._taxa_chips:
            chip.destroy()
        self._taxa_chips.clear()

        for idx, (val, label) in enumerate(opcoes):
            chip = ChipButton(
                self._taxas_chips_frame,
                text=label, width=80,
                on_select=lambda t, s, v=val: self._selecionar_taxa(v) if s else None
            )
            chip.grid(row=idx // 3, column=idx % 3, padx=3, pady=3, sticky="ew")
            self._taxa_chips.append(chip)

    def _selecionar_taxa(self, valor: float):
        for chip in self._taxa_chips:
            chip.set_selected(False)

        val_str = f"{valor:.2f}".replace(".", ",")
        for chip in self._taxa_chips:
            txt = chip._text.replace("R$ ", "").replace("Grátis", "0").strip()
            try:
                if abs(float(txt.replace(",", ".")) - valor) < 0.01:
                    chip.set_selected(True)
                    break
            except ValueError:
                if valor == 0 and "grátis" in chip._text.lower():
                    chip.set_selected(True)
                    break

        self._taxa_var.set(str(valor).replace(".", ","))
        self._atualizar_resumo()

    def _on_taxa_change(self, *_):
        self._taxa_auto = False
        self._limpar_aviso()
        self._atualizar_resumo()

    def _atualizar_resumo(self):
        sub = self._state.get("subtotal", 0)
        try:
            taxa_str = self._taxa_var.get().replace(",", ".").strip()
            taxa = float(taxa_str) if taxa_str else 0
        except ValueError:
            taxa = 0

        self._state["taxa_entrega"] = taxa
        total = sub + taxa
        self._state["total"] = total

        for lbl, valor in ((self._sub_lbl, sub), (self._taxa_lbl, taxa), (self._total_lbl, total)):
            lbl.configure(text=f"R$ {valor:.2f}".replace(".", ","))

    # ── Enter para avançar ────────────────────────────────────────────────────

    def focar(self):
        self._nome_entry.focus_set()

    def avancar_com_enter(self):
        """Avança se estiver tudo preenchido; se faltar algo, avisa e põe o cursor no campo."""
        self._consultar_e_aplicar_historico_endereco()
        self._atualizar_resumo()
        rua, num = self._rua_var.get().strip(), self._num_var.get().strip()
        taxa = self._state["taxa_entrega"]
        # Sem endereço nem taxa é venda de balcão: nada é obrigatório
        if any((rua, num, self._comp_var.get().strip(), self._ref_var.get().strip(), self._bairro_sel.get(), taxa)):
            if not rua:
                return self._avisar("Falta a rua da entrega.", self._entry_rua)
            if not num:
                return self._avisar("Falta o número do endereço.", self._num_entry)
            if taxa <= 0 and not any(chip.selected for chip in self._taxa_chips):
                return self._avisar("Informe a taxa de entrega ou marque Grátis.", self._taxa_entry)
        self._avancar()

    def _avisar(self, texto: str, campo):
        self._avisando = True
        self._hist_taxa_lbl.configure(text=texto, text_color=COR_DESTAQUE)
        campo.focus_set()
        campo.select_range(0, "end")

    def _limpar_aviso(self):
        if self._avisando:
            self._avisando = False
            self._hist_taxa_lbl.configure(text="", text_color=COR_AZUL_POINT)

    def _avancar(self):
        self._consultar_e_aplicar_historico_endereco()  # não espera o debounce do número
        self._state["cliente_nome"] = self._nome_var.get().strip()
        self._state["cliente_fone"] = self._fone_var.get().strip()
        self._state["rua"]          = self._rua_var.get().strip()
        self._state["numero"]       = self._num_var.get().strip()
        self._state["complemento"]  = self._comp_var.get().strip()
        self._state["bairro"]       = self._bairro_sel.get().strip()
        self._state["referencia"]   = self._ref_var.get().strip()
        self._atualizar_resumo()
        self._on_next()

    def limpar_campos(self):
        """Limpa todos os campos da tela de entrega para um novo pedido."""
        self._nome_var.set("")
        self._fone_var.set("")
        self._rua_var.set("")
        self._num_var.set("")
        self._comp_var.set("")
        self._ref_var.set("")
        self._bairro_sel.set("")
        self._taxa_var.set("0")
        self._endereco_consultado = None
        self._limpar_aviso()
        for chip in self._bairro_chips:
            chip.set_selected(False)
        for chip in self._taxa_chips:
            chip.set_selected(False)
        if hasattr(self, "_hist_taxa_lbl"):
            self._hist_taxa_lbl.configure(text="")
        self._renderizar_grid_ruas(self._ruas_todas[:30])

    def on_show(self):
        """Chamado quando a tela fica visível. Sincroniza campos com o estado atual."""
        if not self._ruas_todas:
            self._carregar_ruas()
        # Se for um novo pedido (sem dados de cliente nem endereço no state), limpa a tela
        if not self._state.get("cliente_nome") and not self._state.get("rua"):
            self.limpar_campos()
        else:
            # Sincroniza bairro com o estado atual
            b_atual = self._state.get("bairro", "").strip()
            self._bairro_sel.set(b_atual)
            for chip in self._bairro_chips:
                chip.set_selected(chip._text == b_atual if b_atual else False)

        marcada = next((chip._text for chip in self._taxa_chips if chip.selected), None)
        self._carregar_chips_taxas()
        for chip in self._taxa_chips:  # ao voltar do pagamento, a taxa escolhida continua marcada
            if chip._text == marcada:
                chip.set_selected(True)
        self._atualizar_resumo()

