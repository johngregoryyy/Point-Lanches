import os
import sys
import time

import customtkinter as ctk

from config import (
    LARGURA_JANELA, ALTURA_JANELA, TITULO_APP,
    CHECK_UPDATES_ON_STARTUP
)
from database.db import init_db
from database.seed import desativar_extras_legado
from services.updater import check_updates_background
from ui.tema import aplicar_tema
from ui.screen_cart import ScreenCart
from ui.screen_delivery import ScreenDelivery
from ui.screen_payment import ScreenPayment
from ui.screen_admin import ScreenAdmin
from ui.screen_history import ScreenHistory
from ui.screen_balanco import ScreenBalanco
from ui.screen_logs import ScreenLogs
from services.error_logger import setup_global_exception_handlers


# ── Aparência global (cores, fonte e ícones) ──────────────────────────────────
aplicar_tema()


class App(ctk.CTk):
    """
    Janela raiz do Point Lanches.
    Gerencia o estado compartilhado entre telas e a alternância entre elas.
    """

    def __init__(self, start_hidden: bool = False):
        super().__init__()
        self.title(TITULO_APP)

        if start_hidden:
            self.withdraw()

        # ── Ícone oficial da aplicação ──
        try:
            icon_path = os.path.join(getattr(sys, '_MEIPASS', os.path.abspath(".")), "assets", "images.ico")
            if not os.path.exists(icon_path):
                icon_path = os.path.join(getattr(sys, '_MEIPASS', os.path.abspath(".")), "Assets", "images.ico")
            if os.path.exists(icon_path):
                self.iconbitmap(icon_path)
        except Exception:
            pass

        # ── Detecção dinâmica de tela (1366x768 vs Full HD) ──
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()

        # Margem de segurança para barra de tarefas do Windows (~48-60px)
        largura = min(LARGURA_JANELA, sw - 16)
        altura  = min(ALTURA_JANELA, sh - 75)

        self.geometry(f"{largura}x{altura}")
        self.minsize(960, 560)
        self.resizable(True, True)

        # Centralizar na tela
        x = max(0, (sw - largura) // 2)
        y = max(0, (sh - altura) // 2)
        self.geometry(f"+{x}+{y}")

        # ── Estado compartilhado (fluxo do pedido) ────────────────────────────
        self._state: dict = {}
        self._reset_state()
        self._telas: dict[str, ctk.CTkFrame] = {}
        self._admin_window: ScreenAdmin | None = None
        self._buscou_atualizacao = False

        # ── Sincronização automática com Supabase ao fechar a janela ──────────
        self.protocol("WM_DELETE_WINDOW", self._ao_fechar_aplicacao)

        # ── Interceptação global de erros do sistema (UI, threads e exceções) ──
        setup_global_exception_handlers(self)

        if not start_hidden:
            self.setup_ui()
            self.mostrar_janela_principal()

    def setup_ui(self):
        """Constrói o container principal e instancia todas as telas do sistema."""
        if self._telas:
            return

        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True)
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

        # ── Instanciar as telas ───────────────────────────────────────────────
        self._telas["cart"] = ScreenCart(
            container, state=self._state,
            on_next=lambda: self._mostrar("delivery"),
            on_admin=self._abrir_admin,
            on_logs=self._abrir_logs,
            on_historico=self._abrir_historico,
            on_balanco=self._abrir_balanco,
            on_despesas=self._abrir_despesas,
            on_login=self._abrir_login,
            on_sync=self._recarregar_dados_sistema,
        )
        self._telas["delivery"] = ScreenDelivery(
            container, state=self._state,
            on_next=lambda: self._mostrar("payment"),
            on_back=lambda: self._mostrar("cart"),
            on_admin=self._abrir_admin,
            on_historico=self._abrir_historico,
            on_balanco=self._abrir_balanco,
            on_despesas=self._abrir_despesas,
        )
        self._telas["payment"] = ScreenPayment(
            container, state=self._state,
            on_back=lambda: self._mostrar("delivery"),
            on_admin=self._abrir_admin,
            on_historico=self._abrir_historico,
            on_balanco=self._abrir_balanco,
            on_despesas=self._abrir_despesas,
            on_novo_pedido=self._novo_pedido,
        )

        # Empilhar todas no mesmo grid (apenas uma visível por vez)
        for tela in self._telas.values():
            tela.grid(row=0, column=0, sticky="nsew")

        # Enter avança de etapa (cada tela valida em avancar_com_enter)
        self._enter_solto, self._enter_em = True, 0.0
        self.bind("<Return>", self._ao_enter)
        self.bind_all("<KeyPress-Return>", self._registrar_enter, add="+")
        self.bind_all("<KeyRelease-Return>", self._soltar_enter, add="+")

        # Iniciar no cardápio
        self._mostrar("cart")

    def mostrar_janela_principal(self):
        """Torna a janela visível e aplica zoom em telas HD."""
        self.deiconify()
        sh = self.winfo_screenheight()
        if sh <= 800:
            self.after(100, lambda: self.state("zoomed"))

        # Busca atualização no GitHub 2 s depois de abrir. Nunca por cima da tela de login, que ficaria travada
        if CHECK_UPDATES_ON_STARTUP and not self._buscou_atualizacao:
            self._buscou_atualizacao = True
            self.after(2000, lambda: check_updates_background(self))

    def abrir_pedindo_login_se_preciso(self):
        """Só na abertura: pede o login se nunca entrou ou se ele venceu. Durante o uso, o login nunca é pedido."""
        from services.supabase_auth import auth_manager
        from ui.screen_auth import ScreenAuth

        def _entrar():
            self.mostrar_janela_principal()
            self._on_login_sucesso()

        def _offline():
            self.mostrar_janela_principal()
            self._telas["cart"]._topbar.atualizar_status_auth(False)  # deixa o botão Conectar à mão

        if auth_manager.is_authenticated() and not auth_manager.sessao_vencida:
            _entrar()  # Sessão salva: abre na hora e sincroniza em segundo plano
            return None
        janela = ScreenAuth(self, on_success=_entrar, on_offline=_offline)
        janela.focus()
        return janela

    # ── Navegação ─────────────────────────────────────────────────────────────

    def _mostrar(self, nome: str):
        """Traz a tela indicada para frente e chama on_show()."""
        tela = self._telas.get(nome)
        if tela:
            # Atualiza antes de trazer para frente: a tela já aparece pronta
            if hasattr(tela, "on_show"):
                tela.on_show()
            tela.tkraise()
            self._tela_atual = tela
            if hasattr(tela, "focar"):
                tela.focar()
            else:
                self.focus_set()

    def _ao_enter(self, _evento=None):
        """Enter na janela principal: pede à tela atual para validar e avançar."""
        if self.tk.call("grab", "current"):
            return  # há uma janela aberta por cima
        # Tecla segurada repete sozinha: só vale depois de soltar (ou passado 1 s, se o "soltar" se perdeu)
        if not self._enter_solto and time.monotonic() - self._enter_em < 1.1:
            return
        self._tela_atual.avancar_com_enter()

    def _registrar_enter(self, _evento=None):
        self._enter_solto, self._enter_em = False, time.monotonic()

    def _soltar_enter(self, _evento=None):
        self._enter_solto = True

    def _abrir_admin(self, tab=None):
        """Abre o painel de ajustes com foco na frente da aplicação e sem travamento."""
        if getattr(self, "_admin_window", None) is not None and self._admin_window.winfo_exists():
            self._admin_window.deiconify()
            self._admin_window.lift()
            self._admin_window.focus_force()
            if tab:
                self._admin_window.definir_aba(tab)
            return self._admin_window

        self._admin_window = ScreenAdmin(
            self,
            on_refresh=self._recarregar_dados_sistema,
            initial_tab=tab
        )
        return self._admin_window

    def _abrir_balanco(self):
        """Abre a janela isolada de Balanço Geral / Relatórios Financeiros."""
        balanco = ScreenBalanco(self)
        balanco.focus()
        return balanco

    def _abrir_despesas(self):
        """Abre a janela dedicada de Lançamento de Despesas e Custos Operacionais."""
        from ui.screen_despesas import ScreenDespesas
        desp_win = ScreenDespesas(self)
        desp_win.focus()
        return desp_win

    def _abrir_logs(self):
        """Abre a janela de diagnóstico e logs de erro do sistema."""
        logs_win = ScreenLogs(self)
        logs_win.focus()
        return logs_win

    def _recarregar_dados_sistema(self):
        """Atualiza cardápio, produtos e taxas das telas quando configurações são importadas."""
        if "cart" in self._telas:
            self._telas["cart"].recarregar()
            self._telas["cart"].on_show()
        if "delivery" in self._telas and hasattr(self._telas["delivery"], "on_show"):
            self._telas["delivery"].on_show()

    def _abrir_historico(self):
        """Abre a janela de histórico de pedidos."""
        historico = ScreenHistory(self)
        historico.focus()
        return historico

    def _abrir_login(self):
        """Abre a janela de autenticação com o Supabase."""
        from ui.screen_auth import ScreenAuth
        auth_win = ScreenAuth(
            self,
            on_success=self._on_login_sucesso,
            on_offline=self._on_login_offline
        )
        auth_win.focus()
        return auth_win

    def _on_login_sucesso(self):
        """Callback acionado após login bem-sucedido."""
        # Garante que todas as TopBars ocultem o botão de login imediatamente
        for tela in getattr(self, "_telas", {}).values():
            if hasattr(tela, "_topbar") and hasattr(tela._topbar, "atualizar_status_auth"):
                tela._topbar.atualizar_status_auth(True)

        # Sincronização em segundo plano não-bloqueante (zero congelamento de interface)
        import threading
        def _sync_worker():
            try:
                from services.supabase_sync import sincronizar_tudo_com_supabase, iniciar_reenvio_automatico
                iniciar_reenvio_automatico()
                sincronizar_tudo_com_supabase(timeout=6)
                self.after(0, self._recarregar_dados_sistema)
            except Exception as e:
                print(f"Aviso na sincronização em segundo plano: {e}")

        threading.Thread(target=_sync_worker, daemon=True).start()

    def _on_login_offline(self):
        """Callback acionado quando o usuário opta por continuar offline."""
        pass

    def _novo_pedido(self):
        """Reinicia o estado e volta ao cardápio."""
        self._reset_state()
        if "delivery" in self._telas and hasattr(self._telas["delivery"], "limpar_campos"):
            self._telas["delivery"].limpar_campos()
        self._mostrar("cart")

    def _reset_state(self):
        """Limpa/inicializa o estado compartilhado para um novo pedido."""
        self._state.clear()
        self._state.update({
            "carrinho":      [],
            "subtotal":      0.0,
            "taxa_entrega":  0.0,
            "total":         0.0,
            "cliente_nome":  "",
            "cliente_fone":  "",
            "rua":           "",
            "numero":        "",
            "complemento":   "",
            "bairro":        "",
            "referencia":    "",
            "forma_pgto":    "",
            "valor_pago":    0.0,
            "troco":         0.0,
        })

    def _ao_fechar_aplicacao(self):
        """Envia o que estiver pendente antes de encerrar. O que não der tempo sobe na próxima abertura."""
        try:
            self.withdraw()  # Oculta a janela de imediato para fechamento visual instantâneo
            from services.supabase_sync import enviar_pendencias
            enviar_pendencias(timeout=4, segundos=20)
        except Exception as e:
            print(f"Aviso na sincronização ao fechar: {e}")
        finally:
            self.destroy()


# ── Ponto de entrada ──────────────────────────────────────────────────────────

def main():
    # 0. Conferir o login em paralelo, enquanto o resto carrega
    import threading
    from services.supabase_auth import auth_manager
    conferencia = threading.Thread(target=auth_manager.verificar_ao_abrir, daemon=True)
    conferencia.start()

    # 1. Instanciar aplicação com janela temporariamente oculta
    app = App(start_hidden=True)

    # 2. Exibir imediatamente a Splash Screen animada
    from ui.components.loading import SplashScreen
    splash = SplashScreen(app, status="Inicializando banco de dados SQLite...")

    # 3. Inicializar banco e migrações
    splash.update_status("Verificando tabelas e migrações...")
    init_db()

    # 4. Usar o banco local como está. Sem banco local, a base nasce vazia e o login traz os dados da nuvem
    splash.update_status("Carregando cardápio e configurações...")
    desativar_extras_legado()

    # 5. Montar telas e componentes do PDV
    splash.update_status("Carregando catálogo e telas do PDV...")
    app.setup_ui()

    # 6. Fechar a splash e abrir. Com internet ruim, espera a conferência do login por no máximo 4 s e abre assim mesmo
    limite = time.monotonic() + 4

    def _abrir():
        if conferencia.is_alive() and time.monotonic() < limite:
            app.after(60, _abrir)
            return
        splash.close()
        app.abrir_pedindo_login_se_preciso()

    splash.update_status("Conferindo o login..." if conferencia.is_alive() else "Pronto!")
    app.after(350, _abrir)
    app.mainloop()


if __name__ == "__main__":
    main()
