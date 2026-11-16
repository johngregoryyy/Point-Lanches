# ui/_webview_worker.py – Worker isolado de WhatsApp Web (pywebview) para Point Lanches (v1.2.0)
# =============================================================================
# Este script é executado como SUBPROCESSO separado pelo ScreenWhatsApp.
# Deve ser chamado diretamente via: python ui/_webview_worker.py
#
# O isolamento em subprocesso é necessário porque webview.start() bloqueia
# indefinidamente e deve ser executado na main thread do processo — incompatível
# com o mainloop do CustomTkinter/Tkinter que já ocupa a main thread do app principal.
#
# Sessão persistida: pywebview salva cookies do Edge WebView2 automaticamente
# entre execuções. O usuário escaneia o QR Code apenas uma vez.
# =============================================================================

import sys
import os

# Garante que o diretório raiz do projeto está no path quando rodado como worker
_WORKER_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_WORKER_DIR)
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

try:
    import webview  # type: ignore
except ImportError:
    print("[WhatsApp Worker] Erro: pywebview não está instalado.", flush=True)
    print("[WhatsApp Worker] Execute: pip install pywebview", flush=True)
    sys.exit(1)

_WHATSAPP_URL = "https://web.whatsapp.com"


def main():
    """Ponto de entrada do worker. Abre a janela do WhatsApp Web e aguarda."""
    win = webview.create_window(
        title="WhatsApp – Point Lanches",
        url=_WHATSAPP_URL,
        width=1100,
        height=720,
        min_size=(640, 500),
        confirm_close=False,
        background_color="#111b21",  # Dark inicial do WhatsApp Web (evita flash branco)
        zoomable=True,
    )

    # Iniciar o loop do WebView na main thread deste subprocesso
    # private_mode=False → mantém cookies/sessão do WhatsApp entre reinicializações
    # storage_path=None → Edge WebView2 usa perfil padrão do usuário Windows
    webview.start(
        private_mode=False,
        storage_path=None,
    )


if __name__ == "__main__":
    main()
