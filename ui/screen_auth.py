# ui/screen_auth.py - Tela de Autenticação Supabase / Modo Offline
# =============================================================================

import threading
import customtkinter as ctk
from version import __version__
from config import (
    COR_AZUL_POINT, COR_BORDA, COR_CINZA_BARRA, COR_DESTAQUE, COR_FUNDO, COR_NEUTRO, COR_NEUTRO_HVR,
    COR_PRIMARIA, COR_PRIMARIA_HVR, COR_TEXTO, COR_TEXTO_FRACO, COR_TEXTO_SUAVE, COR_VERDE_TXT,
    COR_VERMELHO_TXT,
)
from services.supabase_auth import auth_manager
from ui.tema import divisor, icone


class ScreenAuth(ctk.CTkToplevel):
    """
    Tela inicial de autenticação do Point Lanches.
    Exibida antes da abertura do sistema principal:
    - Permite login seguro via Supabase Auth (e-mail + senha).
    - Permite continuar em Modo Offline utilizando o banco SQLite local.
    """

    def __init__(self, parent, on_success=None, on_offline=None, **kwargs):
        super().__init__(parent, **kwargs)
        self.title("Point Lanches - Acesso ao Sistema")
        self._on_success = on_success
        self._on_offline = on_offline

        # Login vencido: explica o motivo e quantos pedidos esperam
        self._aviso = self._texto_login_vencido() if auth_manager.sessao_vencida else ""
        self._altura = 560 if self._aviso else 510
        self.geometry(f"440x{self._altura}")
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.protocol("WM_DELETE_WINDOW", self._acao_offline)

        self._senha_visivel = False
        self._processando = False

        self._centralizar_janela()
        self._build_ui()

    def _centralizar_janela(self):
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = max(0, (sw - 440) // 2)
        y = max(0, (sh - self._altura) // 2)
        self.geometry(f"+{x}+{y}")

    @staticmethod
    def _texto_login_vencido() -> str:
        texto = "Seu login venceu. Entre de novo para voltar a sincronizar."
        try:
            from database.db import get_connection
            n = get_connection().execute("SELECT COUNT(*) FROM pedidos WHERE supabase_id IS NULL").fetchone()[0]
            if n:
                texto += f"\n{n} {'pedido guardado' if n == 1 else 'pedidos guardados'} neste PC."
        except Exception:
            pass
        return texto

    def _build_ui(self):
        self.configure(fg_color=COR_FUNDO)

        card = ctk.CTkFrame(self, fg_color=COR_CINZA_BARRA, corner_radius=14, border_width=1, border_color=COR_BORDA)
        card.pack(fill="both", expand=True, padx=16, pady=14)

        # ── Logo & Cabeçalho ──
        logo_frame = ctk.CTkFrame(card, fg_color="transparent")
        logo_frame.pack(pady=(26, 2))

        for texto, cor in (("Point", COR_TEXTO), (" Lanches", COR_AZUL_POINT)):
            ctk.CTkLabel(logo_frame, text=texto, font=ctk.CTkFont(size=28, weight="bold"), text_color=cor).pack(side="left")

        ctk.CTkLabel(
            card, text=self._aviso or "Entre para sincronizar com a nuvem", font=ctk.CTkFont(size=13), wraplength=370,
            text_color=COR_DESTAQUE if self._aviso else COR_TEXTO_SUAVE
        ).pack(pady=(0, 18))

        # ── Campos de Entrada ──
        form_frame = ctk.CTkFrame(card, fg_color="transparent")
        form_frame.pack(fill="x", padx=20)

        ctk.CTkLabel(form_frame, text="E-mail", font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE).pack(anchor="w", pady=(0, 2))
        self._email_entry = ctk.CTkEntry(
            form_frame, height=38, font=ctk.CTkFont(size=13),
            placeholder_text="caixa@pointlanches.com",
            border_color=COR_BORDA
        )
        self._email_entry.pack(fill="x", pady=(0, 8))

        # Preencher e-mail anterior se existir
        email_salvo = auth_manager.get_user_email()
        if email_salvo:
            self._email_entry.insert(0, email_salvo)

        ctk.CTkLabel(form_frame, text="Senha", font=ctk.CTkFont(size=12), text_color=COR_TEXTO_SUAVE).pack(anchor="w", pady=(0, 2))

        senha_box = ctk.CTkFrame(form_frame, fg_color="transparent")
        senha_box.pack(fill="x", pady=(0, 4))

        self._senha_entry = ctk.CTkEntry(
            senha_box, height=38, font=ctk.CTkFont(size=13),
            show="*", placeholder_text="Digite sua senha",
            border_color=COR_BORDA
        )
        self._senha_entry.pack(side="left", fill="x", expand=True)
        self._senha_entry.bind("<Return>", lambda e: self._executar_login())

        self._btn_olho = ctk.CTkButton(
            senha_box, text="", image=icone("olho", 15, COR_TEXTO_SUAVE), width=38, height=38,
            font=ctk.CTkFont(size=13),
            fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR,
            command=self._toggle_ver_senha
        )
        self._btn_olho.pack(side="left", padx=(5, 0))

        # ── Opção Lembrar Login ──
        self._lembrar_var = ctk.BooleanVar(value=True)
        self._check_lembrar = ctk.CTkCheckBox(
            form_frame, text="Lembrar login neste computador",
            variable=self._lembrar_var,
            font=ctk.CTkFont(size=12), checkbox_width=20, checkbox_height=20,
            text_color=COR_TEXTO_SUAVE,
            checkmark_color=COR_TEXTO,
            fg_color=COR_PRIMARIA
        )
        self._check_lembrar.pack(anchor="w", pady=(2, 6))

        # ── Label de Status / Erro ──
        self._status_lbl = ctk.CTkLabel(
            card, text="", font=ctk.CTkFont(size=11, weight="bold"),
            text_color=COR_VERMELHO_TXT, wraplength=340
        )
        self._status_lbl.pack(pady=(0, 4))

        # ── Botão Conectar Nuvem ──
        self._btn_login = ctk.CTkButton(
            card, text="Entrar", height=42,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COR_PRIMARIA, hover_color=COR_PRIMARIA_HVR,
            corner_radius=8, command=self._executar_login
        )
        self._btn_login.pack(fill="x", padx=20, pady=(0, 6))

        # ── Divisor OU ──
        div_frame = ctk.CTkFrame(card, fg_color="transparent")
        div_frame.pack(fill="x", padx=24, pady=2)
        divisor(div_frame).pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(div_frame, text="  ou  ", font=ctk.CTkFont(size=10), text_color=COR_TEXTO_FRACO).pack(side="left")
        divisor(div_frame).pack(side="left", fill="x", expand=True)

        # ── Botão Continuar Offline ──
        self._btn_offline = ctk.CTkButton(
            card, text="Continuar offline", height=40,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COR_NEUTRO, hover_color=COR_NEUTRO_HVR,
            text_color=COR_TEXTO_SUAVE,
            corner_radius=8, command=self._acao_offline
        )
        self._btn_offline.pack(fill="x", padx=20, pady=(4, 10))
        ctk.CTkLabel(
            card, text=f"v{__version__}", font=ctk.CTkFont(size=11), text_color=COR_TEXTO_FRACO
        ).pack(side="bottom", pady=(0, 8))

        # Foco inicial
        if email_salvo:
            self._senha_entry.focus_set()
        else:
            self._email_entry.focus_set()

    def _toggle_ver_senha(self):
        self._senha_visivel = not self._senha_visivel
        self._senha_entry.configure(show="" if self._senha_visivel else "*")

    def _executar_login(self):
        if self._processando:
            return

        email = self._email_entry.get().strip()
        senha = self._senha_entry.get()

        if not email or not senha:
            self._status_lbl.configure(text="Informe e-mail e senha para conectar.", text_color=COR_VERMELHO_TXT)
            return

        self._processando = True
        self._btn_login.configure(state="disabled", text="Entrando...")
        self._status_lbl.configure(text="Conectando à nuvem segura...", text_color=COR_AZUL_POINT)

        def _worker():
            sucesso, msg = auth_manager.login(email, senha, remember=self._lembrar_var.get())
            if sucesso:
                self.after(0, lambda: self._status_lbl.configure(text="Sincronizando com a nuvem...", text_color=COR_AZUL_POINT))
                try:
                    from services.supabase_sync import sincronizar_tudo_com_supabase
                    sincronizar_tudo_com_supabase(timeout=6)
                except Exception:
                    pass
            self.after(0, lambda: self._pos_login(sucesso, msg))

        t = threading.Thread(target=_worker, daemon=True)
        t.start()

    def _pos_login(self, sucesso: bool, msg: str):
        self._processando = False
        self._btn_login.configure(state="normal", text="Entrar")

        if sucesso:
            self._status_lbl.configure(text="Conectado com sucesso!", text_color=COR_VERDE_TXT)
            self.after(350, self._concluir_sucesso)
        else:
            self._status_lbl.configure(text=f"{msg}", text_color=COR_VERMELHO_TXT)

    def _concluir_sucesso(self):
        try:
            self.destroy()
        except Exception:
            pass
        if self._on_success:
            self._on_success()

    def _acao_offline(self):
        try:
            self.destroy()
        except Exception:
            pass
        if self._on_offline:
            self._on_offline()
