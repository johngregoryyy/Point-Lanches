# config.py - Configurações globais do Point Lanches
# =============================================================================

# --- Dados do Estabelecimento ---
ESTABELECIMENTO = "POINT LANCHES"
TELEFONES = "(51) 99919-1721 | (51) 98034-8622"
CIDADE = "Dois Irmãos - RS"

# --- Configurações de Auto-Update (GitHub Releases) ---
GITHUB_OWNER = "johngregoryyy"       # Dono ou organização do repositório no GitHub
GITHUB_REPO  = "Point-Lanches"       # Nome do repositório no GitHub
CHECK_UPDATES_ON_STARTUP = True      # Verifica atualizações automaticamente ao iniciar
UPDATE_CHECK_TIMEOUT = 5             # Timeout em segundos para requisições à API

# --- Configurações Supabase Cloud (Offline-First com Autenticação) ---
SUPABASE_URL_DEFAULT = "https://gghvzecjfbyxbrjdpgam.supabase.co"
SUPABASE_KEY_DEFAULT = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImdnaHZ6ZWNqZmJ5eGJyamRwZ2FtIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTI1MTY5NzgsImV4cCI6MjEwODA5Mjk3OH0.T0PfmfR7pKhf8l0HLFjZc3fX0nBPiKf2JLK6Apc8f-E"

# --- Impressora Elgin i8 ---
PRINTER_TIPO_DEFAULT = "rede"       # "rede" (TCP/IP porta 9100) ou "usb" (Cabo USB Spooler)
PRINTER_IP_DEFAULT   = "192.168.1.100"
PRINTER_PORT         = 9100
PRINTER_TIMEOUT      = 3            # segundos
PRINTER_USB_DEFAULT  = "Elgin i8"   # Nome da impressora instalada no Windows
PRINTER_COLUMNS      = 48           # 80mm = ~48 colunas

# --- Aparência (CustomTkinter) ---
APPEARANCE_MODE = "Dark"
COLOR_THEME = "blue"

FONTE_APP       = "Segoe UI"     # Fonte nativa do Windows

# Paleta personalizada (Azul Oficial Point Lanches + Dark Mode - ZERO LARANJA)
COR_PRIMARIA     = "#0284C7"   # Azul Point vibrante oficial para botões e seleção
COR_PRIMARIA_HVR = "#0369A1"   # Azul Point escuro hover
COR_SECUNDARIA   = "#1E3A5F"   # Azul marinho complementar
COR_SECUNDARIA_HVR = "#2B4C7E"
COR_AZUL_POINT   = "#38BDF8"   # Azul celeste luminoso para preços, detalhes e logo
COR_VERDE        = "#059669"   # Confirmar / Imprimir (fundo de botão, texto branco legível)
COR_VERDE_HVR    = "#047857"
COR_VERDE_TXT    = "#34D399"   # Textos positivos sobre fundo escuro
COR_VERMELHO     = "#DC2626"   # Remover / Cancelar (fundo de botão)
COR_VERMELHO_HVR = "#B91C1C"
COR_VERMELHO_TXT = "#F87171"   # Alertas e valores negativos sobre fundo escuro
COR_AMARELO      = "#38BDF8"   # Destaques informativos em azul suave (sem laranja)
COR_DESTAQUE     = "#FACC15"   # Amarelo: só para pico de vendas, 1º lugar e avisos
COR_ROXO         = "#A78BFA"   # Séries extras dos gráficos

# Superfícies, da mais funda para a mais próxima
COR_CAMPO        = "#0A0E17"   # Campos de digitação, extrato e trilhos
COR_FUNDO        = "#0D121C"   # Fundo geral
COR_CINZA_BARRA  = "#141B29"   # Painéis e barra superior
COR_LINHA_ALT    = "#182132"   # Linhas alternadas de tabela
COR_CINZA_CARD   = "#1C2639"   # Cartões e linhas
COR_SELECAO      = "#263550"   # Mouse sobre cartões e itens neutros
COR_BORDA        = "#2A374E"   # Bordas e divisórias
COR_NEUTRO       = "#243047"   # Botões secundários
COR_NEUTRO_HVR   = "#31405D"

COR_TEXTO        = "#F1F5F9"   # Texto principal
COR_TEXTO_SUAVE  = "#9FB0C8"   # Texto secundário legível
COR_TEXTO_FRACO  = "#64748B"   # Dicas dentro dos campos e itens desativados


# --- Layout (Otimizado para Monitores 1366x768 e Full HD) ---
LARGURA_JANELA  = 1280
ALTURA_JANELA   = 680
TITULO_APP      = "Point Lanches – Sistema de Pedidos"

# --- Ruas de Dois Irmãos (lista saneada e ampliada) ---
RUAS_DOIS_IRMAOS = [
    # ── Avenidas Principais ──
    "Av. São Miguel",
    "Av. Sapiranga",
    "Av. Florestal",
    "Av. Irineu Becker",
    "Av. Central",
    "Av. das Palmeiras",
    # ── Estradas e Travessões ──
    "Estrada Travessão",
    "Estrada Morro Reuter",
    "Estrada Picada 48",
    "Estrada Linha Imperial",
    # ── Ruas (ordem alfabética) ──
    "Rua 10 de Setembro",
    "Rua 25 de Julho",
    "Rua Acre",
    "Rua Alagoas",
    "Rua Alberto Rübenich",
    "Rua Amazonas",
    "Rua Anita Garibaldi",
    "Rua Bahia",
    "Rua Berlim",
    "Rua Bom Jardim",
    "Rua Carlos Biehl",
    "Rua Ceará",
    "Rua Coronel Pedro Schneider",
    "Rua das Acácias",
    "Rua das Hortênsias",
    "Rua Deodoro da Fonseca",
    "Rua Dom Pedro II",
    "Rua dos Jasmins",
    "Rua Duque de Caxias",
    "Rua Esteio",
    "Rua Floriano Peixoto",
    "Rua Garibaldi",
    "Rua General Osório",
    "Rua Getúlio Vargas",
    "Rua Gramado",
    "Rua Guilherme Schütz",
    "Rua Independência",
    "Rua Ipiranga",
    "Rua João Pessoa",
    "Rua Marechal Deodoro",
    "Rua Maranhão",
    "Rua Minas Gerais",
    "Rua Novo Hamburgo",
    "Rua Olavo Bilac",
    "Rua Osvaldo Cruz",
    "Rua Pará",
    "Rua Paraná",
    "Rua Piauí",
    "Rua Pinheiro Machado",
    "Rua Porto Alegre",
    "Rua Presidente Vargas",
    "Rua Rio Grande do Sul",
    "Rua Santa Catarina",
    "Rua Santa Cruz",
    "Rua São Leopoldo",
    "Rua São Paulo",
    "Rua Sapiranga",
    "Rua Sergipe",
    "Rua Tiradentes",
    "Rua Voluntários da Pátria",
]

# --- Bairros de Dois Irmãos ---
BAIRROS_DOIS_IRMAOS = [
    "Centro",
    "Bela Vista",
    "Floresta",
    "São João",
    "União",
    "Vale Verde",
    "Travessão",
    "Primavera",
    "Navegantes",
    "Portal da Serra",
]

# --- Taxas de Entrega Rápidas ---
TAXAS_RAPIDAS = [5.00, 7.00, 8.00, 10.00]

# --- Observações Rápidas para Lanche ---
OBS_RAPIDAS = [
    "Sem Cebola",
    "Sem Milho",
    "Sem Maionese",
    "Sem Tomate",
    "Molho à Parte",
    "Sem Catchup",
    "Sem Alface",
    "Sem Queijo",
    "Sem Ovo",
]

# --- Valores Rápidos de Troco ---
TROCOS_RAPIDOS = [50.00, 100.00, 150.00, 200.00]
