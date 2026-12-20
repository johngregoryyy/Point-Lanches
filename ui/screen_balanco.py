# ui/screen_balanco.py - Tela de Balanço Geral e Fechamento Financeiro
# =============================================================================

from datetime import datetime
import customtkinter as ctk

from database.db import (
    calcular_balanco_mensal, ranking_produtos_vendidos,
    obter_estatisticas_pico, obter_total_despesas_por_periodo
)
from ui.screen_despesas import ScreenDespesas
from ui.components.grade import LinhaBarra
from ui.components.widgets import habilitar_feedback_clique
from ui.tema import icone, titulo_secao
from config import (
    COR_AZUL_POINT, COR_CINZA_BARRA, COR_CINZA_CARD, COR_DESTAQUE, COR_NEUTRO, COR_NEUTRO_HVR,
    COR_PRIMARIA, COR_PRIMARIA_HVR, COR_ROXO, COR_TEXTO, COR_TEXTO_FRACO, COR_TEXTO_SUAVE,
    COR_VERDE, COR_VERDE_TXT, COR_VERMELHO, COR_VERMELHO_HVR, COR_VERMELHO_TXT,
)


def _moeda(valor: float) -> str:
    """1234.5 -> 'R$ 1.234,50'."""
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


class ScreenBalanco(ctk.CTkToplevel):
    """
    Janela Toplevel isolada de Balanço Geral & Relatório Financeiro Mensal/Anual.
    Apresenta:
      - Filtro por Período: alternância instantânea entre Por Mês e Visão Anual
      - 8 cards: faturamento, pedidos, taxas, ticket médio, despesas, lucro bruto, lucro líquido e margem
      - Gráfico Visual de Barras com Proporção de Meios de Pagamento
      - Relatório completo de Vendas por Item do Cardápio (Ranking com busca e ordenação)
      - Ação de Copiar Resumo para a Área de Transferência
    """

    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)
        self.title("Balanço Geral & Fechamento Financeiro - Point Lanches")

        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()

        # Otimizado para resoluções 1366x768 e Full HD
        mw = min(1120, sw - 40)
        mh = min(640, sh - 80)
        self.geometry(f"{mw}x{mh}")
        self.minsize(880, 500)
        self.grab_set()
        self.resizable(True, True)

        ctk.set_appearance_mode("Dark")

        # Centralizar na tela
        px = max(10, (sw - mw) // 2)
        py = max(10, (sh - mh) // 2)
        self.geometry(f"+{px}+{py}")

        self._produtos_ranking_dados = []
        self._build_ui()

    def _build_ui(self):
        # ── 1. Topo: Título e Filtro de Período ──
        header = ctk.CTkFrame(self, height=56, fg_color=COR_CINZA_BARRA, corner_radius=0)
        header.pack(fill="x")
        header.pack_propagate(False)

        # Título
        ctk.CTkLabel(
            header,
            text="  Balanço geral", image=icone("grafico", 18, COR_AZUL_POINT), compound="left",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=COR_TEXTO
        ).pack(side="left", padx=16)

        # Seletor de Período
        filtro_box = ctk.CTkFrame(header, fg_color="transparent")
        filtro_box.pack(side="right", padx=16)

        # Seletor de Modo: Mensal vs Anual
        self._seg_periodo = ctk.CTkSegmentedButton(
            filtro_box, values=["Por Mês", "Visão Anual"],
            command=self._on_mudar_tipo_periodo,
            height=32, font=ctk.CTkFont(size=12, weight="bold"),
            selected_color=COR_PRIMARIA, selected_hover_color=COR_PRIMARIA_HVR
        )
        self._seg_periodo.set("Por Mês")
        self._seg_periodo.pack(side="left", padx=(0, 10))

        # Seletor de Mês
        self._lbl_mes = ctk.CTkLabel(
            filtro_box, text="Mês:",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COR_TEXTO_SUAVE
        )
        self._lbl_mes.pack(side="left", padx=(0, 4))

        now = datetime.now()
        meses_nomes = [
            "01 - Janeiro", "02 - Fevereiro", "03 - Março", "04 - Abril",
            "05 - Maio", "06 - Junho", "07 - Julho", "08 - Agosto",
            "09 - Setembro", "10 - Outubro", "11 - Novembro", "12 - Dezembro"
        ]
        self._mes_var = ctk.StringVar(value=meses_nomes[now.month - 1])
        self._ano_var = ctk.StringVar(value=str(now.year))

        self._opt_mes = ctk.CTkOptionMenu(
            filtro_box, variable=self._mes_var,
            values=meses_nomes, width=145, height=32,
            font=ctk.CTkFont(size=12),
            fg_color=COR_NEUTRO, button_color=COR_NEUTRO,
            command=lambda _: self._atualizar_balanco()
        )
        self._opt_mes.pack(side="left", padx=4)

        # Seletor de Ano
        ctk.CTkLabel(
            filtro_box, text="Ano:",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COR_TEXTO_SUAVE
        ).pack(side="left", padx=(8, 4))

        anos = [str(y) for y in range(now.year - 2, now.year + 4)]
        self._opt_ano = ctk.CTkOptionMenu(
            filtro_box, variable=self._ano_var,
            values=anos, width=90, height=32,
            font=ctk.CTkFont(size=12),
            fg_color=COR_NEUTRO, button_color=COR_NEUTRO,
            command=lambda _: self._atualizar_balanco()
        )
        self._opt_ano.pack(side="left", padx=4)

        btn_lancar_gasto = ctk.CTkButton(
            filtro_box, text="Despesas", image=icone("dinheiro", 15),
            width=110, height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR,
            corner_radius=6,
            command=self._abrir_tela_despesas
        )
        btn_lancar_gasto.pack(side="left", padx=(10, 4))
        habilitar_feedback_clique(btn_lancar_gasto, cor_flash=COR_VERMELHO_HVR)

        ctk.CTkButton(
            filtro_box, text="Atualizar", image=icone("atualizar", 15),
            width=95, height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COR_PRIMARIA, hover_color=COR_PRIMARIA_HVR,
            corner_radius=6,
            command=self._atualizar_balanco
        ).pack(side="left", padx=(4, 0))

        # ── 2. Container Central com Scroll ──
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        scroll.pack(fill="both", expand=True, padx=16, pady=10)
        scroll.columnconfigure(0, weight=1)

        # Subtítulo do Período Ativo
        self._lbl_periodo_ativo = ctk.CTkLabel(
            scroll, text="",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COR_AZUL_POINT, anchor="w"
        )
        self._lbl_periodo_ativo.pack(fill="x", pady=(0, 8), padx=2)

        # ── 3. Cards de Métricas: operação em cima, resultado embaixo ──
        cards = ctk.CTkFrame(scroll, fg_color="transparent")
        cards.pack(fill="x", pady=(0, 8))
        for c in range(4):
            cards.columnconfigure(c, weight=1, uniform="card")

        def _card(linha, coluna, titulo, cor):
            card = ctk.CTkFrame(cards, fg_color=COR_CINZA_BARRA, height=78)
            card.grid(row=linha, column=coluna, sticky="ew", padx=(0 if coluna == 0 else 5, 0 if coluna == 3 else 5), pady=(0, 10))
            card.pack_propagate(False)
            ctk.CTkLabel(card, text=titulo, font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE).pack(pady=(10, 0), padx=14, anchor="w")
            valor = ctk.CTkLabel(card, text="", font=ctk.CTkFont(size=22, weight="bold"), text_color=cor)
            valor.pack(padx=14, anchor="w")
            return valor

        self._lbl_fat_total = _card(0, 0, "Faturamento bruto", COR_VERDE_TXT)
        self._lbl_qtd_pedidos = _card(0, 1, "Pedidos realizados", COR_TEXTO)
        self._lbl_taxas_total = _card(0, 2, "Taxas de entrega", COR_TEXTO)
        self._lbl_ticket_medio = _card(0, 3, "Ticket médio", COR_TEXTO)
        self._lbl_total_despesas = _card(1, 0, "Despesas e NFs", COR_VERMELHO_TXT)
        self._lbl_lucro_bruto = _card(1, 1, "Lucro bruto", COR_TEXTO)
        self._lbl_lucro_liquido = _card(1, 2, "Lucro líquido", COR_VERDE_TXT)
        self._lbl_margem_lucro = _card(1, 3, "Margem de lucro", COR_VERDE_TXT)

        # ── 3C. Gráfico Visual de Distribuição de Despesas por Tipo ──
        desp_card = ctk.CTkFrame(scroll, fg_color=COR_CINZA_BARRA, corner_radius=10)
        desp_card.pack(fill="x", pady=(0, 12))
        desp_card.columnconfigure(0, weight=1)

        titulo_secao(desp_card, "Despesas por categoria", "dinheiro").pack(anchor="w", padx=16, pady=(12, 8))

        self._despesas_chart_container = ctk.CTkFrame(desp_card, fg_color="transparent")
        self._despesas_chart_container.pack(fill="x", padx=16, pady=(0, 14))

        # ── 4. Gráfico Visual Nativo de Meios de Pagamento ──
        chart_card = ctk.CTkFrame(scroll, fg_color=COR_CINZA_BARRA, corner_radius=10)
        chart_card.pack(fill="x", pady=(0, 12))
        chart_card.columnconfigure(0, weight=1)

        titulo_secao(chart_card, "Vendas por forma de pagamento", "cartao").pack(anchor="w", padx=16, pady=(12, 8))

        self._chart_container = ctk.CTkFrame(chart_card, fg_color="transparent")
        self._chart_container.pack(fill="x", padx=16, pady=(0, 14))

        # ── 5B. Gráfico Visual de Picos de Pedidos (Horários e Dias) ──
        picos_card = ctk.CTkFrame(scroll, fg_color=COR_CINZA_BARRA, corner_radius=10)
        picos_card.pack(fill="x", pady=(0, 12))
        picos_card.columnconfigure(0, weight=1)

        picos_top = ctk.CTkFrame(picos_card, fg_color="transparent")
        picos_top.pack(fill="x", padx=16, pady=(12, 6))

        titulo_secao(picos_top, "Horários e dias de maior movimento", "relogio").pack(side="left")

        # Seletor de visualização dos picos: Por Horário, Por Dia da Semana, Evolução
        self._seg_picos_tipo = ctk.CTkSegmentedButton(
            picos_top,
            values=["Por Horário do Dia", "Por Dia da Semana", "Evolução"],
            command=lambda _: self._renderizar_grafico_picos(),
            height=28, font=ctk.CTkFont(size=11, weight="bold"),
            selected_color=COR_PRIMARIA, selected_hover_color=COR_PRIMARIA_HVR
        )
        self._seg_picos_tipo.set("Por Horário do Dia")
        self._seg_picos_tipo.pack(side="right")

        # Banner de Destaque / Resumo do Pico (ex: Horário mais movimentado)
        self._picos_highlight_frame = ctk.CTkFrame(picos_card, fg_color=COR_CINZA_CARD, corner_radius=8, height=38)
        self._picos_highlight_frame.pack(fill="x", padx=16, pady=(2, 10))
        self._picos_highlight_frame.pack_propagate(False)

        self._lbl_picos_destaque = ctk.CTkLabel(
            self._picos_highlight_frame,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COR_DESTAQUE
        )
        self._lbl_picos_destaque.pack(side="left", padx=12, pady=6)

        # Container dos gráficos/barras
        self._picos_container = ctk.CTkFrame(picos_card, fg_color="transparent")
        self._picos_container.pack(fill="x", padx=16, pady=(0, 14))

        # ── 6. Relatório / Ranking Completo de Vendas por Item do Cardápio ──
        ranking_card = ctk.CTkFrame(scroll, fg_color=COR_CINZA_BARRA, corner_radius=10)
        ranking_card.pack(fill="x", pady=(0, 12))
        ranking_card.columnconfigure(0, weight=1)

        ranking_top = ctk.CTkFrame(ranking_card, fg_color="transparent")
        ranking_top.pack(fill="x", padx=16, pady=(12, 8))

        self._lbl_ranking_titulo = ctk.CTkLabel(
            ranking_top,
            text="", image=icone("lanche", 16, COR_TEXTO_SUAVE), compound="left",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COR_TEXTO_SUAVE
        )
        self._lbl_ranking_titulo.pack(side="left")

        # Busca rápida no ranking
        self._ranking_busca_var = ctk.StringVar()
        entry_busca = ctk.CTkEntry(
            ranking_top, width=220, height=32,
            textvariable=self._ranking_busca_var,
            font=ctk.CTkFont(size=12)
        )
        entry_busca.pack(side="right")
        ctk.CTkLabel(ranking_top, text="", image=icone("busca", 15, COR_TEXTO_SUAVE)).pack(side="right", padx=8)
        entry_busca.bind("<KeyRelease>", lambda _: self._filtrar_ranking_produtos())

        self._ranking_rows_frame = ctk.CTkFrame(ranking_card, fg_color="transparent")
        self._ranking_rows_frame.pack(fill="x", padx=12, pady=(0, 12))

        # ── 7. Barra de Ações Inferior ──
        actions_bar = ctk.CTkFrame(self, height=48, fg_color=COR_CINZA_BARRA, corner_radius=0)
        actions_bar.pack(fill="x", side="bottom")
        actions_bar.pack_propagate(False)

        ctk.CTkButton(
            actions_bar, text="Copiar resumo", image=icone("copiar", 15),
            width=210, height=34,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR,
            corner_radius=6,
            command=self._copiar_resumo
        ).pack(side="left", padx=16, pady=7)

        self._copy_feedback_lbl = ctk.CTkLabel(
            actions_bar, text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COR_VERDE_TXT
        )
        self._copy_feedback_lbl.pack(side="left", padx=8)

        ctk.CTkButton(
            actions_bar, text="Fechar",
            width=100, height=34,
            font=ctk.CTkFont(size=12),
            fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR,
            corner_radius=6,
            command=self.destroy
        ).pack(side="right", padx=16, pady=7)

        # Carga inicial dos dados
        self._atualizar_balanco()

    def _on_mudar_tipo_periodo(self, valor):
        if valor == "Visão Anual":
            self._opt_mes.configure(state="disabled")
            self._lbl_mes.configure(text_color=COR_TEXTO_FRACO)
        else:
            self._opt_mes.configure(state="normal")
            self._lbl_mes.configure(text_color=COR_TEXTO_SUAVE)
        self._atualizar_balanco()

    def _atualizar_balanco(self):
        is_anual = (self._seg_periodo.get() == "Visão Anual")
        ano_str = self._ano_var.get()
        try:
            ano = int(ano_str)
        except Exception:
            ano = datetime.now().year

        if is_anual:
            mes = None
            periodo_rotulo = f"Ano completo de {ano}"
            titulo_ranking = f"  Produtos mais vendidos em {ano}"
        else:
            mes_str = self._mes_var.get()
            try:
                mes = int(mes_str.split(" - ")[0])
            except Exception:
                mes = datetime.now().month
            periodo_rotulo = f"{mes_str.split(' - ')[-1]} de {ano}"
            titulo_ranking = f"  Produtos mais vendidos em {mes_str.split(' - ')[-1].lower()} de {ano}"

        self._lbl_periodo_ativo.configure(text=periodo_rotulo)
        self._lbl_ranking_titulo.configure(text=titulo_ranking)

        self._dados_atuais = calcular_balanco_mensal(mes=mes, ano=ano)
        dados = self._dados_atuais

        fat = dados["faturamento_total"]
        qtd = dados["total_pedidos"]
        tax = dados["total_taxas"]
        tm = dados["ticket_medio"]
        lucro = dados["lucro_bruto"]
        tot_desp = dados.get("total_despesas", 0.0)
        lucro_liq = dados.get("lucro_liquido", fat - tot_desp)
        margem = dados.get("margem_lucro", 0.0)

        fat_fmt = _moeda(fat)
        tax_fmt = _moeda(tax)
        tm_fmt = _moeda(tm)
        lucro_fmt = _moeda(lucro)
        desp_fmt = _moeda(tot_desp)
        lucro_liq_fmt = _moeda(lucro_liq)

        self._lbl_fat_total.configure(text=fat_fmt)
        self._lbl_qtd_pedidos.configure(text=f"{qtd} pedidos")
        self._lbl_taxas_total.configure(text=tax_fmt)
        self._lbl_ticket_medio.configure(text=tm_fmt)
        self._lbl_total_despesas.configure(text=desp_fmt)

        cor_lucro_liq = COR_VERDE_TXT if lucro_liq >= 0 else COR_VERMELHO_TXT
        self._lbl_lucro_liquido.configure(text=lucro_liq_fmt, text_color=cor_lucro_liq)
        self._lbl_margem_lucro.configure(text=f"{margem:.1f} %".replace(".", ","), text_color=cor_lucro_liq)

        self._lbl_lucro_bruto.configure(text=lucro_fmt)

        # ── Renderizar Gráfico Visual de Despesas por Categoria ──
        self._renderizar_grafico_despesas(mes=mes, ano=ano)

        # ── Renderizar Gráfico Visual de Barras ──
        for w in self._chart_container.winfo_children():
            w.destroy()

        cores = {
            "PIX": COR_VERDE, "Dinheiro": COR_PRIMARIA, "Cartão de Débito": COR_AZUL_POINT,
            "Cartão de Crédito": COR_ROXO, "Outros": COR_TEXTO_SUAVE,
        }
        for nome, cor in cores.items():
            item = dados["modalidades"].get(nome, {"total": 0.0, "qtd": 0})
            if nome == "Outros" and item["qtd"] == 0:
                continue
            prop = (item["total"] / fat) if fat > 0 else 0.0
            self._linha_barra(self._chart_container, nome, prop, cor, prop * 100, item["total"], f"{item['qtd']} ped.")

        # ── Carregar e Renderizar Picos de Pedidos (Horários e Dias) ──
        self._estatisticas_pico = obter_estatisticas_pico(mes=mes, ano=ano)
        self._renderizar_grafico_picos()

        # ── Carregar e Renderizar Ranking de Produtos Vendidos ──
        self._produtos_ranking_dados = ranking_produtos_vendidos(mes=mes, ano=ano)
        self._filtrar_ranking_produtos()

    def _abrir_tela_despesas(self):
        """Abre a tela modal de lançamento e auditoria de despesas operacionais."""
        win_despesas = ScreenDespesas(self, on_change=self._atualizar_balanco)
        win_despesas.focus()

    def _linha_barra(self, container, rotulo, prop, cor, parte, total, qtd, destaque=False):
        """Linha de gráfico: rótulo, barra, quantidade, participação e valor."""
        LinhaBarra(
            container, rotulo, prop, COR_DESTAQUE if destaque else cor, qtd, f"{parte:.1f} %".replace(".", ","), _moeda(total),
            cor_texto=COR_DESTAQUE if destaque else COR_TEXTO if prop > 0 else COR_TEXTO_SUAVE, negrito=destaque
        ).pack(fill="x")

    def _renderizar_grafico_despesas(self, mes: int = None, ano: int = None):
        """Renderiza a distribuição percentual e valores de despesas por categoria."""
        for w in self._despesas_chart_container.winfo_children():
            w.destroy()

        dados_desp = obter_total_despesas_por_periodo(mes=mes, ano=ano)
        total_desp = dados_desp.get("total_despesas", 0.0)
        categorias = dados_desp.get("categorias", {})

        if total_desp == 0:
            ctk.CTkLabel(
                self._despesas_chart_container,
                text="Nenhuma despesa ou custo operacional lançado neste período.",
                font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE
            ).pack(pady=12)
            return

        cores = {
            "moto_manutencao": COR_AZUL_POINT, "combustivel": COR_VERMELHO, "insumos_nf": COR_PRIMARIA,
            "fixo": COR_ROXO, "outros": COR_TEXTO_SUAVE,
        }
        for chave, item in categorias.items():
            if item["total"] or item["qtd"]:
                self._linha_barra(
                    self._despesas_chart_container, item["label"], item["total"] / total_desp,
                    cores.get(chave, COR_TEXTO_SUAVE), item.get("percentual", 0.0), item["total"], f"{item['qtd']} reg.")

    def _renderizar_grafico_picos(self):
        """Renderiza o gráfico de barras dos horários ou dias de maior pico de pedidos."""
        if not hasattr(self, "_estatisticas_pico") or not self._estatisticas_pico:
            return

        for w in self._picos_container.winfo_children():
            w.destroy()

        stats = self._estatisticas_pico
        modo = self._seg_picos_tipo.get()
        tot_ped = stats["tot_pedidos"]

        if tot_ped == 0:
            self._lbl_picos_destaque.configure(
                text="Nenhum pedido registrado no período selecionado.",
                text_color=COR_TEXTO_SUAVE
            )
            ctk.CTkLabel(
                self._picos_container,
                text="Sem dados para exibir gráficos de pico neste período.",
                font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE
            ).pack(pady=16)
            return

        pico = None
        if modo == "Por Horário do Dia":
            itens, cor, pico = stats["horas"], COR_PRIMARIA, stats.get("hora_pico")
            resumo = "Pedidos por faixa de horário."
            if pico and pico["qtd"] > 0:
                resumo = f"Horário de maior movimento: {pico['rotulo']}"
        elif modo == "Por Dia da Semana":
            itens, cor, pico = stats["dias_semana"], COR_AZUL_POINT, stats.get("dia_pico")
            resumo = "Pedidos por dia da semana."
            if pico and pico["qtd"] > 0:
                resumo = f"Dia mais movimentado: {pico['nome']}"
        else:
            itens, cor = stats["periodo"], COR_ROXO
            resumo = "Vendas dia a dia no mês." if stats.get("is_mensal", True) else "Vendas mês a mês no ano."
            if len(itens) > 12:
                itens = [it for it in itens if it["qtd"]]  # omite dias sem pedidos

        tem_pico = bool(pico and pico["qtd"] > 0)
        if tem_pico:
            resumo += f", com {pico['qtd']} pedidos ({pico['part']:.1f}%) e {_moeda(pico['total'])}"
        self._lbl_picos_destaque.configure(text=resumo, text_color=COR_DESTAQUE if tem_pico else COR_TEXTO_SUAVE)

        campo = "hora" if modo == "Por Horário do Dia" else "dia_idx"
        max_qtd = max((it["qtd"] for it in itens), default=1) or 1
        for it in itens:
            self._linha_barra(
                self._picos_container, it.get("rotulo") or it["nome"], it["qtd"] / max_qtd, cor, it["part"], it["total"],
                f"{it['qtd']} ped.", destaque=tem_pico and it["qtd"] > 0 and it[campo] == pico[campo])

    def _filtrar_ranking_produtos(self):
        """Filtra e renderiza as linhas da tabela de produtos vendidos."""
        for w in self._ranking_rows_frame.winfo_children():
            w.destroy()

        termo = self._ranking_busca_var.get().lower().strip()
        prods = self._produtos_ranking_dados
        if termo:
            prods = [p for p in prods if termo in p["produto_nome"].lower() or termo in p["categoria_nome"].lower()]

        if not prods:
            ctk.CTkLabel(
                self._ranking_rows_frame,
                text="Nenhum item vendido registrado no período selecionado." if not termo else f"Nenhum produto encontrado para '{termo}'.",
                font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE
            ).pack(pady=16)
            return

        fat_total = self._dados_atuais["faturamento_total"] or 1
        maior = max(p["total_valor"] for p in self._produtos_ranking_dados) or 1
        posicoes = {id(p): i for i, p in enumerate(self._produtos_ranking_dados, 1)}
        for p in prods:
            pos, valor = posicoes[id(p)], p["total_valor"]
            LinhaBarra(
                self._ranking_rows_frame, f"{pos}º  {p['produto_nome']}", valor / maior, COR_DESTAQUE if pos == 1 else COR_PRIMARIA,
                f"{p['total_qtd']} un.", f"{valor / fat_total * 100:.1f} %".replace(".", ","), _moeda(valor),
                negrito=pos <= 3, detalhe=p["categoria_nome"]
            ).pack(fill="x")

    def _copiar_resumo(self):
        """Copia os dados consolidados do período selecionado para o clipboard."""
        if not hasattr(self, "_dados_atuais"):
            return

        dados = self._dados_atuais
        is_anual = (self._seg_periodo.get() == "Visão Anual")
        ano = self._ano_var.get()
        periodo_desc = f"Ano Completo {ano}" if is_anual else f"{self._mes_var.get()} / {ano}"

        fat_fmt = _moeda(dados['faturamento_total'])
        tax_fmt = _moeda(dados['total_taxas'])
        tm_fmt = _moeda(dados['ticket_medio'])
        lucro_fmt = _moeda(dados['lucro_bruto'])
        desp_fmt = _moeda(dados.get('total_despesas', 0.0))
        lucro_liq_fmt = _moeda(dados.get('lucro_liquido', 0.0))
        margem_txt = f"{dados.get('margem_lucro', 0.0):.1f}%"

        linhas = [
            f"=== BALANÇO FINANCEIRO - POINT LANCHES ===",
            f"Período: {periodo_desc}",
            f"Faturamento Bruto: {fat_fmt}",
            f"Total de Despesas / NFs: {desp_fmt}",
            f"Lucro Líquido Real: {lucro_liq_fmt} (Margem: {margem_txt})",
            f"Pedidos Realizados: {dados['total_pedidos']}",
            f"Taxas de Tele-Entrega: {tax_fmt}",
            f"Ticket Médio: {tm_fmt}",
            f"Lucro Bruto: {lucro_fmt}",
            "",
            "--- FORMAS DE PAGAMENTO ---"
        ]

        for k in ["PIX", "Dinheiro", "Cartão de Débito", "Cartão de Crédito", "Outros"]:
            item = dados["modalidades"].get(k, {"total": 0.0, "qtd": 0})
            if item["qtd"] > 0:
                val = _moeda(item['total'])
                part = (item["total"] / dados["faturamento_total"] * 100) if dados["faturamento_total"] > 0 else 0.0
                linhas.append(f"• {k}: {val} ({item['qtd']} pedidos - {part:.1f}%)")

        if hasattr(self, "_estatisticas_pico") and self._estatisticas_pico:
            hp = self._estatisticas_pico.get("hora_pico")
            dp = self._estatisticas_pico.get("dia_pico")
            if (hp and hp["qtd"] > 0) or (dp and dp["qtd"] > 0):
                linhas.append("")
                linhas.append("--- PICOS DE MOVIMENTO ---")
                if hp and hp["qtd"] > 0:
                    linhas.append(f"• Horário de Maior Pico: {hp['rotulo']} ({hp['qtd']} pedidos - {hp['part']:.1f}%)")
                if dp and dp["qtd"] > 0:
                    linhas.append(f"• Dia Mais Movimentado: {dp['nome']} ({dp['qtd']} pedidos - {dp['part']:.1f}%)")

        if self._produtos_ranking_dados:
            linhas.append("")
            linhas.append("--- TOP 5 PRODUTOS MAIS VENDIDOS ---")
            for i, p in enumerate(self._produtos_ranking_dados[:5]):
                v_fmt = _moeda(p['total_valor'])
                linhas.append(f"{i+1}. {p['produto_nome']} ({p['categoria_nome']}): {p['total_qtd']} un. - {v_fmt}")

        texto_final = "\n".join(linhas)

        self.clipboard_clear()
        self.clipboard_append(texto_final)
        self.update()

        self._copy_feedback_lbl.configure(text="Resumo copiado para a Área de Transferência!")
        self.after(3000, lambda: self._copy_feedback_lbl.configure(text=""))
