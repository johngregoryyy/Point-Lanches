# ui/screen_kds.py - KDS (Kitchen Display System) - Painel da Cozinha / Chapeiro
# =============================================================================

from datetime import datetime
import customtkinter as ctk

from database.db import (
    listar_pedidos_kds, listar_pedidos_kds_finalizados,
    atualizar_status_preparo_pedido, get_pedido_com_itens,
    limpar_fila_kds
)
from printer.ticket_formatter import formatar_ticket
from printer.escpos_printer import imprimir_ticket
from ui.components.widgets import habilitar_feedback_clique
from config import (
    COR_PRIMARIA, COR_PRIMARIA_HVR, COR_VERDE, COR_VERDE_HVR,
    COR_VERMELHO, COR_VERMELHO_HVR, COR_CINZA_BARRA,
    COR_TEXTO_SUAVE, COR_AZUL_POINT, COR_TEXTO, COR_FUNDO,
    PRINTER_IP_DEFAULT
)


def _calcular_tempo_decorrido(criado_em: str) -> tuple[int, str]:
    """Retorna (minutos_decorridos, texto_formatado) a partir da data de criação."""
    if not criado_em:
        return 0, "0 min"
    try:
        s = str(criado_em).strip()
        if "T" in s:
            s = s.replace("T", " ")[:19]
        dt = datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S")
        delta = datetime.now() - dt
        total_segundos = max(0, int(delta.total_seconds()))
        minutos = total_segundos // 60
        segundos = total_segundos % 60
        if minutos < 60:
            return minutos, f"{minutos}m {segundos:02d}s"
        horas = minutos // 60
        min_resto = minutos % 60
        return minutos, f"{horas}h {min_resto:02d}m"
    except Exception:
        return 0, "—"


def gerar_mensagem_whatsapp(pedido: dict) -> str:
    """
    Gera mensagem personalizada para envio ao cliente via WhatsApp informando
    que o pedido está pronto ou saindo para entrega.
    """
    nome_cli = (pedido.get("cliente_nome") or "").strip()
    if not nome_cli:
        # Se o operador colocou o nome no campo complemento (ex: 'Henrique', 'Nathalia')
        comp = (pedido.get("endereco_comp") or "").strip()
        palavras_ignorar = ["apto", "ap", "casa", "fundos", "bloco", "km", "loja", "sala", "vizinho", "frente", "ao lado", "terreo"]
        if comp and len(comp.split()) <= 2 and not any(p in comp.lower() for p in palavras_ignorar):
            nome_cli = comp

    primeiro_nome = nome_cli.split()[0].title() if nome_cli else ""
    saudacao = f"Olá, *{primeiro_nome}*!" if primeiro_nome else "Olá!"

    num_ped = int(pedido.get("numero") or pedido.get("id") or 0)
    eh_tele = bool(pedido.get("endereco_rua"))

    itens = pedido.get("itens", [])
    linhas_itens = []
    for it in itens:
        qtd = it.get("quantidade", 1)
        nome = (it.get("nome") or "").strip()
        obs = (it.get("observacao") or "").strip()
        txt = f"• {qtd}x {nome}"
        if obs:
            txt += f" ({obs})"
        linhas_itens.append(txt)

    itens_str = "\n".join(linhas_itens) if linhas_itens else "• Itens do pedido"

    total = float(pedido.get("total") or 0.0)
    total_str = f"R$ {total:.2f}".replace(".", ",")
    forma_pgto = (pedido.get("forma_pgto") or "").strip() or "A combinar"
    troco = float(pedido.get("troco") or 0.0)

    pgto_str = forma_pgto
    if troco > 0:
        val_recebido = total + troco
        pgto_str += f" (Troco para R$ {val_recebido:.2f})".replace(".", ",")

    if eh_tele:
        rua = (pedido.get("endereco_rua") or "").strip()
        num = (pedido.get("endereco_num") or "").strip() or "S/N"
        bairro = (pedido.get("endereco_bairro") or "").strip()
        comp = (pedido.get("endereco_comp") or "").strip()

        end_str = f"{rua}, {num}"
        if bairro:
            end_str += f" - {bairro}"
        if comp:
            end_str += f" ({comp})"

        msg = (
            f"{saudacao} 🍔🛵\n\n"
            f"Seu pedido *#{num_ped:03d}* no *Point Lanches* acabou de ficar pronto e *já está saindo para entrega*!\n\n"
            f"📍 *Endereço de Entrega:*\n{end_str}\n\n"
            f"📋 *Seus Itens:*\n{itens_str}\n\n"
            f"💰 *Total:* {total_str} ({pgto_str})\n\n"
            f"Nosso entregador já está a caminho! Agradecemos a preferência e bom apetite! ❤️"
        )
    else:
        msg = (
            f"{saudacao} 🍔🎉\n\n"
            f"Seu pedido *#{num_ped:03d}* no *Point Lanches* já está *pronto no balcão* aguardando sua retirada!\n\n"
            f"📋 *Seus Itens:*\n{itens_str}\n\n"
            f"💰 *Total:* {total_str} ({pgto_str})\n\n"
            f"Pode vir retirar quentinho! Agradecemos a preferência e bom apetite! ❤️"
        )

    return msg


class ScreenKDS(ctk.CTkToplevel):
    """
    KDS (Kitchen Display System) - Painel em Tempo Real para Cozinha e Chapeiro.
    Recursos:
      - Aba 1 ("🔥 Em Produção"): Grade de comandas com semáforo de tempo,
        destaque de observações e bebidas. Finalização em 1 toque que remove o pedido da tela.
      - Aba 2 ("📋 Concluídos / Reabrir"): Histórico recente com botão para reabrir comanda
        de volta à chapa caso encerrada por engano.
      - Integração WhatsApp: Ao concluir o pedido, gera automaticamente a mensagem formatada,
        copia para a Área de Transferência (Clipboard do Windows) e emite aviso em banner.
      - Reimpressão direta de cupom térmico da cozinha.
      - Auto-refresh não-bloqueante a cada 5 segundos.
    """

    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)
        self.title("👨‍🍳  KDS – Painel da Cozinha e Chapeiro (Point Lanches)")

        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()

        mw = min(1280, sw - 20)
        mh = min(720, sh - 60)
        self.geometry(f"{mw}x{mh}")
        self.minsize(940, 520)
        self.grab_set()
        self.resizable(True, True)

        ctk.set_appearance_mode("Dark")

        # Centralizar na tela
        px = max(5, (sw - mw) // 2)
        py = max(5, (sh - mh) // 2)
        self.geometry(f"+{px}+{py}")

        self._aba_ativa = "producao"  # "producao" ou "finalizados"
        self._timer_refresh_id = None
        self._timer_banner_id = None
        self._ultima_msg_zap = ""

        self._build_ui()
        self._carregar_pedidos()
        self._iniciar_auto_refresh()

        self.protocol("WM_DELETE_WINDOW", self._ao_fechar)

    def _ao_fechar(self):
        if self._timer_refresh_id:
            try:
                self.after_cancel(self._timer_refresh_id)
            except Exception:
                pass
            self._timer_refresh_id = None
        if self._timer_banner_id:
            try:
                self.after_cancel(self._timer_banner_id)
            except Exception:
                pass
            self._timer_banner_id = None
        self.destroy()

    def _iniciar_auto_refresh(self):
        """Agenda atualização automática do painel a cada 5 segundos."""
        self._carregar_pedidos()
        self._timer_refresh_id = self.after(5000, self._iniciar_auto_refresh)

    def _build_ui(self):
        self.configure(fg_color="#0B0E14")

        # ── Header Superior ──
        topbar = ctk.CTkFrame(self, height=54, fg_color=COR_CINZA_BARRA, corner_radius=0)
        topbar.pack(fill="x", side="top")
        topbar.pack_propagate(False)

        # Logo / Título
        lbl_titulo = ctk.CTkLabel(
            topbar, text="👨‍🍳 KDS COZINHA & CHAPA",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#F8FAFC"
        )
        lbl_titulo.pack(side="left", padx=16)

        # Botões de Alternância de Abas (Produção vs Finalizados)
        self._tab_btn_producao = ctk.CTkButton(
            topbar, text="🔥 Em Produção (0)", width=165, height=34,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COR_AZUL_POINT, hover_color="#0369A1",
            command=lambda: self._trocar_aba("producao")
        )
        self._tab_btn_producao.pack(side="left", padx=(14, 4))
        habilitar_feedback_clique(self._tab_btn_producao, cor_flash="#38BDF8")

        self._tab_btn_finalizados = ctk.CTkButton(
            topbar, text="📋 Concluídos / Reabrir (0)", width=195, height=34,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="#1E2430", hover_color="#334155",
            command=lambda: self._trocar_aba("finalizados")
        )
        self._tab_btn_finalizados.pack(side="left", padx=4)
        habilitar_feedback_clique(self._tab_btn_finalizados, cor_flash="#334155")

        # Controles à direita
        btn_fechar = ctk.CTkButton(
            topbar, text="✕ Fechar", width=78, height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="#334155", hover_color="#475569",
            command=self._ao_fechar
        )
        btn_fechar.pack(side="right", padx=(4, 14))

        btn_limpar = ctk.CTkButton(
            topbar, text="🧹 Limpar Fila", width=105, height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COR_VERMELHO, hover_color=COR_VERMELHO_HVR,
            command=self._confirmar_limpar_fila
        )
        btn_limpar.pack(side="right", padx=4)
        habilitar_feedback_clique(btn_limpar, cor_flash="#B91C1C", debounce_ms=300)

        btn_atualizar = ctk.CTkButton(
            topbar, text="🔄 Atualizar", width=95, height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="#334155", hover_color="#475569",
            command=self._carregar_pedidos
        )
        btn_atualizar.pack(side="right", padx=4)
        habilitar_feedback_clique(btn_atualizar, cor_flash=COR_VERDE, debounce_ms=300)

        # ── Container do Banner WhatsApp (posicionado entre o topo e o scroll) ──
        self._banner_container = ctk.CTkFrame(self, fg_color="transparent")
        self._banner_container.pack(fill="x", padx=12, pady=0)

        # ── Banner de Notificação WhatsApp (Aviso de Cópia no Clipboard) ──
        self._banner_zap = ctk.CTkFrame(
            self._banner_container, height=44, fg_color="#064E3B",
            border_color=COR_VERDE, border_width=1, corner_radius=8
        )
        self._banner_zap.pack_propagate(False)

        self._lbl_banner_zap = ctk.CTkLabel(
            self._banner_zap,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#ECFDF5"
        )
        self._lbl_banner_zap.pack(side="left", padx=14)

        btn_fechar_banner = ctk.CTkButton(
            self._banner_zap, text="✕", width=28, height=26,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="transparent", hover_color="#047857",
            command=self._ocultar_banner_zap
        )
        btn_fechar_banner.pack(side="right", padx=10)

        self._btn_ver_msg = ctk.CTkButton(
            self._banner_zap, text="👁️ Ver Mensagem", width=115, height=26,
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color="#047857", hover_color="#059669",
            command=self._mostrar_modal_mensagem_copiada
        )
        self._btn_ver_msg.pack(side="right", padx=4)

        # ── Área Rolável Principal ──
        self._scroll_container = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self._scroll_container.pack(fill="both", expand=True, padx=12, pady=10)

        # Configurar 4 colunas expansíveis para o grid
        for col in range(4):
            self._scroll_container.columnconfigure(col, weight=1, uniform="kds_col")

    def _trocar_aba(self, nova_aba: str):
        """Alterna a visualização entre 'producao' e 'finalizados'."""
        self._aba_ativa = nova_aba
        if nova_aba == "producao":
            self._tab_btn_producao.configure(fg_color=COR_AZUL_POINT, hover_color="#0369A1")
            self._tab_btn_finalizados.configure(fg_color="#1E2430", hover_color="#334155")
        else:
            self._tab_btn_producao.configure(fg_color="#1E2430", hover_color="#334155")
            self._tab_btn_finalizados.configure(fg_color=COR_AZUL_POINT, hover_color="#0369A1")
        self._carregar_pedidos()

    def _mostrar_banner_zap(self, texto_aviso: str, msg_zap: str):
        """Exibe banner notificando que a mensagem foi copiada para o Clipboard."""
        self._ultima_msg_zap = msg_zap
        self._lbl_banner_zap.configure(text=texto_aviso)
        self._banner_zap.pack(fill="x", pady=(6, 0))

        if self._timer_banner_id:
            try:
                self.after_cancel(self._timer_banner_id)
            except Exception:
                pass
        # Oculta automaticamente após 12 segundos
        self._timer_banner_id = self.after(12000, self._ocultar_banner_zap)

    def _ocultar_banner_zap(self):
        """Oculta o banner de aviso do WhatsApp."""
        try:
            self._banner_zap.pack_forget()
        except Exception:
            pass

    def _mostrar_modal_mensagem_copiada(self):
        """Abre janela com o texto copiado para o WhatsApp para visualização."""
        if not self._ultima_msg_zap:
            return
        modal = ctk.CTkToplevel(self)
        modal.title("💬 Mensagem WhatsApp Pronta para Envio")
        modal.geometry("500x380")
        modal.resizable(False, False)
        modal.transient(self)
        try:
            modal.grab_set()
        except Exception:
            pass
        modal.configure(fg_color=COR_FUNDO)

        sw = modal.winfo_screenwidth()
        sh = modal.winfo_screenheight()
        modal.geometry(f"+{(sw-500)//2}+{(sh-380)//2}")

        ctk.CTkLabel(
            modal, text="📋 MENSAGEM COPIADA NO CLIPBOARD",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=COR_VERDE
        ).pack(pady=(16, 6), padx=16, anchor="w")

        ctk.CTkLabel(
            modal,
            text="O texto abaixo já está na sua Área de Transferência (Ctrl+V).\nBasta colar no chat do WhatsApp com o cliente:",
            font=ctk.CTkFont(size=11),
            text_color=COR_TEXTO_SUAVE,
            justify="left"
        ).pack(padx=16, pady=(0, 10), anchor="w")

        txt_box = ctk.CTkTextbox(modal, height=200, font=ctk.CTkFont(size=12))
        txt_box.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        txt_box.insert("1.0", self._ultima_msg_zap)
        txt_box.configure(state="disabled")

        btn_box = ctk.CTkFrame(modal, fg_color="transparent")
        btn_box.pack(fill="x", padx=16, pady=(0, 16))

        def _recopiar():
            try:
                self.clipboard_clear()
                self.clipboard_append(self._ultima_msg_zap)
                self.update()
            except Exception:
                pass
            modal.destroy()

        ctk.CTkButton(
            btn_box, text="Fechar", width=100, height=32,
            fg_color="#334155", hover_color="#475569",
            command=modal.destroy
        ).pack(side="left")

        btn_cop = ctk.CTkButton(
            btn_box, text="📋 Copiar Novamente", width=160, height=32,
            font=ctk.CTkFont(weight="bold"),
            fg_color=COR_VERDE, hover_color=COR_VERDE_HVR,
            command=_recopiar
        )
        btn_cop.pack(side="right")
        habilitar_feedback_clique(btn_cop, cor_flash="#059669")

    def _copiar_mensagem_zap_pedido(self, ped: dict, eh_conclusao: bool = False):
        """Gera e copia a mensagem para o Clipboard do Windows."""
        msg = gerar_mensagem_whatsapp(ped)
        try:
            self.clipboard_clear()
            self.clipboard_append(msg)
            self.update()
        except Exception as e:
            print(f"Erro ao acessar clipboard: {e}")

        num_ped = int(ped.get("numero") or ped.get("id") or 0)
        cli = (ped.get("cliente_nome") or "").strip()
        cli_txt = f" ({cli})" if cli else ""

        if eh_conclusao:
            aviso = f"✅ Pedido #{num_ped:03d}{cli_txt} concluído! 📋 Mensagem copiada! Cole no WhatsApp do cliente (Ctrl+V)."
        else:
            aviso = f"📋 Mensagem do Pedido #{num_ped:03d}{cli_txt} copiada! Cole no WhatsApp do cliente (Ctrl+V)."

        self._mostrar_banner_zap(aviso, msg)

    def _concluir_pedido(self, ped: dict):
        """
        Marca o pedido como entregue/finalizado, remove imediatamente da produção,
        copia a mensagem do WhatsApp para a Área de Transferência e notifica o operador.
        """
        pid = ped["id"]
        try:
            atualizar_status_preparo_pedido(pid, "entregue")
        except Exception as e:
            print(f"Erro ao concluir pedido no KDS: {e}")

        self._copiar_mensagem_zap_pedido(ped, eh_conclusao=True)
        self._carregar_pedidos()

    def _reabrir_pedido(self, ped: dict):
        """Reabre um pedido finalizado, retornando-o imediatamente para a fila da chapa."""
        pid = ped["id"]
        num_ped = int(ped.get("numero") or ped.get("id") or 0)
        try:
            atualizar_status_preparo_pedido(pid, "preparando")
            self._mostrar_banner_zap(
                f"↩️ Pedido #{num_ped:03d} reaberto e retornado para a fila da chapa!",
                gerar_mensagem_whatsapp(ped)
            )
        except Exception as e:
            print(f"Erro ao reabrir pedido no KDS: {e}")
        self._carregar_pedidos()

    def _carregar_pedidos(self):
        """Busca pedidos do banco e monta a tela conforme a aba selecionada."""
        # 1. Obter pedidos em produção e pedidos finalizados recentes
        try:
            pedidos_producao = listar_pedidos_kds(incluir_finalizados=False, limit=60)
        except Exception as e:
            print(f"Erro ao listar pedidos em produção no KDS: {e}")
            pedidos_producao = []

        try:
            pedidos_finalizados = listar_pedidos_kds_finalizados(limit=50)
        except Exception as e:
            print(f"Erro ao listar pedidos finalizados no KDS: {e}")
            pedidos_finalizados = []

        # Atualizar contadores das abas
        self._tab_btn_producao.configure(text=f"🔥 Em Produção ({len(pedidos_producao)})")
        self._tab_btn_finalizados.configure(text=f"📋 Concluídos / Reabrir ({len(pedidos_finalizados)})")

        # Limpar widgets atuais da rolagem
        for w in self._scroll_container.winfo_children():
            w.destroy()

        if self._aba_ativa == "producao":
            self._renderizar_aba_producao(pedidos_producao)
        else:
            self._renderizar_aba_finalizados(pedidos_finalizados)

    def _renderizar_aba_producao(self, pedidos: list):
        """Renderiza a grade de cards com os pedidos ativos em produção."""
        if not pedidos:
            empty_box = ctk.CTkFrame(self._scroll_container, fg_color="#141822", corner_radius=12)
            empty_box.grid(row=0, column=0, columnspan=4, pady=80, padx=40, sticky="ew")
            ctk.CTkLabel(
                empty_box,
                text="🎉 Nenhum pedido na fila de espera no momento!\nA cozinha está 100% em dia.",
                font=ctk.CTkFont(size=16, weight="bold"),
                text_color=COR_TEXTO_SUAVE
            ).pack(pady=36)
            return

        cols_count = 4
        for idx, ped in enumerate(pedidos):
            r = idx // cols_count
            c = idx % cols_count
            card = self._criar_card_pedido(self._scroll_container, ped)
            card.grid(row=r, column=c, padx=6, pady=6, sticky="nsew")

    def _renderizar_aba_finalizados(self, pedidos: list):
        """Renderiza a lista linear de pedidos finalizados com opção de reabrir."""
        if not pedidos:
            empty_box = ctk.CTkFrame(self._scroll_container, fg_color="#141822", corner_radius=12)
            empty_box.pack(fill="x", pady=80, padx=40)
            ctk.CTkLabel(
                empty_box,
                text="Nenhum pedido finalizado recentemente.\nOs pedidos que você concluir na chapa aparecerão aqui para eventual reabertura.",
                font=ctk.CTkFont(size=14, weight="bold"),
                text_color=COR_TEXTO_SUAVE, justify="center"
            ).pack(pady=36)
            return

        # Cabeçalho da Lista
        th = ctk.CTkFrame(self._scroll_container, fg_color="#181D28", height=32, corner_radius=6)
        th.pack(fill="x", padx=4, pady=(0, 6))
        th.columnconfigure(0, weight=1, minsize=110)  # Pedido & Hora
        th.columnconfigure(1, weight=2, minsize=180)  # Cliente & Tipo
        th.columnconfigure(2, weight=3, minsize=220)  # Itens
        th.columnconfigure(3, weight=1, minsize=110)  # Total
        th.columnconfigure(4, weight=0, minsize=260)  # Ações

        ctk.CTkLabel(th, text="Pedido & Hora", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).grid(row=0, column=0, padx=8, sticky="w")
        ctk.CTkLabel(th, text="Cliente / Destino", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).grid(row=0, column=1, padx=8, sticky="w")
        ctk.CTkLabel(th, text="Itens da Comanda", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).grid(row=0, column=2, padx=8, sticky="w")
        ctk.CTkLabel(th, text="Total R$", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).grid(row=0, column=3, padx=8, sticky="e")
        ctk.CTkLabel(th, text="Ações de Recuperação", font=ctk.CTkFont(size=11, weight="bold"), text_color=COR_TEXTO_SUAVE).grid(row=0, column=4, padx=8, sticky="e")

        for idx, ped in enumerate(pedidos):
            bg = "#1A1F2B" if idx % 2 == 0 else "#151922"
            row = ctk.CTkFrame(self._scroll_container, fg_color=bg, corner_radius=8, height=44)
            row.pack(fill="x", pady=2, padx=2)
            row.columnconfigure(0, weight=1, minsize=110)
            row.columnconfigure(1, weight=2, minsize=180)
            row.columnconfigure(2, weight=3, minsize=220)
            row.columnconfigure(3, weight=1, minsize=110)
            row.columnconfigure(4, weight=0, minsize=260)

            num_ped = int(ped.get("numero") or ped.get("id") or 0)
            dt_raw = str(ped.get("criado_em") or "")
            dt_fmt = f"{dt_raw[11:16]}" if len(dt_raw) >= 16 else dt_raw
            ctk.CTkLabel(
                row, text=f"#{num_ped:03d}  ⏱ {dt_fmt}",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color="#F8FAFC"
            ).grid(row=0, column=0, padx=8, sticky="w")

            eh_tele = bool(ped.get("endereco_rua"))
            cli = (ped.get("cliente_nome") or "").strip()
            if not cli:
                comp = (ped.get("endereco_comp") or "").strip()
                cli = comp if (comp and len(comp.split()) <= 2) else "Cliente"
            tipo_txt = f"🛵 Tele: {ped.get('endereco_rua')}" if eh_tele else "🏪 Balcão"
            if len(tipo_txt) > 28:
                tipo_txt = tipo_txt[:26] + ".."
            ctk.CTkLabel(
                row, text=f"{cli}\n{tipo_txt}",
                font=ctk.CTkFont(size=11),
                text_color=COR_TEXTO_SUAVE, justify="left"
            ).grid(row=0, column=1, padx=8, sticky="w")

            # Resumo dos Itens
            itens_txt = ped.get("itens_resumo") or ""
            if not itens_txt and ped.get("itens"):
                itens_txt = ", ".join(f"{it.get('quantidade')}x {it.get('nome')}" for it in ped.get("itens", []))
            if len(itens_txt) > 42:
                itens_txt = itens_txt[:40] + ".."
            ctk.CTkLabel(
                row, text=itens_txt,
                font=ctk.CTkFont(size=11),
                text_color="#E2E8F0"
            ).grid(row=0, column=2, padx=8, sticky="w")

            tot = float(ped.get("total") or 0.0)
            ctk.CTkLabel(
                row, text=f"R$ {tot:.2f}".replace(".", ","),
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=COR_TEXTO
            ).grid(row=0, column=3, padx=8, sticky="e")

            # Barra de botões de ação
            btn_box = ctk.CTkFrame(row, fg_color="transparent")
            btn_box.grid(row=0, column=4, padx=6, sticky="e")

            btn_reabrir = ctk.CTkButton(
                btn_box, text="↩️ Reabrir p/ Chapa", width=125, height=28,
                font=ctk.CTkFont(size=11, weight="bold"),
                fg_color=COR_AZUL_POINT, hover_color="#0369A1",
                command=lambda p=ped: self._reabrir_pedido(p)
            )
            btn_reabrir.pack(side="left", padx=2)
            habilitar_feedback_clique(btn_reabrir, cor_flash="#38BDF8")

            btn_zap = ctk.CTkButton(
                btn_box, text="💬 Copiar Zap", width=95, height=28,
                font=ctk.CTkFont(size=11, weight="bold"),
                fg_color=COR_VERDE, hover_color=COR_VERDE_HVR,
                command=lambda p=ped: self._copiar_mensagem_zap_pedido(p)
            )
            btn_zap.pack(side="left", padx=2)
            habilitar_feedback_clique(btn_zap, cor_flash="#059669")

            btn_reimp = ctk.CTkButton(
                btn_box, text="🖨", width=30, height=28,
                font=ctk.CTkFont(size=11),
                fg_color="#334155", hover_color="#475569",
                command=lambda pid=ped["id"]: self._reimprimir_comanda(pid)
            )
            btn_reimp.pack(side="left", padx=2)
            habilitar_feedback_clique(btn_reimp, cor_flash="#475569")

    def _criar_card_pedido(self, parent, ped: dict) -> ctk.CTkFrame:
        """Cria o cartão visual de um pedido específico para a tela de produção da cozinha."""
        st = (ped.get("status_preparo") or "pendente").lower()
        minutos, tempo_str = _calcular_tempo_decorrido(ped.get("criado_em"))

        # Determinar cor de alerta do tempo (sem tons de laranja)
        if minutos > 30:
            cor_borda = COR_VERMELHO
            cor_header = "#7F1D1D"
        elif minutos > 15:
            cor_borda = "#38BDF8"  # Azul claro de alerta
            cor_header = "#1E293B"
        else:
            cor_borda = COR_AZUL_POINT
            cor_header = "#0F172A"

        card = ctk.CTkFrame(
            parent,
            fg_color="#161B26",
            border_color=cor_borda,
            border_width=2,
            corner_radius=10
        )

        # ── Cabeçalho do Card ──
        header = ctk.CTkFrame(card, fg_color=cor_header, corner_radius=8, height=44)
        header.pack(fill="x", padx=3, pady=(3, 6))
        header.pack_propagate(False)

        num_ped = int(ped.get("numero") or ped.get("id") or 0)
        lbl_num = ctk.CTkLabel(
            header, text=f"#{num_ped:03d}",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color="#FFFFFF"
        )
        lbl_num.pack(side="left", padx=8)

        # Tipo de pedido (Balcão vs Tele)
        eh_tele = bool(ped.get("endereco_rua"))
        tipo_txt = "🛵 TELE" if eh_tele else "🏪 BALCÃO"
        cor_tipo = "#38BDF8" if eh_tele else "#A78BFA"
        lbl_tipo = ctk.CTkLabel(
            header, text=tipo_txt,
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=cor_tipo
        )
        lbl_tipo.pack(side="left", padx=4)

        # Cronômetro
        lbl_tempo = ctk.CTkLabel(
            header, text=f"⏱ {tempo_str}",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#F8FAFC"
        )
        lbl_tempo.pack(side="right", padx=8)

        # ── Informação do Cliente e Endereço ──
        nome_cli = (ped.get("cliente_nome") or "").strip()
        rua_cli = (ped.get("endereco_rua") or "").strip()
        if nome_cli or rua_cli:
            info_cli = nome_cli
            if rua_cli:
                info_cli = f"{nome_cli} • {rua_cli}" if nome_cli else rua_cli
            ctk.CTkLabel(
                card, text=info_cli,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=COR_TEXTO, anchor="w"
            ).pack(fill="x", padx=10, pady=(0, 4))

        # ── Lista de Itens do Pedido ──
        itens_box = ctk.CTkFrame(card, fg_color="#1E2430", corner_radius=6)
        itens_box.pack(fill="both", expand=True, padx=8, pady=4)

        itens = ped.get("itens", [])
        for it in itens:
            qtd = it.get("quantidade", 1)
            nome = it.get("nome", "")
            obs = (it.get("observacao") or "").strip()
            eh_bebida = it.get("eh_bebida", 0)

            item_line = ctk.CTkFrame(itens_box, fg_color="transparent")
            item_line.pack(fill="x", padx=6, pady=3)

            icone = "🥤" if eh_bebida else "🍔"
            txt_item = f"{qtd}x {icone} {nome}"
            cor_nome = "#93C5FD" if eh_bebida else "#FFFFFF"

            ctk.CTkLabel(
                item_line, text=txt_item,
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=cor_nome, anchor="w", justify="left"
            ).pack(fill="x", anchor="w")

            if obs:
                obs_lbl = ctk.CTkLabel(
                    item_line, text=f"   ↳ ⚠️ {obs}",
                    font=ctk.CTkFont(size=12, weight="bold"),
                    text_color="#FDE047", anchor="w", justify="left",
                    wraplength=230
                )
                obs_lbl.pack(fill="x", anchor="w")

        # ── Botões de Ação do Status de Preparo ──
        btn_frame = ctk.CTkFrame(card, fg_color="transparent")
        btn_frame.pack(fill="x", padx=8, pady=(6, 8))

        pid = ped["id"]

        if st == "pendente":
            btn_prep = ctk.CTkButton(
                btn_frame, text="🔥 Iniciar Preparo", height=34,
                font=ctk.CTkFont(size=12, weight="bold"),
                fg_color=COR_AZUL_POINT, hover_color="#0369A1",
                command=lambda p=pid: self._alterar_status(p, "preparando")
            )
            btn_prep.pack(fill="x", pady=2)
            habilitar_feedback_clique(btn_prep, cor_flash="#38BDF8")

        # Botão Concluir direto (muda status para 'entregue', copia Zap e tira da tela)
        btn_concluir = ctk.CTkButton(
            btn_frame, text="✅ Concluir / Saiu p/ Entrega", height=34,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COR_VERDE, hover_color=COR_VERDE_HVR,
            command=lambda p=ped: self._concluir_pedido(p)
        )
        btn_concluir.pack(fill="x", pady=2)
        habilitar_feedback_clique(btn_concluir, cor_flash="#059669")

        # Botão secundário de reimpressão de comanda
        btn_reimp = ctk.CTkButton(
            btn_frame, text="🖨 Reimp. Cupom Cozinha", height=24,
            font=ctk.CTkFont(size=10),
            fg_color="#334155", hover_color="#475569",
            command=lambda p=pid: self._reimprimir_comanda(p)
        )
        btn_reimp.pack(fill="x", pady=(3, 0))

        return card

    def _alterar_status(self, pedido_id: int, novo_status: str):
        """Atualiza o status de preparo do pedido no SQLite e nuvem Supabase."""
        try:
            atualizar_status_preparo_pedido(pedido_id, novo_status)
        except Exception as e:
            print(f"Erro ao atualizar status KDS: {e}")
        self._carregar_pedidos()

    def _reimprimir_comanda(self, pedido_id: int):
        """Reimprime a comanda na impressora térmica configurada."""
        try:
            pedido, itens = get_pedido_com_itens(pedido_id)
            if not pedido:
                return
            ticket_bytes = formatar_ticket(pedido, itens)
            imprimir_ticket(ticket_bytes)
        except Exception as e:
            print(f"Falha ao reimprimir no KDS: {e}")

    def _confirmar_limpar_fila(self):
        """Abre diálogo de confirmação antes de limpar a fila de produção da cozinha."""
        dialogo = ctk.CTkToplevel(self)
        dialogo.title("Confirmar Limpeza de Fila")
        dialogo.geometry("380x180")
        dialogo.resizable(False, False)
        dialogo.transient(self)
        dialogo.grab_set()

        sw = dialogo.winfo_screenwidth()
        sh = dialogo.winfo_screenheight()
        dialogo.geometry(f"+{(sw-380)//2}+{(sh-180)//2}")

        ctk.CTkLabel(
            dialogo, text="🧹 Limpar Fila da Cozinha?",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#F8FAFC"
        ).pack(pady=(20, 8))

        ctk.CTkLabel(
            dialogo,
            text="Todos os pedidos pendentes serão marcados\ncomo finalizados e poderão ser reabertos na aba Concluídos.",
            font=ctk.CTkFont(size=11),
            text_color=COR_TEXTO_SUAVE, justify="center"
        ).pack(pady=(0, 16))

        btn_box = ctk.CTkFrame(dialogo, fg_color="transparent")
        btn_box.pack(fill="x", padx=20)

        def _exec_limpar():
            dialogo.destroy()
            limpar_fila_kds()
            self._carregar_pedidos()

        ctk.CTkButton(
            btn_box, text="Cancelar", width=110, height=34,
            fg_color="#334155", hover_color="#475569",
            command=dialogo.destroy
        ).pack(side="left", padx=10)

        ctk.CTkButton(
            btn_box, text="Sim, Limpar", width=130, height=34,
            fg_color=COR_VERMELHO, hover_color=COR_VERMELHO_HVR,
            command=_exec_limpar
        ).pack(side="right", padx=10)
