# ui/screen_whatsapp.py – Painel WhatsApp Web integrado ao Point Lanches (v1.2.0)
# =============================================================================
# Embute o WhatsApp Web (web.whatsapp.com) via pywebview em um SUBPROCESSO separado.
# O subprocesso é necessário porque webview.start() bloqueia e deve rodar na main thread,
# o que é incompatível com o mainloop do CustomTkinter/Tkinter na mesma thread.
#
# Fluxo:
#   1. App CTk clica em 💬 Zap → App.py chama ScreenWhatsApp.abrir()
#   2. ScreenWhatsApp lança subprocess: python ui/_webview_worker.py
#   3. Subprocess abre janela nativa do Windows com WhatsApp Web
#   4. Usuário interage normalmente (escaneia QR Code na 1ª vez, sessão persiste)
#   5. Fechar a janela encerra apenas o subprocesso; CTk continua rodando
#
# Requisito: pywebview >= 5.0.0  (pip install pywebview)
# No PyInstaller: inclua --hidden-import webview --collect-all webview
# =============================================================================

import os
import sys
import subprocess
import threading
import customtkinter as ctk

from config import (
    COR_FUNDO, COR_CINZA_BARRA, COR_TEXTO, COR_TEXTO_SUAVE,
    COR_PRIMARIA, COR_VERDE, COR_VERMELHO,
)

# ── Importação tolerante do pywebview (somente para verificar se está instalado) ──
try:
    import webview as _webview  # type: ignore  # noqa: F401
    _WEBVIEW_OK = True
except ImportError:
    _WEBVIEW_OK = False

# Flag global: controla se o subprocesso do WebView está ativo
_proc_wpp: subprocess.Popen | None = None
_proc_lock = threading.Lock()


def _verificar_webview2_instalado() -> bool:
    """
    Detecta se o Microsoft WebView2 Runtime está disponível no sistema.
    pywebview no Windows usa WebView2 (Edge-based); Windows 11 já traz embutido.
    Windows 10 pode precisar de instalação separada.
    """
    try:
        import winreg
        chaves = [
            r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}",
            r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}",
        ]
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for chave in chaves:
                try:
                    with winreg.OpenKey(hive, chave):
                        return True
                except FileNotFoundError:
                    continue
        return False
    except Exception:
        return True  # Assume instalado se não conseguir verificar


def _caminho_worker() -> str:
    """Retorna o caminho absoluto do script worker de WebView."""
    # Em desenvolvimento: ui/_webview_worker.py relativo ao projeto
    # Em produção (PyInstaller frozen): sys._MEIPASS/_webview_worker.py
    if getattr(sys, "frozen", False):
        return os.path.join(sys._MEIPASS, "_webview_worker.py")  # type: ignore
    # Desenvolvimento: mesmo diretório deste arquivo
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "_webview_worker.py")


class ScreenWhatsApp:
    """
    Abre uma janela nativa do Windows com WhatsApp Web embedado via pywebview.
    Usa subprocesso para não bloquear o mainloop CustomTkinter.

    Uso:
        wz = ScreenWhatsApp(master=root)
        wz.abrir()
    """

    def __init__(self, master: ctk.CTk | ctk.CTkToplevel | ctk.CTkFrame):
        self._master = master
        self._monitor_thread: threading.Thread | None = None

    # ── API pública ──────────────────────────────────────────────────────────

    def abrir(self):
        """Abre (ou traz ao foco) o painel WhatsApp Web."""
        global _proc_wpp

        # 1. Verificar dependência
        if not _WEBVIEW_OK:
            self._mostrar_erro_dependencia()
            return

        # 2. Verificar se já está aberto (processo vivo)
        with _proc_lock:
            if _proc_wpp is not None and _proc_wpp.poll() is None:
                self._notificar_ja_aberto()
                return

        # 3. Verificar WebView2 (apenas alerta, não bloqueia)
        if not _verificar_webview2_instalado():
            self._mostrar_aviso_webview2(on_confirmar=self._iniciar_subprocesso)
            return

        # 4. Iniciar subprocesso
        self._iniciar_subprocesso()

    # ── Implementação interna ─────────────────────────────────────────────────

    def _iniciar_subprocesso(self):
        """Lança o worker do WebView como subprocesso separado."""
        global _proc_wpp

        worker = _caminho_worker()
        if not os.path.exists(worker):
            self._master.after(0, lambda: self._mostrar_erro_generico(
                f"Worker não encontrado: {worker}\nReinicie o aplicativo."
            ))
            return

        try:
            with _proc_lock:
                # Lança sem console visível
                si = subprocess.STARTUPINFO()
                si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                si.wShowWindow = subprocess.SW_HIDE

                _proc_wpp = subprocess.Popen(
                    [sys.executable, worker],
                    startupinfo=si,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )

            # Thread monitor: aguarda o processo terminar
            self._monitor_thread = threading.Thread(
                target=self._monitorar_processo,
                daemon=True,
                name="wpp-monitor"
            )
            self._monitor_thread.start()

        except Exception as exc:
            self._master.after(0, lambda: self._mostrar_erro_generico(str(exc)))

    def _monitorar_processo(self):
        """Aguarda o subprocesso encerrar e limpa a referência global."""
        global _proc_wpp
        try:
            if _proc_wpp:
                _proc_wpp.wait()
        except Exception:
            pass
        with _proc_lock:
            _proc_wpp = None

    # ── Modais de feedback ───────────────────────────────────────────────────

    def _mostrar_erro_dependencia(self):
        """Alerta quando o pywebview não está instalado."""
        self._master.after(0, lambda: _ModalInfo(
            self._master,
            titulo="WhatsApp – Dependência Faltando",
            mensagem=(
                "O módulo 'pywebview' não está instalado.\n\n"
                "Execute no terminal:\n\n"
                "   pip install pywebview\n\n"
                "Depois reinicie o Point Lanches."
            ),
            cor_icone=COR_VERMELHO,
            icone="⚠️",
        ).mostrar())

    def _mostrar_aviso_webview2(self, on_confirmar):
        """Avisa que o WebView2 pode não estar instalado e pergunta se tenta mesmo assim."""
        self._master.after(0, lambda: _ModalConfirmacao(
            self._master,
            titulo="WhatsApp – WebView2 não detectado",
            mensagem=(
                "O Microsoft WebView2 Runtime não foi detectado.\n\n"
                "O WhatsApp Web dentro do app usa a engine do Microsoft Edge.\n"
                "No Windows 11 ele já vem instalado. No Windows 10, pode ser\n"
                "necessário instalar manualmente (é gratuito).\n\n"
                "Deseja tentar abrir mesmo assim?\n"
                "(Se der erro, baixe em: microsoft.com/edge/webview2)"
            ),
            on_confirmar=on_confirmar,
        ).mostrar())

    def _notificar_ja_aberto(self):
        """Informa que o WhatsApp já está aberto em outra janela."""
        self._master.after(0, lambda: _ModalInfo(
            self._master,
            titulo="WhatsApp já aberto",
            mensagem="O painel do WhatsApp Web já está aberto.\nProcure a janela na barra de tarefas do Windows.",
            icone="💬",
        ).mostrar())

    def _mostrar_erro_generico(self, detalhe: str):
        """Exibe erro genérico do WebView."""
        _ModalInfo(
            self._master,
            titulo="WhatsApp – Erro ao abrir",
            mensagem=f"Ocorreu um erro ao abrir o WhatsApp Web:\n\n{detalhe}",
            cor_icone=COR_VERMELHO,
            icone="⚠️",
        ).mostrar()


# ── Modais auxiliares leves ───────────────────────────────────────────────────

class _ModalInfo:
    """Modal de informação simples — Dark Mode, sem laranja."""

    def __init__(self, master, titulo: str, mensagem: str,
                 icone: str = "ℹ️", cor_icone: str = COR_PRIMARIA):
        self._master = master
        self._titulo = titulo
        self._mensagem = mensagem
        self._icone = icone
        self._cor_icone = cor_icone

    def mostrar(self):
        d = ctk.CTkToplevel(self._master)
        d.title(self._titulo)
        d.resizable(False, False)
        d.grab_set()
        d.configure(fg_color=COR_FUNDO)

        d.update_idletasks()
        sw, sh = d.winfo_screenwidth(), d.winfo_screenheight()
        w, h = 480, 240
        d.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

        frame = ctk.CTkFrame(d, fg_color=COR_CINZA_BARRA, corner_radius=12)
        frame.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(frame, text=self._icone, font=ctk.CTkFont(size=36),
                     text_color=self._cor_icone).pack(pady=(18, 4))
        ctk.CTkLabel(frame, text=self._titulo, font=ctk.CTkFont(size=15, weight="bold"),
                     text_color=COR_TEXTO).pack()
        ctk.CTkLabel(frame, text=self._mensagem, font=ctk.CTkFont(size=12),
                     text_color=COR_TEXTO_SUAVE, wraplength=420,
                     justify="center").pack(pady=(8, 14))
        ctk.CTkButton(frame, text="OK", width=120, height=34,
                      fg_color=COR_PRIMARIA, hover_color="#0369A1",
                      command=d.destroy).pack(pady=(0, 16))


class _ModalConfirmacao:
    """Modal de confirmação Sim / Não — Dark Mode."""

    def __init__(self, master, titulo: str, mensagem: str, on_confirmar):
        self._master = master
        self._titulo = titulo
        self._mensagem = mensagem
        self._on_confirmar = on_confirmar

    def mostrar(self):
        d = ctk.CTkToplevel(self._master)
        d.title(self._titulo)
        d.resizable(False, False)
        d.grab_set()
        d.configure(fg_color=COR_FUNDO)

        d.update_idletasks()
        sw, sh = d.winfo_screenwidth(), d.winfo_screenheight()
        w, h = 520, 290
        d.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

        frame = ctk.CTkFrame(d, fg_color=COR_CINZA_BARRA, corner_radius=12)
        frame.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(frame, text="💬", font=ctk.CTkFont(size=36),
                     text_color=COR_VERDE).pack(pady=(18, 4))
        ctk.CTkLabel(frame, text=self._titulo, font=ctk.CTkFont(size=15, weight="bold"),
                     text_color=COR_TEXTO).pack()
        ctk.CTkLabel(frame, text=self._mensagem, font=ctk.CTkFont(size=12),
                     text_color=COR_TEXTO_SUAVE, wraplength=460,
                     justify="center").pack(pady=(8, 14))

        btns = ctk.CTkFrame(frame, fg_color="transparent")
        btns.pack(pady=(0, 16))

        def _sim():
            d.destroy()
            self._on_confirmar()

        ctk.CTkButton(btns, text="Sim, tentar abrir", width=170, height=34,
                      fg_color=COR_VERDE, hover_color="#059669",
                      command=_sim).pack(side="left", padx=8)
        ctk.CTkButton(btns, text="Cancelar", width=120, height=34,
                      fg_color="#374151", hover_color="#4B5563",
                      command=d.destroy).pack(side="left", padx=8)
