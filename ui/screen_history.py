# ui/screen_history.py - Histórico de Pedidos e Reimpressão
# =============================================================================

import textwrap

import customtkinter as ctk
from database.db import listar_pedidos, get_pedido_com_itens, excluir_pedido
from printer.ticket_formatter import formatar_ticket, pedido_do_banco_para_ticket
from printer.escpos_printer import imprimir_ticket, show_printer_error_popup
from ui.components.widgets import habilitar_feedback_clique
from ui.components.grade import GradeCartoes
from ui.tema import icone, titulo_secao
from config import (
    COR_AZUL_POINT, COR_CAMPO, COR_CINZA_BARRA, COR_NEUTRO, COR_NEUTRO_HVR, COR_TEXTO,
    COR_TEXTO_SUAVE, COR_VERDE, COR_VERDE_HVR, COR_VERMELHO, COR_VERMELHO_HVR, COR_VERMELHO_TXT,
)


def _formatar_data_hora(criado_em: str) -> str:
    """Converte 'YYYY-MM-DD HH:MM:SS' para 'DD/MM HH:MM'."""
    s = str(criado_em or "").strip()
    if len(s) >= 16 and "-" in s[:5]:
        try:
            partes = s.split(" ")
            data_parts = partes[0].split("-")
            dia = data_parts[2]
            mes = data_parts[1]
            hora_min = partes[1][:5]
            return f"{dia}/{mes} {hora_min}"
        except Exception:
            return s[:16]
    return s[:16] if s else "—"


class ScreenHistory(ctk.CTkToplevel):
    """
    Janela modal para consulta de pedidos anteriores e reimpressão térmica.
    """

    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)
        self.title("Histórico de Pedidos Realizados")

        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()

        # Adaptado para 1366x768 (altura máxima ~570px com margem para a barra de tarefas)
        mw = min(1020, sw - 30)
        mh = min(570, sh - 90)
        self.geometry(f"{mw}x{mh}")
        self.minsize(840, 480)
        self.grab_set()
        self.resizable(True, True)

        ctk.set_appearance_mode("Dark")

        # Centralizar na tela
        px = max(10, (sw - mw) // 2)
        py = max(10, (sh - mh) // 2)
        self.geometry(f"+{px}+{py}")

        self._pedido_selecionado = None
        self._itens_selecionados = []

        self._build_ui()
        self._carregar_pedidos()

    def _build_ui(self):
        # Topbar
        top = ctk.CTkFrame(self, height=48, fg_color=COR_CINZA_BARRA, corner_radius=0)
        top.pack(fill="x")
        top.pack_propagate(False)

        ctk.CTkLabel(
            top, text="  Histórico de pedidos", image=icone("historico", 18, COR_AZUL_POINT), compound="left",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COR_TEXTO
        ).pack(side="left", padx=16)

        def _on_atualizar_click():
            self._btn_atualizar.configure(state="disabled", text="Atualizando...")
            import threading

            def _bg_sync():
                ok = False
                try:
                    from services.supabase_sync import sincronizar_pedidos_com_supabase
                    ok = sincronizar_pedidos_com_supabase(timeout=5)
                finally:
                    try:
                        self.after(0, lambda: _terminar(ok))
                    except Exception:
                        pass  # O app foi fechado

            threading.Thread(target=_bg_sync, daemon=True).start()

        def _terminar(ok):
            if not self.winfo_exists():
                return  # A janela foi fechada antes de a nuvem responder
            self._carregar_pedidos()
            self._btn_atualizar.configure(state="normal", text="Atualizar lista" if ok else "Não sincronizou")
            if not ok:
                self.after(4000, lambda: self._btn_atualizar.configure(text="Atualizar lista") if self.winfo_exists() else None)

        self._btn_atualizar = ctk.CTkButton(
            top, text="Atualizar lista", image=icone("atualizar", 15), width=140, height=34,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR,
            corner_radius=8,
            command=_on_atualizar_click
        )
        self._btn_atualizar.pack(side="right", padx=16)

        # Corpo dividido em Lista (esquerda) e Detalhes/Extrato (direita)
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=14, pady=12)
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        # ── Coluna Esquerda: Lista de Pedidos ──
        left = ctk.CTkFrame(body, fg_color=COR_CINZA_BARRA, corner_radius=10)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.columnconfigure(0, weight=1)

        left.rowconfigure(0, weight=1)
        self._grade = GradeCartoes(
            left, ao_clicar=lambda item: self._selecionar_pedido(item["chave"]), colunas=1, altura=54, espaco=6,
            tam_titulo=14, tam_sub=12, cor_sub=COR_TEXTO_SUAVE, cor_fundo=COR_CINZA_BARRA,
            texto_vazio="Nenhum pedido registrado ainda.")
        self._grade.grid(row=0, column=0, sticky="nsew", padx=(12, 4), pady=12)

        # ── Coluna Direita: Detalhes e Reimpressão ──
        right = ctk.CTkFrame(body, fg_color=COR_CINZA_BARRA, corner_radius=10)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)

        titulo_secao(right, "Extrato do pedido", "pedido").grid(row=0, column=0, sticky="w", padx=14, pady=(12, 6))

        self._detalhe_text = ctk.CTkTextbox(
            right, font=ctk.CTkFont(family="Consolas", size=13),
            wrap="none", corner_radius=8, fg_color=COR_CAMPO
        )
        self._detalhe_text.grid(row=1, column=0, sticky="nsew", padx=14, pady=4)
        self._detalhe_text.configure(state="disabled")

        # Barra inferior com botões de ação (Excluir e Reimpressão)
        bot_right = ctk.CTkFrame(right, fg_color="transparent")
        bot_right.grid(row=2, column=0, sticky="ew", padx=14, pady=10)
        bot_right.columnconfigure(0, weight=1)
        bot_right.columnconfigure(1, weight=2)

        self._btn_excluir = ctk.CTkButton(
            bot_right, text="Excluir", image=icone("lixeira", 16),
            height=46, font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COR_NEUTRO, hover_color=COR_VERMELHO,
            corner_radius=10,
            state="disabled",
            command=self._confirmar_exclusao
        )
        self._btn_excluir.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        habilitar_feedback_clique(self._btn_excluir, cor_flash=COR_NEUTRO_HVR, debounce_ms=250)

        self._btn_reimprimir = ctk.CTkButton(
            bot_right, text="Reimprimir", image=icone("impressora", 17),
            height=46, font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COR_VERDE, hover_color=COR_VERDE_HVR,
            corner_radius=10,
            state="disabled",
            command=self._reimprimir_pedido
        )
        self._btn_reimprimir.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        habilitar_feedback_clique(self._btn_reimprimir, cor_flash=COR_VERDE_HVR, debounce_ms=300)

    def _carregar_pedidos(self):
        pedidos = listar_pedidos(limit=100)
        if not pedidos:
            self._grade.mostrar([])
            self._detalhe_text.configure(state="normal")
            self._detalhe_text.delete("1.0", "end")
            self._detalhe_text.configure(state="disabled")
            self._btn_excluir.configure(state="disabled")
            self._btn_reimprimir.configure(state="disabled")
            return

        itens = []
        for ped in pedidos:
            numero = ped.get("numero") or ped["id"]
            cliente = (ped.get("cliente_nome") or "").strip() or "Balcão / Tele"
            data = _formatar_data_hora(ped.get("criado_em", ""))
            itens.append({
                "chave": ped["id"], "titulo": f"#{numero:03d}  {cliente}",
                "sub": f"{data}  ·  {ped.get('forma_pgto') or 'Pagamento não definido'}",
                "direita": f"R$ {ped.get('total', 0):.2f}".replace(".", ","),
            })
        self._grade.mostrar([(None, itens)])

        # Selecionar o primeiro da lista automaticamente
        self._selecionar_pedido(pedidos[0]["id"])

    def _selecionar_pedido(self, pedido_id: int):
        pedido, itens = get_pedido_com_itens(pedido_id)
        if not pedido:
            return

        self._pedido_selecionado = pedido
        self._itens_selecionados = itens
        self._btn_excluir.configure(state="normal")
        self._btn_reimprimir.configure(state="normal")

        self._grade.selecionar(pedido_id)

        # Montar texto legível no extrato
        num = pedido.get("numero") or pedido.get("id")
        larg = 40

        def valor(rotulo, v):
            return f"{rotulo:<{larg - 12}}{f'R$ {v:.2f}'.replace('.', ','):>12}"

        linhas = [f"PEDIDO #{num:03d}   {_formatar_data_hora(pedido.get('criado_em'))}", "─" * larg]
        linhas.append(f"Cliente:  {pedido.get('cliente_nome') or 'Não informado'}")
        linhas.append(f"Telefone: {pedido.get('cliente_fone') or '—'}")

        end_completo = pedido.get("endereco_rua") or ""
        if pedido.get("endereco_num"):
            end_completo += f", {pedido['endereco_num']}"
        if pedido.get("endereco_comp"):
            end_completo += f" - {pedido['endereco_comp']}"
        if end_completo.strip():
            linhas.append(f"Endereço: {end_completo}")
        if pedido.get("endereco_bairro"):
            linhas.append(f"Bairro:   {pedido['endereco_bairro']}")
        if pedido.get("endereco_ref"):
            linhas.append(f"Ref.:     {pedido['endereco_ref']}")
        linhas.append("─" * larg)

        for item in itens:
            q = item.get("quantidade", 1)
            linhas.append(valor(f"{q}x {item.get('nome', '')}"[:larg - 13], q * item.get("preco_unit", 0)))
            if item.get("observacao"):
                linhas += textwrap.wrap(item["observacao"], larg - 3, initial_indent="   ", subsequent_indent="   ")

        linhas.append("─" * larg)
        linhas.append(valor("Subtotal", pedido.get("subtotal") or 0))
        linhas.append(valor("Taxa de entrega", pedido.get("taxa_entrega") or 0))
        linhas.append(valor("TOTAL", pedido.get("total") or 0))
        linhas.append("─" * larg)
        linhas.append(f"PAGAMENTO: {pedido.get('forma_pgto') or 'NÃO DEFINIDA'}")
        if (pedido.get("valor_pago") or 0) > 0:
            linhas.append(valor("Valor pago", pedido["valor_pago"]))
        if (pedido.get("troco") or 0) > 0:
            linhas.append(valor("Troco", pedido["troco"]))

        texto_final = "\n".join(linhas)

        self._detalhe_text.configure(state="normal")
        self._detalhe_text.delete("1.0", "end")
        self._detalhe_text.insert("1.0", texto_final)
        self._detalhe_text.configure(state="disabled")

    def _confirmar_exclusao(self):
        if not self._pedido_selecionado:
            return

        p = self._pedido_selecionado
        num = p.get("numero") or p.get("id")
        nome_cli = p.get("cliente_nome") or "Balcão / Tele"
        total = p.get("total", 0.0)

        # Diálogo modal de confirmação amigável
        modal = ctk.CTkToplevel(self)
        modal.title("Confirmar Exclusão de Pedido")
        modal.geometry("420x220")
        modal.grab_set()
        modal.resizable(False, False)

        modal.update_idletasks()
        px = self.winfo_rootx() + (self.winfo_width() - 420) // 2
        py = self.winfo_rooty() + (self.winfo_height() - 220) // 2
        modal.geometry(f"+{max(0, px)}+{max(0, py)}")

        ctk.CTkLabel(
            modal, text="", image=icone("lixeira", 38, COR_VERMELHO_TXT)
        ).pack(pady=(16, 2))

        ctk.CTkLabel(
            modal,
            text=f"Excluir o pedido #{num:03d}?",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(pady=(2, 4))

        ctk.CTkLabel(
            modal,
            text=f"Cliente: {nome_cli}  •  Total: R$ {total:.2f}\nEsta ação não poderá ser desfeita.".replace(".", ",", 1),
            font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE, justify="center"
        ).pack(pady=(0, 16))

        btn_box = ctk.CTkFrame(modal, fg_color="transparent")
        btn_box.pack(fill="x", padx=20, pady=(0, 14))
        btn_box.columnconfigure(0, weight=1)
        btn_box.columnconfigure(1, weight=1)

        def cancelar():
            try:
                modal.destroy()
            except Exception:
                pass

        def executar():
            try:
                modal.destroy()
            except Exception:
                pass
            excluir_pedido(p["id"])
            self._pedido_selecionado = None
            self._itens_selecionados = []
            self._detalhe_text.configure(state="normal")
            self._detalhe_text.delete("1.0", "end")
            self._detalhe_text.configure(state="disabled")
            self._btn_excluir.configure(state="disabled")
            self._btn_reimprimir.configure(state="disabled")
            self._carregar_pedidos()

        ctk.CTkButton(
            btn_box, text="Cancelar", height=38,
            font=ctk.CTkFont(size=13),
            fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR,
            corner_radius=8, command=cancelar
        ).grid(row=0, column=0, padx=(0, 6), sticky="ew")

        ctk.CTkButton(
            btn_box, text="Sim, Excluir", image=icone("lixeira", 15), height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COR_VERMELHO, hover_color=COR_VERMELHO_HVR,
            corner_radius=8, command=executar
        ).grid(row=0, column=1, padx=(6, 0), sticky="ew")

    def _reimprimir_pedido(self):
        if not self._pedido_selecionado:
            return

        p = self._pedido_selecionado
        numero = p.get("numero") or p.get("id")
        ticket_bytes = formatar_ticket(pedido_do_banco_para_ticket(p), self._itens_selecionados, numero)

        self._btn_reimprimir.configure(state="disabled", text="Reimprimindo...")

        def on_success():
            self.after(0, lambda: self._btn_reimprimir.configure(
                state="normal", text="Reimpresso!"
            ))
            self.after(2000, lambda: self._btn_reimprimir.configure(
                text="Reimprimir"
            ))

        def on_error(msg):
            self.after(0, lambda: self._btn_reimprimir.configure(
                state="normal", text="Reimprimir"
            ))
            self.after(0, lambda: show_printer_error_popup(self, msg, retry_callback=self._reimprimir_pedido))

        imprimir_ticket(ticket_bytes, on_success=on_success, on_error=on_error)
