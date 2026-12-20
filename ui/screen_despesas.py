# ui/screen_despesas.py - Módulo de Gestão de Despesas e Custos Operacionais
# =============================================================================

import os
from datetime import datetime
from tkinter import filedialog
import customtkinter as ctk

from database.db import (
    salvar_despesa, listar_despesas, excluir_despesa,
    obter_total_despesas_por_periodo, salvar_despesas_em_lote,
    reverter_importacao_lote, listar_lotes_importacao
)
from services.despesas_import_service import (
    gerar_modelo_despesas, parse_planilha_despesas
)
from ui.components.widgets import habilitar_feedback_clique
from ui.tema import icone
from config import (
    COR_AZUL_POINT, COR_CAMPO, COR_CINZA_BARRA, COR_CINZA_CARD, COR_DESTAQUE, COR_FUNDO,
    COR_LINHA_ALT, COR_NEUTRO, COR_NEUTRO_HVR, COR_PRIMARIA, COR_PRIMARIA_HVR, COR_TEXTO,
    COR_TEXTO_SUAVE, COR_VERDE, COR_VERDE_HVR, COR_VERDE_TXT, COR_VERMELHO, COR_VERMELHO_HVR,
    COR_VERMELHO_TXT,
)

CATEGORIAS_DESPESA = [
    ("Manutenção Moto / Entregador", "moto_manutencao"),
    ("Combustível", "combustivel"),
    ("NF de Insumos / Fornecedor", "insumos_nf"),
    ("Custos Fixos (Luz, Aluguel, etc.)", "fixo"),
    ("Outros Gastos Operacionais", "outros"),
]

MAPA_LABELS = {v: k for k, v in CATEGORIAS_DESPESA}


class ScreenDespesas(ctk.CTkToplevel):
    """
    Janela Toplevel dedicada para gestão, lançamento e auditoria de despesas operacionais.
    - Formulário rápido com validação monetária e preenchimento da data atual.
    - Tabela lateral com histórico do mês selecionado e exclusão rápida.
    - Totalizadores por categoria e resumo consolidado.
    """

    def __init__(self, parent, on_change=None, **kwargs):
        super().__init__(parent, **kwargs)
        self.title("Gestão de Despesas e Custos Operacionais - Point Lanches")
        self._on_change = on_change

        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()

        # Otimizado para resoluções 1366x768 e Full HD
        mw = min(1140, sw - 30)
        mh = min(620, sh - 75)
        self.geometry(f"{mw}x{mh}")
        self.minsize(980, 520)
        self.resizable(True, True)

        try:
            self.transient(parent)
        except Exception:
            pass

        ctk.set_appearance_mode("Dark")

        # Centralizar na tela
        px = max(10, (sw - mw) // 2)
        py = max(10, (sh - mh) // 2)
        self.geometry(f"+{px}+{py}")

        agora = datetime.now()
        self._mes_atual = agora.month
        self._ano_atual = agora.year

        self._build_ui()
        self._carregar_despesas()

        self.lift()
        self.focus_force()
        try:
            self.grab_set()
        except Exception:
            pass

    def _build_ui(self):
        self.configure(fg_color=COR_FUNDO)

        # ── Header Superior ──
        header = ctk.CTkFrame(self, height=48, fg_color=COR_CINZA_BARRA, corner_radius=0)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)

        ctk.CTkLabel(
            header, text="  Despesas", image=icone("dinheiro", 18, COR_AZUL_POINT), compound="left",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=COR_TEXTO
        ).pack(side="left", padx=16)

        # Seletor de Período no Header
        filtro_box = ctk.CTkFrame(header, fg_color="transparent")
        filtro_box.pack(side="left", padx=12)

        ctk.CTkLabel(filtro_box, text="Mês:", font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE).pack(side="left", padx=(0, 4))
        meses = [f"{m:02d}" for m in range(1, 13)]
        self._mes_opt = ctk.CTkOptionMenu(
            filtro_box, values=meses, width=64, height=30,
            command=self._ao_mudar_periodo
        )
        self._mes_opt.set(f"{self._mes_atual:02d}")
        self._mes_opt.pack(side="left", padx=2)

        ctk.CTkLabel(filtro_box, text="Ano:", font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE).pack(side="left", padx=(8, 4))
        anos = [str(y) for y in range(self._ano_atual - 2, self._ano_atual + 3)]
        self._ano_opt = ctk.CTkOptionMenu(
            filtro_box, values=anos, width=82, height=30,
            command=self._ao_mudar_periodo
        )
        self._ano_opt.set(str(self._ano_atual))
        self._ano_opt.pack(side="left", padx=2)

        # Botões de Ação em Lote (Excel/CSV) e Fechar
        btn_fechar = ctk.CTkButton(
            header, text="Fechar", width=76, height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR,
            command=self._fechar
        )
        btn_fechar.pack(side="right", padx=(4, 14))

        btn_reverter = ctk.CTkButton(
            header, text="Reverter lote", image=icone("desfazer", 15), width=120, height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COR_NEUTRO, hover_color=COR_VERMELHO_HVR,
            command=self._abrir_modal_reversao
        )
        btn_reverter.pack(side="right", padx=4)
        habilitar_feedback_clique(btn_reverter, cor_flash=COR_VERMELHO)

        btn_importar = ctk.CTkButton(
            header, text="Importar planilha", image=icone("grafico", 15), width=145, height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COR_PRIMARIA, hover_color=COR_PRIMARIA_HVR,
            command=self._importar_planilha
        )
        btn_importar.pack(side="right", padx=4)
        habilitar_feedback_clique(btn_importar, cor_flash=COR_PRIMARIA)

        btn_modelo = ctk.CTkButton(
            header, text="Baixar modelo", image=icone("baixar", 15), width=125, height=32,
            font=ctk.CTkFont(size=12),
            fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR,
            command=self._baixar_modelo
        )
        btn_modelo.pack(side="right", padx=4)
        habilitar_feedback_clique(btn_modelo, cor_flash=COR_NEUTRO_HVR)

        # ── Corpo Principal (Duas Colunas) ──
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=12, pady=10)
        body.columnconfigure(0, weight=0)  # Formulário lateral esquerdo fixo (380px)
        body.columnconfigure(1, weight=1)  # Listagem e Tabela expansível
        body.rowconfigure(0, weight=1)

        # ── Coluna 1: Formulário de Lançamento ──
        form_card = ctk.CTkFrame(body, width=380, fg_color=COR_CINZA_BARRA, corner_radius=10)
        form_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        form_card.pack_propagate(False)

        ctk.CTkLabel(
            form_card, text="Nova despesa",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COR_AZUL_POINT
        ).pack(anchor="w", padx=16, pady=(14, 10))

        # 1. Categoria
        ctk.CTkLabel(form_card, text="Categoria", font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE).pack(anchor="w", padx=16)
        labels_cat = [k for k, _ in CATEGORIAS_DESPESA]
        self._cat_opt = ctk.CTkOptionMenu(form_card, values=labels_cat, height=34, font=ctk.CTkFont(size=12))
        self._cat_opt.set(labels_cat[0])
        self._cat_opt.pack(fill="x", padx=16, pady=(2, 8))

        # 2. Descrição
        ctk.CTkLabel(form_card, text="Descrição", font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE).pack(anchor="w", padx=16)
        self._desc_entry = ctk.CTkEntry(
            form_card, height=34, font=ctk.CTkFont(size=13),
            placeholder_text="Ex: Troca de óleo CG 160, Compra Queijo..."
        )
        self._desc_entry.pack(fill="x", padx=16, pady=(2, 8))

        # 3. Número da NF / Recibo + Valor lado a lado
        row_nf_val = ctk.CTkFrame(form_card, fg_color="transparent")
        row_nf_val.pack(fill="x", padx=16, pady=(0, 8))
        row_nf_val.columnconfigure(0, weight=1)
        row_nf_val.columnconfigure(1, weight=1)

        # NF
        ctk.CTkLabel(row_nf_val, text="Nº da NF ou recibo (opcional)", font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE).grid(row=0, column=0, sticky="w", padx=(0, 4))
        self._nf_entry = ctk.CTkEntry(row_nf_val, height=34, font=ctk.CTkFont(size=13), placeholder_text="Ex: NF 4829")
        self._nf_entry.grid(row=1, column=0, sticky="ew", padx=(0, 4), pady=(2, 0))

        # Valor
        ctk.CTkLabel(row_nf_val, text="Valor (R$)", font=ctk.CTkFont(size=12, weight="bold"), text_color=COR_TEXTO).grid(row=0, column=1, sticky="w", padx=(4, 0))
        self._val_entry = ctk.CTkEntry(row_nf_val, height=34, font=ctk.CTkFont(size=13, weight="bold"), placeholder_text="0,00")
        self._val_entry.grid(row=1, column=1, sticky="ew", padx=(4, 0), pady=(2, 0))

        # 4. Data de Pagamento
        ctk.CTkLabel(form_card, text="Data de pagamento (AAAA-MM-DD)", font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE).pack(anchor="w", padx=16)
        self._data_entry = ctk.CTkEntry(form_card, height=34, font=ctk.CTkFont(size=13))
        self._data_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))
        self._data_entry.pack(fill="x", padx=16, pady=(2, 8))

        # 5. Observações adicionais
        ctk.CTkLabel(form_card, text="Observações", font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE).pack(anchor="w", padx=16)
        self._obs_entry = ctk.CTkEntry(form_card, height=34, font=ctk.CTkFont(size=12), placeholder_text="Ex: Pago no Pix, fornecedor Atacadão...")
        self._obs_entry.pack(fill="x", padx=16, pady=(2, 12))

        # Status / Feedback
        self._status_lbl = ctk.CTkLabel(form_card, text="", font=ctk.CTkFont(size=12), wraplength=340)
        self._status_lbl.pack(padx=16, pady=(0, 8))

        # Botão Salvar
        btn_salvar = ctk.CTkButton(
            form_card, text="Salvar despesa", image=icone("salvar", 15), height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COR_VERDE, hover_color=COR_VERDE_HVR,
            corner_radius=8, command=self._salvar_despesa
        )
        btn_salvar.pack(fill="x", padx=16, pady=(0, 6))
        habilitar_feedback_clique(btn_salvar, cor_flash=COR_VERDE_HVR)

        btn_limpar = ctk.CTkButton(
            form_card, text="Limpar campos", height=32,
            font=ctk.CTkFont(size=12),
            fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR,
            corner_radius=8, command=self._limpar_formulario
        )
        btn_limpar.pack(fill="x", padx=16)

        # ── Coluna 2: Listagem, Tabela e Totalizadores ──
        right_panel = ctk.CTkFrame(body, fg_color=COR_CINZA_BARRA, corner_radius=10)
        right_panel.grid(row=0, column=1, sticky="nsew")
        right_panel.columnconfigure(0, weight=1)
        right_panel.rowconfigure(2, weight=1)

        # Topo da Coluna Direita: Cards com Totais
        top_totais = ctk.CTkFrame(right_panel, fg_color="transparent")
        top_totais.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 8))
        top_totais.columnconfigure(0, weight=1)
        top_totais.columnconfigure(1, weight=1)

        # Card Total de Despesas do Mês
        c_tot = ctk.CTkFrame(top_totais, fg_color=COR_CINZA_CARD, corner_radius=8, height=64)
        c_tot.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        c_tot.pack_propagate(False)
        ctk.CTkLabel(c_tot, text="Total no período", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).pack(pady=(6, 2), padx=10, anchor="w")
        self._lbl_total_periodo = ctk.CTkLabel(c_tot, text="R$ 0,00", font=ctk.CTkFont(size=18, weight="bold"), text_color=COR_VERMELHO_TXT)
        self._lbl_total_periodo.pack(padx=10, anchor="w")

        # Card Qtd de Lançamentos
        c_qtd = ctk.CTkFrame(top_totais, fg_color=COR_CINZA_CARD, corner_radius=8, height=64)
        c_qtd.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        c_qtd.pack_propagate(False)
        ctk.CTkLabel(c_qtd, text="Lançamentos", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).pack(pady=(6, 2), padx=10, anchor="w")
        self._lbl_qtd_periodo = ctk.CTkLabel(c_qtd, text="0 despesas", font=ctk.CTkFont(size=18, weight="bold"), text_color=COR_AZUL_POINT)
        self._lbl_qtd_periodo.pack(padx=10, anchor="w")

        # Cabeçalho da Tabela
        th = ctk.CTkFrame(right_panel, fg_color=COR_CAMPO, height=32, corner_radius=6)
        th.grid(row=1, column=0, sticky="ew", padx=(12, 28), pady=(0, 4))
        th.columnconfigure(0, weight=1, uniform="col")   # Data
        th.columnconfigure(1, weight=2, uniform="col")  # Categoria
        th.columnconfigure(2, weight=3, uniform="col")  # Descrição / NF
        th.columnconfigure(3, weight=1, uniform="col")  # Valor
        th.columnconfigure(4, weight=0, minsize=40)   # Ação (excluir)

        ctk.CTkLabel(th, text="Data", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).grid(row=0, column=0, padx=8, sticky="w")
        ctk.CTkLabel(th, text="Categoria", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).grid(row=0, column=1, padx=8, sticky="w")
        ctk.CTkLabel(th, text="Descrição / Comprovante", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).grid(row=0, column=2, padx=8, sticky="w")
        ctk.CTkLabel(th, text="Valor (R$)", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).grid(row=0, column=3, padx=8, sticky="e")
        ctk.CTkLabel(th, text="", font=ctk.CTkFont(size=11), width=30).grid(row=0, column=4, padx=4)

        # Scroll da Tabela
        self._table_scroll = ctk.CTkScrollableFrame(right_panel, fg_color="transparent", corner_radius=0)
        self._table_scroll.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 10))

    def _ao_mudar_periodo(self, *_):
        try:
            self._mes_atual = int(self._mes_opt.get())
            self._ano_atual = int(self._ano_opt.get())
        except Exception:
            pass
        self._carregar_despesas()

    def _carregar_despesas(self):
        """Preenche a tabela com as despesas do mês e atualiza contadores."""
        for w in self._table_scroll.winfo_children():
            w.destroy()

        despesas = listar_despesas(mes=self._mes_atual, ano=self._ano_atual)
        totais = obter_total_despesas_por_periodo(mes=self._mes_atual, ano=self._ano_atual)

        val_tot = totais.get("total_despesas", 0.0)
        self._lbl_total_periodo.configure(text=f"R$ {val_tot:.2f}".replace(".", ","))
        self._lbl_qtd_periodo.configure(text=f"{len(despesas)} registro(s)")

        if not despesas:
            ctk.CTkLabel(
                self._table_scroll,
                text="Nenhuma despesa ou custo registrado neste período.",
                font=ctk.CTkFont(size=13),
                text_color=COR_TEXTO_SUAVE
            ).pack(pady=40)
            return

        for idx, d in enumerate(despesas):
            bg = COR_CINZA_CARD if idx % 2 == 0 else COR_LINHA_ALT
            row = ctk.CTkFrame(self._table_scroll, fg_color=bg, corner_radius=6, height=36)
            row.pack(fill="x", pady=2)
            row.columnconfigure(0, weight=1, uniform="col")
            row.columnconfigure(1, weight=2, uniform="col")
            row.columnconfigure(2, weight=3, uniform="col")
            row.columnconfigure(3, weight=1, uniform="col")
            row.columnconfigure(4, weight=0, minsize=40)

            # Data formatada (DD/MM)
            dt_raw = str(d.get("data_pagamento") or "")
            dt_fmt = f"{dt_raw[8:10]}/{dt_raw[5:7]}" if len(dt_raw) >= 10 else dt_raw
            ctk.CTkLabel(row, text=dt_fmt, font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE).grid(row=0, column=0, padx=8, sticky="w")

            # Categoria
            cat_label = MAPA_LABELS.get(d.get("tipo_categoria"), "Outros")
            ctk.CTkLabel(row, text=cat_label, font=ctk.CTkFont(size=12), text_color=COR_AZUL_POINT).grid(row=0, column=1, padx=8, sticky="w")

            # Descrição + NF
            desc = d.get("descricao") or ""
            nf = d.get("numero_nf") or ""
            txt_desc = f"{desc}  [NF: {nf}]" if nf else desc
            if d.get("importacao_lote_id"):
                txt_desc += "  [Planilha]"
            if len(txt_desc) > 36:
                txt_desc = txt_desc[:34] + ".."
            ctk.CTkLabel(row, text=txt_desc, font=ctk.CTkFont(size=12), text_color=COR_TEXTO).grid(row=0, column=2, padx=8, sticky="w")

            # Valor
            val = float(d.get("valor") or 0.0)
            ctk.CTkLabel(row, text=f"R$ {val:.2f}".replace(".", ","), font=ctk.CTkFont(size=12, weight="bold"), text_color=COR_VERMELHO_TXT).grid(row=0, column=3, padx=8, sticky="e")

            # Botão excluir
            btn_del = ctk.CTkButton(
                row, text="", image=icone("lixeira", 15, COR_TEXTO_SUAVE), width=28, height=26,
                font=ctk.CTkFont(size=11),
                fg_color="transparent", hover_color=COR_VERMELHO,
                command=lambda did=d["id"]: self._excluir_despesa(did)
            )
            btn_del.grid(row=0, column=4, padx=4)
            habilitar_feedback_clique(btn_del, cor_flash=COR_VERMELHO)

    def _salvar_despesa(self):
        desc = self._desc_entry.get().strip()
        val_raw = self._val_entry.get().strip().replace("R$", "").replace(" ", "").replace(".", "").replace(",", ".")
        data_pag = self._data_entry.get().strip()
        num_nf = self._nf_entry.get().strip()
        obs = self._obs_entry.get().strip()

        if not desc:
            self._status_lbl.configure(text="Preencha a descrição do gasto!", text_color=COR_VERMELHO_TXT)
            return

        try:
            valor = float(val_raw)
            if valor <= 0:
                raise ValueError()
        except Exception:
            self._status_lbl.configure(text="Informe um valor numérico válido maior que zero!", text_color=COR_VERMELHO_TXT)
            return

        if len(data_pag) < 10 or "-" not in data_pag:
            self._status_lbl.configure(text="Data inválida! Use o formato AAAA-MM-DD", text_color=COR_VERMELHO_TXT)
            return

        # Obter chave de categoria
        label_sel = self._cat_opt.get()
        cat_key = "outros"
        for lbl, k in CATEGORIAS_DESPESA:
            if lbl == label_sel:
                cat_key = k
                break

        try:
            salvar_despesa(
                tipo_categoria=cat_key,
                descricao=desc,
                valor=valor,
                data_pagamento=data_pag,
                numero_nf=num_nf,
                observacoes=obs
            )
            self._status_lbl.configure(text="Despesa cadastrada com sucesso!", text_color=COR_VERDE_TXT)
            self._limpar_formulario()
            self._carregar_despesas()
            if self._on_change:
                self._on_change()
        except Exception as e:
            self._status_lbl.configure(text=f"Erro ao salvar: {e}", text_color=COR_VERMELHO_TXT)

    def _excluir_despesa(self, did: int):
        try:
            excluir_despesa(did)
            self._status_lbl.configure(text="Despesa removida com sucesso!", text_color=COR_TEXTO_SUAVE)
            self._carregar_despesas()
            if self._on_change:
                self._on_change()
        except Exception as e:
            self._status_lbl.configure(text=f"Erro ao excluir: {e}", text_color=COR_VERMELHO_TXT)

    def _limpar_formulario(self):
        self._desc_entry.delete(0, "end")
        self._val_entry.delete(0, "end")
        self._nf_entry.delete(0, "end")
        self._obs_entry.delete(0, "end")
        self._data_entry.delete(0, "end")
        self._data_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))

    # ── Módulo de Importação em Lote e Reversão ────────────────────────────────

    def _baixar_modelo(self):
        """Abre diálogo para salvar planilha modelo (.xlsx ou .csv)."""
        caminho = filedialog.asksaveasfilename(
            parent=self,
            title="Salvar Planilha Modelo de Despesas",
            defaultextension=".xlsx",
            filetypes=[
                ("Planilha Excel (*.xlsx)", "*.xlsx"),
                ("Arquivo CSV (*.csv)", "*.csv")
            ],
            initialfile="modelo_importacao_despesas.xlsx"
        )
        if not caminho:
            return

        try:
            sucesso = gerar_modelo_despesas(caminho)
            if sucesso:
                self._status_lbl.configure(
                    text=f"Planilha modelo salva com sucesso:\n{os.path.basename(caminho)}",
                    text_color=COR_VERDE_TXT
                )
            else:
                self._status_lbl.configure(text="Falha ao salvar planilha modelo.", text_color=COR_VERMELHO_TXT)
        except Exception as e:
            self._status_lbl.configure(text=f"Erro ao gerar modelo: {e}", text_color=COR_VERMELHO_TXT)

    def _importar_planilha(self):
        """Abre diálogo para selecionar arquivo .xlsx ou .csv e executa o parse."""
        caminho = filedialog.askopenfilename(
            parent=self,
            title="Selecionar Planilha de Despesas (Excel ou CSV)",
            filetypes=[
                ("Planilhas Suportadas (*.xlsx, *.csv)", "*.xlsx *.csv"),
                ("Planilha Excel (*.xlsx)", "*.xlsx"),
                ("Arquivo CSV (*.csv)", "*.csv"),
                ("Todos os Arquivos", "*.*")
            ]
        )
        if not caminho:
            return

        try:
            despesas_validas, avisos, total_val = parse_planilha_despesas(caminho)
        except Exception as e:
            self._status_lbl.configure(text=f"Falha ao ler planilha: {e}", text_color=COR_VERMELHO_TXT)
            return

        if not despesas_validas:
            msg = "Nenhuma despesa válida encontrada para importação."
            if avisos:
                msg += "\n\nMotivo(s):\n" + "\n".join(avisos[:3])
            self._mostrar_aviso("Importação Não Realizada", msg)
            return

        self._exibir_confirmacao_importacao(caminho, despesas_validas, avisos, total_val)

    def _exibir_confirmacao_importacao(self, caminho, despesas, avisos, total_val):
        """Exibe modal elegante de confirmação antes de gravar no banco local e nuvem."""
        nome_arquivo = os.path.basename(caminho)
        modal = ctk.CTkToplevel(self)
        modal.title("Confirmar Importação de Despesas")
        modal.geometry("540x440")
        modal.resizable(False, False)
        modal.transient(self)
        try:
            modal.grab_set()
        except Exception:
            pass
        modal.configure(fg_color=COR_FUNDO)

        self.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() - 540) // 2
        y = self.winfo_y() + (self.winfo_height() - 440) // 2
        modal.geometry(f"+{max(10, x)}+{max(10, y)}")

        ctk.CTkLabel(
            modal, text="  Confirmar importação", image=icone("grafico", 18, COR_AZUL_POINT), compound="left",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=COR_AZUL_POINT
        ).pack(pady=(16, 6), padx=20, anchor="w")

        ctk.CTkLabel(
            modal,
            text=f"Deseja importar {len(despesas)} lançamento(s) do arquivo abaixo?\nEles serão gravados no banco SQLite local e sincronizados na nuvem.",
            font=ctk.CTkFont(size=12),
            text_color=COR_TEXTO,
            justify="left"
        ).pack(padx=20, pady=(0, 12), anchor="w")

        # Card de Resumo Estruturado
        resumo_card = ctk.CTkFrame(modal, fg_color=COR_CINZA_BARRA, corner_radius=8)
        resumo_card.pack(fill="x", padx=20, pady=(0, 10))

        row1 = ctk.CTkFrame(resumo_card, fg_color="transparent")
        row1.pack(fill="x", padx=12, pady=(10, 4))
        ctk.CTkLabel(row1, text="Arquivo:", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).pack(side="left")
        ctk.CTkLabel(row1, text=f" {nome_arquivo}", font=ctk.CTkFont(size=11), text_color=COR_TEXTO).pack(side="left")

        row2 = ctk.CTkFrame(resumo_card, fg_color="transparent")
        row2.pack(fill="x", padx=12, pady=4)
        ctk.CTkLabel(row2, text="Quantidade Válida:", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).pack(side="left")
        ctk.CTkLabel(row2, text=f" {len(despesas)} registro(s)", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_AZUL_POINT).pack(side="left")

        row3 = ctk.CTkFrame(resumo_card, fg_color="transparent")
        row3.pack(fill="x", padx=12, pady=(4, 10))
        ctk.CTkLabel(row3, text="Valor Total Somado:", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).pack(side="left")
        ctk.CTkLabel(row3, text=f" R$ {total_val:.2f}".replace(".", ","), font=ctk.CTkFont(size=13, weight="bold"), text_color=COR_VERMELHO_TXT).pack(side="left")

        # Exibição de Linhas Ignoradas / Avisos
        if avisos:
            ctk.CTkLabel(
                modal, text=f"  {len(avisos)} aviso(s) ou linha(s) ignorada(s):", image=icone("aviso", 18, COR_AZUL_POINT), compound="left",
                font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_DESTAQUE
            ).pack(padx=20, pady=(2, 2), anchor="w")

            aviso_scroll = ctk.CTkScrollableFrame(modal, height=85, fg_color=COR_CAMPO)
            aviso_scroll.pack(fill="x", padx=20, pady=(0, 8))
            for a in avisos:
                ctk.CTkLabel(
                    aviso_scroll, text=f"• {a}", font=ctk.CTkFont(size=10),
                    text_color=COR_TEXTO_SUAVE, justify="left", wraplength=460
                ).pack(anchor="w", pady=1)

        # Barra de Ações (Botões)
        btn_box = ctk.CTkFrame(modal, fg_color="transparent")
        btn_box.pack(fill="x", padx=20, pady=(10, 16), side="bottom")

        def _executar_importacao():
            try:
                modal.destroy()
            except Exception:
                pass
            try:
                qtde, lote_id = salvar_despesas_em_lote(despesas, nome_arquivo)
                self._status_lbl.configure(
                    text=f"{qtde} despesas importadas com sucesso! (Lote #{lote_id})",
                    text_color=COR_VERDE_TXT
                )
                self._carregar_despesas()
                if self._on_change:
                    self._on_change()
            except Exception as ex:
                self._status_lbl.configure(text=f"Falha ao gravar lote: {ex}", text_color=COR_VERMELHO_TXT)

        btn_cancel = ctk.CTkButton(
            btn_box, text="Cancelar", height=34, width=120,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR,
            command=modal.destroy
        )
        btn_cancel.pack(side="left")

        btn_ok = ctk.CTkButton(
            btn_box, text=f"Importar {len(despesas)} despesa(s)", height=34,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COR_VERDE, hover_color=COR_VERDE_HVR,
            command=_executar_importacao
        )
        btn_ok.pack(side="right", fill="x", expand=True, padx=(10, 0))
        habilitar_feedback_clique(btn_ok, cor_flash=COR_VERDE_HVR)

    def _abrir_modal_reversao(self):
        """Abre painel de histórico de lotes para exclusão e reversão completa."""
        modal = ctk.CTkToplevel(self)
        modal.title("Reverter Importação de Planilha / Exclusão em Lote")
        modal.geometry("720x460")
        modal.resizable(True, True)
        modal.transient(self)
        try:
            modal.grab_set()
        except Exception:
            pass
        modal.configure(fg_color=COR_FUNDO)

        self.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() - 720) // 2
        y = self.winfo_y() + (self.winfo_height() - 460) // 2
        modal.geometry(f"+{max(10, x)}+{max(10, y)}")

        top_bar = ctk.CTkFrame(modal, height=44, fg_color=COR_CINZA_BARRA, corner_radius=0)
        top_bar.pack(fill="x", side="top")
        top_bar.pack_propagate(False)

        ctk.CTkLabel(
            top_bar, text="  Planilhas importadas", image=icone("desfazer", 18, COR_AZUL_POINT), compound="left",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COR_TEXTO
        ).pack(side="left", padx=14)

        btn_fechar_mod = ctk.CTkButton(
            top_bar, text="Fechar", width=70, height=28,
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR,
            command=modal.destroy
        )
        btn_fechar_mod.pack(side="right", padx=12)

        ctk.CTkLabel(
            modal,
            text="Selecione um lote importado por engano para desvincular e apagar todas as despesas associadas.\nEssa ação recalcula automaticamente o balanço e remove os registros locais e remotos.",
            font=ctk.CTkFont(size=11),
            text_color=COR_TEXTO_SUAVE,
            justify="left"
        ).pack(padx=14, pady=(8, 6), anchor="w")

        # Cabeçalho da Lista
        header_lote = ctk.CTkFrame(modal, fg_color=COR_CAMPO, height=30, corner_radius=6)
        header_lote.pack(fill="x", padx=(14, 30), pady=(2, 4))
        header_lote.columnconfigure(0, weight=2, uniform="col")  # Lote / Data
        header_lote.columnconfigure(1, weight=3, uniform="col")  # Arquivo Origem
        header_lote.columnconfigure(2, weight=1, uniform="col")   # Qtd
        header_lote.columnconfigure(3, weight=1, uniform="col")  # Total R$
        header_lote.columnconfigure(4, weight=0, minsize=120)  # Ação

        ctk.CTkLabel(header_lote, text="Lote / Data", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).grid(row=0, column=0, padx=8, sticky="w")
        ctk.CTkLabel(header_lote, text="Arquivo de Origem", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).grid(row=0, column=1, padx=8, sticky="w")
        ctk.CTkLabel(header_lote, text="Qtd", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).grid(row=0, column=2, padx=8, sticky="w")
        ctk.CTkLabel(header_lote, text="Total R$", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).grid(row=0, column=3, padx=8, sticky="e")
        ctk.CTkLabel(header_lote, text="Ação", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).grid(row=0, column=4, padx=8, sticky="e")

        scroll_lotes = ctk.CTkScrollableFrame(modal, fg_color="transparent", corner_radius=0)
        scroll_lotes.pack(fill="both", expand=True, padx=14, pady=(0, 10))

        def _recarregar_lista():
            for w in scroll_lotes.winfo_children():
                w.destroy()

            lotes = listar_lotes_importacao()
            if not lotes:
                ctk.CTkLabel(
                    scroll_lotes,
                    text="Nenhum lote de importação ativo encontrado.\nTodas as despesas atuais foram lançadas manualmente ou já tiveram seus lotes revertidos.",
                    font=ctk.CTkFont(size=12),
                    text_color=COR_TEXTO_SUAVE,
                    justify="center"
                ).pack(pady=40)
                return

            for idx, lote in enumerate(lotes):
                bg = COR_CINZA_CARD if idx % 2 == 0 else COR_LINHA_ALT
                row = ctk.CTkFrame(scroll_lotes, fg_color=bg, corner_radius=6, height=38)
                row.pack(fill="x", pady=2)
                row.columnconfigure(0, weight=2, uniform="col")
                row.columnconfigure(1, weight=3, uniform="col")
                row.columnconfigure(2, weight=1, uniform="col")
                row.columnconfigure(3, weight=1, uniform="col")
                row.columnconfigure(4, weight=0, minsize=120)

                lid = lote.get("lote_id") or ""
                dt_imp = str(lote.get("data_importacao") or "")
                dt_fmt = f"{dt_imp[8:10]}/{dt_imp[5:7]} {dt_imp[11:16]}" if len(dt_imp) >= 16 else dt_imp
                ctk.CTkLabel(row, text=f"#{lid[:8]} ({dt_fmt})", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_AZUL_POINT).grid(row=0, column=0, padx=8, sticky="w")

                arq = lote.get("nome_arquivo") or "desconhecido"
                if len(arq) > 28:
                    arq = arq[:26] + ".."
                ctk.CTkLabel(row, text=arq, font=ctk.CTkFont(size=11), text_color=COR_TEXTO).grid(row=0, column=1, padx=8, sticky="w")

                qtd = lote.get("quantidade_itens", 0)
                ctk.CTkLabel(row, text=f"{qtd} itens", font=ctk.CTkFont(size=11), text_color=COR_TEXTO_SUAVE).grid(row=0, column=2, padx=8, sticky="w")

                tot = float(lote.get("valor_total") or 0.0)
                ctk.CTkLabel(row, text=f"R$ {tot:.2f}".replace(".", ","), font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_VERMELHO_TXT).grid(row=0, column=3, padx=8, sticky="e")

                btn_rev = ctk.CTkButton(
                    row, text="Reverter lote", image=icone("lixeira", 15), width=115, height=28,
                    font=ctk.CTkFont(size=11, weight="bold"),
                    fg_color=COR_VERMELHO, hover_color=COR_VERMELHO_HVR,
                    command=lambda l=lote: _confirmar_reversao(l)
                )
                btn_rev.grid(row=0, column=4, padx=6)
                habilitar_feedback_clique(btn_rev, cor_flash=COR_VERMELHO_HVR)

        def _confirmar_reversao(lote_alvo):
            lid = lote_alvo["lote_id"]
            arq = lote_alvo["nome_arquivo"]
            qtd = lote_alvo["quantidade_itens"]

            conf = ctk.CTkToplevel(modal)
            conf.title("Atenção: Reverter Lote")
            conf.geometry("480x230")
            conf.resizable(False, False)
            conf.transient(modal)
            try:
                conf.grab_set()
            except Exception:
                pass
            conf.configure(fg_color=COR_FUNDO)

            conf_x = modal.winfo_x() + (modal.winfo_width() - 480) // 2
            conf_y = modal.winfo_y() + (modal.winfo_height() - 230) // 2
            conf.geometry(f"+{max(10, conf_x)}+{max(10, conf_y)}")

            ctk.CTkLabel(
                conf, text="  Excluir todas as despesas deste lote?", image=icone("aviso", 18, COR_AZUL_POINT), compound="left",
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=COR_VERMELHO_TXT
            ).pack(pady=(16, 8), padx=16)

            ctk.CTkLabel(
                conf,
                text=f"Tem certeza que deseja apagar todos os {qtd} lançamentos originados do arquivo '{arq}'?\n\nIsso recalculará o balanço e excluirá os registros definitivamente.",
                font=ctk.CTkFont(size=11),
                text_color=COR_TEXTO,
                justify="center",
                wraplength=440
            ).pack(padx=16, pady=(0, 14))

            btn_box_conf = ctk.CTkFrame(conf, fg_color="transparent")
            btn_box_conf.pack(fill="x", padx=20, side="bottom", pady=14)

            def _executar():
                try:
                    conf.destroy()
                except Exception:
                    pass
                expurgados = reverter_importacao_lote(lid)
                self._carregar_despesas()
                if self._on_change:
                    self._on_change()
                self._status_lbl.configure(
                    text=f"Lote #{lid[:8]} revertido com sucesso! ({expurgados} registros apagados)",
                    text_color=COR_TEXTO_SUAVE
                )
                _recarregar_lista()

            ctk.CTkButton(
                btn_box_conf, text="Cancelar", width=110, height=32,
                fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR,
                font=ctk.CTkFont(size=12),
                command=conf.destroy
            ).pack(side="left")

            btn_sim = ctk.CTkButton(
                btn_box_conf, text="Sim, Apagar Lote", image=icone("lixeira", 15), width=160, height=32,
                fg_color=COR_VERMELHO, hover_color=COR_VERMELHO_HVR,
                font=ctk.CTkFont(size=12, weight="bold"),
                command=_executar
            )
            btn_sim.pack(side="right")
            habilitar_feedback_clique(btn_sim, cor_flash=COR_VERMELHO_HVR)

        _recarregar_lista()

    def _mostrar_aviso(self, titulo: str, mensagem: str):
        """Exibe pop-up de aviso simples."""
        aviso = ctk.CTkToplevel(self)
        aviso.title(titulo)
        aviso.geometry("420x200")
        aviso.resizable(False, False)
        aviso.transient(self)
        try:
            aviso.grab_set()
        except Exception:
            pass
        aviso.configure(fg_color=COR_FUNDO)

        ctk.CTkLabel(
            aviso, text=f"  {titulo}", image=icone("aviso", 18, COR_DESTAQUE), compound="left",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COR_DESTAQUE
        ).pack(pady=(16, 8), padx=16)

        ctk.CTkLabel(
            aviso, text=mensagem,
            font=ctk.CTkFont(size=11),
            text_color=COR_TEXTO,
            justify="center",
            wraplength=380
        ).pack(padx=16, pady=(0, 14), expand=True)

        ctk.CTkButton(
            aviso, text="OK", width=100, height=32,
            fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR,
            command=aviso.destroy
        ).pack(pady=(0, 14))

    def _fechar(self):
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()
