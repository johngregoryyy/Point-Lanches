# CLAUDE.md - Guia do Projeto Point Lanches
> **Instruções e diretrizes de desenvolvimento para Claude e outros assistentes de IA**
> Sistema de PDV Desktop e Gestão de Pedidos para *Point Lanches* (Dois Irmãos - RS).

---

## 1. Visão Geral do Projeto

O **Point Lanches** é um sistema desktop comercial para lançamento ágil de pedidos de delivery e balcão, com integração direta a impressoras térmicas ESC/POS (**Elgin i8** de 80mm).

- **Público-alvo:** Operadores de caixa e atendentes de lanchonete em Dois Irmãos - RS.
- **Ambiente de Produção:** Computadores de caixa rodando Windows 10/11, geralmente com monitores de resolução **1366×768** ou Full HD.
- **Modo Gráfico:** 100% gráfico via CustomTkinter (sem console de fundo).
- **Persistência:** Banco de dados local SQLite (`point_lanches.db`), mantido junto ao executável para backup simplificado.

---

## 2. Stack Tecnológica & Dependências

| Tecnologia | Finalidade | Versão Mínima |
| :--- | :--- | :--- |
| **Python** | Runtime principal | 3.10+ (Desenvolvido em 3.14) |
| **CustomTkinter** | Interface gráfica moderna com suporte nativo a Dark Mode | $\ge$ 5.2.2 |
| **Pillow (PIL)** | Manipulação e renderização de imagens e ícones | $\ge$ 10.0.0 |
| **PyInstaller** | Empacotamento em executável Windows (`.exe`) | $\ge$ 6.0.0 |
| **SQLite 3** | Banco de dados relacional embarcado (modo WAL) | Nativo do Python |
| **winspool.drv / ctypes** | Comunicação RAW direta com impressora USB/Spooler Windows | Nativo do Windows |
| **socket** | Comunicação TCP/IP na porta 9100 com impressoras de rede | Nativo do Python |

---

## 3. Estrutura de Diretórios e Arquivos

```text
point_lanches/
├── CLAUDE.md                # Este guia para futuras alterações por IA
├── config.py                # Configurações globais (cores, layout, dados da loja, ruas, auto-update)
├── version.py               # Controle centralizado de versão (__version__)
├── main.py                  # Ponto de entrada (classe App, ciclo de vida, navegação de telas)
├── requirements.txt         # Dependências pip
├── PointLanches.spec        # Especificação PyInstaller para build comercial
├── build.bat                # Script de compilação em 1 clique (PyInstaller)
├── publicar.bat             # Script de compilação + commit/tag + publicação no GitHub Releases
├── iniciar.bat              # Script de inicialização rápida em modo desenvolvimento
├── instalar.bat             # Instalador automático de dependências para novos ambientes
├── point_lanches.db         # Banco de dados SQLite persistente
│
├── database/
│   ├── __init__.py
│   ├── db.py                # Conexão SQLite, migrações, get_base_dir() e operações CRUD
│   └── seed.py              # Cardápio inicial (Tradicionais, Exclusivos, Fritas, Bebidas, etc.)
│
├── printer/
│   ├── __init__.py
│   ├── escpos_printer.py    # Driver de baixo nível (Rede TCP 9100 + USB Windows Spooler)
│   └── ticket_formatter.py  # Montador de bytes ESC/POS com regras de destaque (80mm)
│
├── services/
│   ├── __init__.py
│   └── updater.py           # Auto-updater cliente: checagem em background, download e batch restart
│
├── tools/
│   ├── __init__.py
│   └── publish_release.py   # Script de publicação automatizada (PyInstaller + Git + GitHub Releases)
│
├── ui/
│   ├── __init__.py
│   ├── screen_cart.py       # Tela 1: Cardápio, seleção de produtos e carrinho lateral
│   ├── screen_delivery.py   # Tela 2: Dados do cliente, grid de ruas de Dois Irmãos e taxa
│   ├── screen_payment.py    # Tela 3: Forma de pagamento (PIX/Dinheiro/Cartão) e impressão
│   ├── screen_history.py    # Janela: Histórico de pedidos realizados, reimpressão e exclusão
│   ├── screen_admin.py      # Janela: Configurações, cardápio, taxas, obs rápidas e impressora
│   ├── screen_balanco.py    # Janela: Balanço mensal isolado com gráficos visuais por modalidade
│   └── components/
│       ├── __init__.py
│       └── widgets.py       # Componentes reutilizáveis (TopBar, ProductCard, ChipButton, etc.)
│
└── dist/
    └── PointLanches/
        ├── PointLanches.exe # Executável final distribuível
        └── _internal/       # Bibliotecas e assets empacotados
```

---

## 4. Comandos e Procedimentos de Operação

### 4.1. Execução em Modo de Desenvolvimento
```powershell
# Execução direta via Python
python main.py

# Ou pelo script bat facilitador
.\iniciar.bat
```

### 4.2. Instalação de Dependências
```powershell
pip install -r requirements.txt
```

### 4.3. Geração do Executável (.exe)
Basta executar o script:
```powershell
.\build.bat
```
- **Modo 1 (--onedir) [RECOMENDADO]:** Gera a pasta distribuível `dist\PointLanches\PointLanches.exe`. Abertura instantânea no PDV, resistente a falsos positivos de antivírus e mantém o arquivo `point_lanches.db` na raiz da pasta para backups rápidos.
- **Modo 2 (--onefile):** Gera arquivo único `dist\PointLanches.exe`.

### 4.4. Publicação Automatizada de Releases no GitHub
Para compilar, versionar e publicar uma nova versão com 1 comando:
```powershell
# Execução interativa pelo script batch:
.\publicar.bat

# Ou especificando versão e notas direto pelo terminal:
python tools/publish_release.py 1.0.1 -m "Correções de cupom e melhorias no PDV"
```
O script atualiza `version.py`, dispara o PyInstaller, compacta os artefatos, cria o commit e a tag no Git (`vX.Y.Z`) e publica a release oficial anexando o executável via GitHub CLI (`gh`) ou REST API.

---

## 5. Diretrizes de UI & Design (REGRAS MANDATÓRIAS)

### 5.1. Resolução Alvo: 1366×768 (PDVs e Notebooks)
*Atenção extrema à altura vertical dos elementos!*
- A altura útil na tela 1366×768 com a barra de tarefas do Windows é de **~680px**.
- **Janela Principal:** Definida em `1280x680`. Se `winfo_screenheight() <= 800`, o sistema executa `self.state("zoomed")` para maximizar automaticamente.
- **Janelas Secundárias / Modais:**
  - Modal de Customização de Item (`_abrir_modal_item`): Altura máxima de **550px**. O rodapé (botão de adicionar e quantidade) deve ficar sempre fixado na parte inferior com `pack(side="bottom")`.
  - Janela de Histórico (`ScreenHistory`): Tamanho máximo `1020x560`.
  - Janela de Administração (`ScreenAdmin`): Tamanho máximo `1040x565`. A aba de impressora deve sempre usar `CTkScrollableFrame`.
- **Campos de Entrada (Entries):** Manter `height=34` para não estourar a tela.

### 5.2. Paleta de Cores (REGRA ZERO LARANJA)
**É estritamente proibido o uso de tons de laranja** (como `#F39C12` ou `#E67E22`). A identidade oficial da casa é **Dark Mode com Azul Point**:

```python
# Definidos em config.py
COR_PRIMARIA       = "#0284C7"   # Azul Point vibrante para botões principais e seleção
COR_PRIMARIA_HVR   = "#0369A1"   # Azul escuro hover
COR_SECUNDARIA     = "#1E3A5F"   # Azul marinho complementar
COR_SECUNDARIA_HVR = "#2B4C7E"
COR_AZUL_POINT     = "#38BDF8"   # Azul celeste luminoso para detalhes e destaques
COR_VERDE          = "#10B981"   # Botões de confirmação / Imprimir ("#059669" no hover)
COR_VERMELHO       = "#EF4444"   # Remover / Cancelar ("#DC2626" no hover)
COR_AMARELO        = "#38BDF8"   # Destaques visuais substituídos pelo azul suave
COR_CINZA_CARD     = "#1E2430"   # Fundo de cards de produtos
COR_CINZA_BARRA    = "#141822"   # Barras laterais e painéis estruturais
COR_FUNDO          = "#0F1218"   # Fundo geral dark profundo
COR_TEXTO          = "#FFFFFF"   # Texto principal
COR_TEXTO_SUAVE    = "#94A3B8"   # Texto secundário legível
```

---

## 6. Regras de Impressão ESC/POS (Elgin i8 - 80mm)

As rotinas de impressão ficam em `printer/escpos_printer.py` e `printer/ticket_formatter.py`.

### 6.1. Métodos de Conexão
1. **Rede TCP/IP (Porta 9100):** Envio direto via socket com timeout de 3 segundos.
2. **Cabo USB / Windows Spooler RAW:** Envio via `winspool.drv` chamando `OpenPrinterW`, `StartDocPrinterW`, `WritePrinter` com datatype `"RAW"`. Suporta também portas seriais COM virtuais (`\\.\COMx`).

### 6.2. Larguras e Colunas
- **Modo Normal:** 48 colunas (`COL = 48`). Codificação de texto em `cp850`.
- **Modo Expandido / Dobro do Tamanho (2X):** 24 colunas (`COL_2X = 24`). Comando `GS ! \x11` (`b'\x1d!\x11'`). Desativação com `GS ! \x00` (`b'\x1d!\x00\x1b!\x00'`).

### 6.3. Regras Específicas do Cupom do Point Lanches
1. **Endereço de Entrega (DOBRO DO TAMANHO - 2X):**
   - Rua, Número, Complemento, Bairro e Ponto de Referência devem ser impressos em **dupla largura e dupla altura (2X)**.
   - Usar quebra de linha inteligente (`textwrap.wrap(width=24)`) para jamais cortar palavras ao meio.
2. **Itens da Categoria "Bebidas" (DOBRO DO TAMANHO - 2X):**
   - Se o item pertencer à categoria `"Bebidas"`, ele deve ser impresso em **2X** (24 colunas) para que os atendentes não esqueçam de pegá-lo na geladeira antes de despachar a tele-entrega.
3. **Forma de Pagamento (DOBRO DO TAMANHO - 2X):**
   - Bloco de pagamento impresso em fonte expandida 2X.
4. **Regras de Status do PIX:**
   - Se selecionado **Pago**: imprime `PAGAMENTO: PIX (PAGO)`.
   - Se selecionado **Não Pago**: imprime `PAGAMENTO: PIX (NÃO PAGO)`.
   - Se deixado **Em Branco**: imprime caixas para caneta:
     ```text
     PAGAMENTO: PIX
     [  ] PAGO       [  ] NAO PAGO
     ```
5. **Itens Normais do Pedido e Observações (+30% / Altura Dupla):**
   - Itens de comida usam **Altura Dupla** (`GS ! \x01`), mantendo 48 colunas na Elgin i8 para acomodar Quantidade, Nome e Preço na mesma linha com visual ampliado para a cozinha.

---

## 7. Banco de Dados SQLite & Persistência PyInstaller

Em `database/db.py`, a função `get_base_dir()` é essencial para evitar perda de dados e permissões no Windows:
```python
def get_base_dir() -> str:
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        if _can_write_to_dir(exe_dir):
            return exe_dir
        # Fallback para instalação em C:\Program Files sem privilégios de Admin:
        app_data = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        point_data = os.path.join(app_data, "Point Lanches")
        os.makedirs(point_data, exist_ok=True)
        return point_data
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
```
> [!IMPORTANT]
> **Nunca** aponte o banco de dados para `sys._MEIPASS`. O `sys._MEIPASS` é uma pasta temporária do PyInstaller que é destruída ao fechar a aplicação. O banco `point_lanches.db` deve sempre ficar no diretório do executável (modo portátil) ou em `%LOCALAPPDATA%\Point Lanches` (modo instalado em Program Files).

### Tabelas Principais:
- `categorias`: ID, Nome
- `produtos`: ID, Categoria_ID, Nome, Descrição, Preço, Ativo
- `adicionais`: ID, Nome, Preço, Ativo
- `taxas_entrega`: ID, Valor, Label, Ativo, Ordem
- `pedidos`: ID, Número sequencial, Cliente (Nome/Telefone), Endereço completo, Valores, Forma de Pagamento, Status, Data/Hora
- `itens_pedido`: ID, Pedido_ID, Produto_ID, Nome, Preço Unitário, Quantidade, Observação, Categoria
- `observacoes_padrao`: ID, Texto da observação, Ativo (carregadas dinamicamente no modal de personalização)
- `ruas`: ID, Nome, Bairro, Taxa, Ativo (base saneada via GeoJSON e enriquecida por auto-cadastro dinâmico de novas vias)
- `historico_enderecos`: ID, Rua (NOCASE), Número (NOCASE), Bairro, Taxa_Frete, Atualizado_Em (histórico inteligente de taxa de entrega por endereço exato)
- `insumos`: ID, Nome, Unidade de Medida, Custo Unitário, Estoque Atual, Ativo (preparação para custos e estoque futuros)
- `movimentacoes_insumos`: ID, Insumo_ID, Tipo (entrada/saida/perda), Quantidade, Valor Total, Data
- `configuracoes`: Chave-Valor (armazena tipo de impressora, IP e nome da impressora USB)

---

## 8. Guia para Adicionar Novas Funcionalidades

### 8.1. Adicionar Novos Produtos ou Categorias
- Para adicionar itens no cardápio de fábrica, edite a lista `CARDAPIO` em `database/seed.py`.
- Em tempo de execução, o operador pode cadastrar novos itens diretamente pela aba **Admin -> Cardápio**.

### 8.2. Base de Ruas, GeoJSON, Auto-Cadastro e Gerador Dinâmico de Acrônimos
- A base de vias fica armazenada na tabela `ruas` do SQLite e é alimentada via `importar_ruas_geojson()` (OpenStreetMap/Overpass API ou lista oficial de Dois Irmãos).
- **Algoritmo de Siglas/Acrônimos 100% Dinâmico (`gerar_acronimos_rua`):**
  - Não utiliza listas manuais fixas. Para qualquer via, descarta prefixos genéricos ("Rua", "Av.", "Estrada") e preposições ("de", "da"), gerando automaticamente as siglas de busca (`sm`, `ar`, `10s`, `nh`, `fl`, `sap`, etc.).
- **Busca de Ruas com Ranking de Relevância e Debounce:**
  - Debounce de 180ms evita travamento da UI durante digitação rápida.
  - Resultados ordenados por relevância e limitados aos 30 mais relevantes.
- **Auto-Cadastro de Ruas Não Mapeadas (`cadastrar_rua_se_inedita`):**
  - Quando o operador digita uma rua inexistente na etapa de entrega e conclui o pedido, o sistema captura o nome, aplica formatação Title Case em português (`formatar_nome_rua`) e verifica duplicidade ignorando acentuação e caixa (`normalizar_rua_para_comparacao`).
  - A nova via é gravada de forma silenciosa na tabela `ruas` vinculada ao bairro e taxa do pedido durante `salvar_pedido`, sem atrasar a impressão do cupom.
  - O barramento `_notificar_ruas_modificadas` sincroniza o cache em memória de `ScreenDelivery` em tempo real, permitindo que a nova rua já apareça nas sugestões/autocomplete dos próximos pedidos e auto-preencha bairro e taxa ao ser clicada.

### 8.3. Controles do Carrinho (CartItem) & Regras de Negócio
- `CartItem` utiliza sub-frame dedicado `qty_frame` com largura fixa de 90px (`pack_propagate(False)`), contendo botões (-) e (+) com 28×28px e label centralizada de 30px, além de preço de 75px e lixeira de 30px. O nome do item utiliza `wraplength=115` e expansão de coluna, impedindo que botões colapsem ou sumam.
- Itens da categoria `"Bebidas"` não exibem observações pré-definidas de lanches.

### 8.4. Exclusão de Pedidos (Lixeira no Histórico)
- Na janela de Histórico (`ScreenHistory`), o botão vermelho `[🗑️ Excluir Pedido]` abre diálogo modal de confirmação antes de remover os registros de `pedidos` e `itens_pedido` no SQLite, limpando o extrato e atualizando a lista instantaneamente.

### 8.5. Balanço Geral do Mês & Fechamento Financeiro (ScreenBalanco)
- Janela isolada dedicada `📊 Balanço Geral` (`ScreenBalanco`), acessada pelo botão `📊` na `TopBar` das telas principais, totalmente desacoplada das configurações administrativas.
- Filtro por Mês e Ano com atualização dinâmica instantânea.
- Cards de destaque: Faturamento Total, Total de Pedidos, Arrecadação de Taxas de Tele, Ticket Médio.
- Gráfico Visual Nativo de Meios de Pagamento (`CTkProgressBar` com proporção percentual, valor R$ e pedidos por modalidade: PIX, Dinheiro, Débito, Crédito).
- Detalhamento tabular consolidado com percentual de participação e botão para copiar o resumo financeiro para o clipboard.
- Estrutura pronta para `Lucro Bruto = Faturamento Total - Custos de Insumos` integrada com as tabelas de insumos do SQLite.

### 8.6. Backup, Restauração e Retrocompatibilidade Inteligente de Banco de Dados (.db / JSON)
- Botões `[💾 Exportar Backup]` e `[📂 Importar Backup]` no cabeçalho do painel administrativo:
  - **Exportação Consistente:** Sugere `PointLanches_Backup_YYYY-MM-DD_HHMM.db`. Realiza `PRAGMA wal_checkpoint(FULL)` e backup atômico nativo via API de backup do SQLite (ou exportação JSON estruturada caso selecionado `.json`).
  - **Importação com Auto-Upgrade e Retrocompatibilidade Total:**
    1. Permite importar bancos `.db` ou `.sqlite` de qualquer versão anterior (ex.: v1.0.2) sem qualquer perda de dados.
    2. **Backup Preventivo Automático:** Gera imediatamente uma cópia de segurança `point_lanches.db.bak` do banco ativo antes de qualquer modificação.
    3. **Substituição Segura sem Lock no Windows:** Sobrescreve as páginas do banco ativo via SQLite `backup()` API, imune a erros de arquivo travado por conexões ativas (`WinError 32`).
    4. **Migração Dinâmica de Schema (`executar_migracoes_retrocompativeis`):**
       - Cria tabelas ausentes (`historico_enderecos`, `ruas`, `observacoes_padrao`, `insumos`, `movimentacoes_insumos`, etc.).
       - Inspeciona todas as colunas existentes via `PRAGMA table_info` e adiciona dinamicamente novas colunas (ex: `taxas_entrega.ordem`, `itens_pedido.categoria`, `ruas.taxa`, etc.) com `ALTER TABLE ADD COLUMN`.
       - Backfill inteligente: popula `historico_enderecos` a partir dos pedidos históricos se estiver vazia.
       - Popula sementes padrão de `ruas` e `observacoes_padrao` se vazias.
    5. **Rollback Automático:** Caso ocorra erro de integridade ou falha no arquivo importado, o sistema restaura o arquivo `.bak` preventivo automaticamente.
    6. Atualiza todas as abas e a interface gráfica do sistema em tempo real (`on_refresh`).

### 8.7. Alterar ou Testar Impressão Térmica
- Acesse a aba **Configurações (Admin) -> Impressora**.
- É possível alternar entre conexão **Rede (TCP/IP)** e **Cabo USB (Spooler)** e disparar um cupom de teste direto da interface gráfica.

### 8.8. Recompilar após Modificações
Sempre que fizer alterações no código Python:
1. Teste localmente com `python main.py` para garantir ausência de erros de sintaxe e quebra de layout.
2. Execute `.\build.bat` e escolha a opção `1` para atualizar os arquivos em `dist\PointLanches`.

### 8.9. Sistema de Auto-Update Contínuo (services/updater.py)
- **Controle Central de Versão:** Arquivo `version.py` com `__version__ = "X.Y.Z"`, exibido discretamente no topo da UI ao lado do logo do Point Lanches e no título do painel administrativo.
- **Checagem Silenciosa em Background:** 2 segundos após iniciar a interface gráfica, uma thread separada consulta `https://api.github.com/repos/{OWNER}/{REPO}/releases/latest`. Em caso de ausência de internet ou indisponibilidade da API, a falha é tratada de forma silenciosa para não interromper o caixa.
- **Diálogo Interativo de Atualização:** Se houver versão mais recente (`is_newer_version`), exibe modal com o changelog oficial e botões `[Atualizar Agora]` e `[Lembrar Mais Tarde]`.
- **Substituição e Reinicialização sem Lock no Windows:**
  - O binário/instalador é baixado em segundo plano com barra de progresso em tempo real em `%TEMP%`.
  - Logs detalhados são registrados em `point_lanches_update.log` e `point_lanches_installer.log`.
  - Dispara processo desanexado (`updater.bat`) com auto-elevação UAC (`runas`), encerra o executável atual, executa a atualização silenciosa com `/DIR` explícito, reinicia o sistema atualizado e apaga os arquivos temporários.

### 8.10. Histórico Inteligente de Frete por Endereço (Rua + Número)
- Memoriza automaticamente a taxa de tele cobrada para a combinação exata de `Rua + Número` ao salvar o pedido (`salvar_pedido`).
- Durante o preenchimento ou seleção de endereço na tela de entrega (`ScreenDelivery`), uma rotina com debounce de 200ms consulta a tabela `historico_enderecos` e auto-preenche a taxa praticada anteriormente (e o bairro se não selecionado), exibindo um feedback visual discreto.
- Permite que o operador altere a taxa manualmente a qualquer momento, atualizando o histórico no fechamento do pedido sem burocracia.

---

## 9. Roadmap / Débito Técnico Futuro

### 9.1. Integração com Banco de Dados Online (Supabase Cloud) & Modo Offline-First (v1.1.2)
- **Autenticação Segura & Controle de Acesso:**
  - Tela inicial de autenticação (`ScreenAuth`) exibida antes da abertura do sistema:
    - Autentica e-mail e senha diretamente no Supabase Auth (`/auth/v1/token?grant_type=password`).
    - Opção "Lembrar login neste computador" que persiste a sessão com segurança em `%LOCALAPPDATA%/PointLanches/data/supabase_session.json`.
    - Ao autenticar no login inicial, a sincronização é executada imediatamente e o botão `☁️ Conectar` da barra superior é ocultado sem exigir reautenticação.
    - Opção "Continuar Offline (Banco Local)" permitindo operação local imediata sem bloqueio.
  - **Ícone Dinâmico no Cardápio (`TopBar`):**
    - Em modo offline/deslogado, exibe botão `☁️ Conectar` ao lado das ações do cardápio (`📋`, `📊`, `⚙`).
    - Quando o operador faz login e conecta com sucesso à nuvem, o botão de login **some automaticamente** em tempo real na Main Thread.
- **Sincronização Cloud-First com Cache Local (`puxar_dados_do_supabase`):**
  - O sistema se baseia prioritariamente nos dados da nuvem Supabase:
    - Ao iniciar ou autenticar, baixa as tabelas mestras (`categorias`, `produtos`, `adicionais`, `taxas_entrega`, `observacoes_padrao`, `ruas`, `configuracoes`) e atualiza o SQLite local.
    - O banco local funciona como contingência offline transparente: se houver internet, reflete a nuvem; se não houver internet, permite vendas sem interrupção.
- **Segurança de Dados e RLS (Row Level Security):**
  - RLS 100% ativo em todas as 12 tabelas no PostgreSQL do Supabase.
  - Acesso liberado apenas para requisições autenticadas com token JWT válido emitido pelo projeto.
  - Zero credenciais sensíveis no GitHub (`.env` estritamente ignorado no `.gitignore`).
- **Sincronização Assíncrona de Pedidos:**
  - Ao finalizar uma venda, o pedido é salvo imediatamente no SQLite local (tempo de resposta instantâneo para emissão de cupom) e enviado em background para o Supabase sem bloquear a UI.

### 9.2. Sincronização em Tempo Real, Botão Manual de Sync e Fechamento Seguro (v1.1.3)
- **Sincronização Bidirecional CRUD:**
  - Todas as alterações feitas pelo operador no painel administrativo (`adicionar/atualizar/remover_categoria`, `adicionar/atualizar/remover_produto`, `adicionar/atualizar/remover_adicional`, `adicionar/atualizar/remover_taxa`, `adicionar/atualizar/remover_observacao_padrao`, `cadastrar_rua_se_inedita`) disparam operações assíncronas imediatas (`POST`, `PATCH`, `DELETE`) para o Supabase REST, eliminando o problema de categorias e itens deletados reaparecerem após novas sincronizações.
- **Botão Manual de Sincronização no Cardápio (`🔄`):**
  - Adicionado à `TopBar` ao lado dos demais atalhos. Ao ser acionado, dispara sincronização bidirecional em segundo plano (envio de pedidos pendentes e download de dados atualizados da nuvem) com feedback tátil e visual (`⏳` -> `✅` -> `🔄`) e recarregamento automático dos dados da tela.
- **Sincronização Automática ao Fechar (`WM_DELETE_WINDOW`):**
  - O fechamento da aplicação intercepta o evento do Windows, oculta instantaneamente a janela (`withdraw`) e executa uma sincronização final segura com o Supabase antes da destruição dos recursos (`destroy`), assegurando que nenhum pedido ou alteração fique retido apenas localmente.
- **Correção Visual da Tela de Login (`ScreenAuth`):**
  - Reorganização e compactação de espaçamentos verticais e campos de entrada para 34px, garantindo que o botão "Continuar Offline (Banco Local)" fique perfeitamente visível em todas as escalas DPI do Windows.

### 9.3. Correção de Pagamento (Débito/Crédito), Detecção Real de Impressora Offline e Visibilidade do Botão Nuvem (v1.1.4)
- **Seleção Persistente de Forma de Pagamento (Débito e Crédito):**
  - Removido timer assíncrono de feedback de clique nos botões de pagamento que restaurava `fg_color` para `#333333` após 90ms, garantindo que as opções Débito e Crédito permaneçam destacadas em azul com o botão de confirmação ativo.
- **Detecção Confiável de Impressora USB Offline / Desconectada:**
  - Implementada função `is_usb_printer_offline` via Windows Spooler API (`GetPrinterW` Level 2) verificando `PRINTER_ATTRIBUTE_WORK_OFFLINE`, `PRINTER_STATUS_OFFLINE`, falta de papel e erros de hardware antes de enfileirar qualquer trabalho.
  - Se a Elgin i8 estiver desligada ou com o cabo USB desconectado, o sistema interrompe o processo imediatamente, emite pop-up detalhado de erro de conexão e oferece as opções "Tentar Novamente", "Concluir sem Imprimir" ou "Fechar", eliminando falsos positivos de sucesso.
- **Visibilidade Estrita do Botão `☁️ Conectar`:**
  - Corrigida condição de ocultação do botão na `TopBar` com desempacotamento incondicional (`pack_forget`) independente de `winfo_ismapped()`, garantindo que uma vez autenticado no login inicial, o botão suma imediatamente e de forma definitiva de todas as telas.
- **Sincronização Completa no Login:**
  - O fluxo de login inicial e o callback de autenticação executam `sincronizar_tudo_com_supabase(timeout=6)`, realizando upload de pendências e download das atualizações da nuvem de ponta a ponta.

### 9.4. Otimizações Extremas de Performance e Fluidez (v1.1.5)
- **Inicialização e Navegação Instantâneas (0ms de bloqueio):**
  - O sistema agora abre e exibe a interface gráfica imediatamente a partir do cache local SQLite.
  - A sincronização completa com o Supabase foi transferida para uma thread em segundo plano (`_sync_worker`), eliminando completamente os travamentos de 5 a 15 segundos ao abrir o app ou ao fazer login.
- **Requisições REST em Paralelo no Supabase:**
  - A rotina `puxar_dados_do_supabase` dispara o download das 7 tabelas simultaneamente via `concurrent.futures.ThreadPoolExecutor(max_workers=7)`. O tempo total de download cai de ~2 segundos para apenas ~250ms.
- **Gravação em Lote SQLite (`executemany`):**
  - Todas as inserções no banco local são feitas via `executemany` dentro de uma única transação atômica, reduzindo o tempo de escrita no disco em até 95%.
- **Conexão SQLite Reutilizável por Thread & Cache de 64MB:**
  - Reuso transparente de conexão SQLite via `threading.local()` evitando centenas de `connect()` e `close()` concorrentes por segundo.
  - Configuração de `PRAGMA synchronous = NORMAL`, `PRAGMA cache_size = -64000` (64MB de cache em RAM) e `PRAGMA temp_store = MEMORY`, acelerando leituras em 50x.
- **Índices de Banco de Dados:**
  - Criação de índices otimizados para `produtos(categoria_id, ativo)`, `pedidos(numero)`, `pedidos(criado_em)`, `itens_pedido(pedido_id)`, `ruas(ativo, nome)` e `historico_enderecos(rua, numero)`.
- **Eliminação de Re-renderização Redundante na Interface:**
  - `ScreenCart.on_show()` não destrói e recria mais as centenas de widgets do catálogo a cada alternância de tela; apenas atualiza o resumo do carrinho.
  - `ScreenDelivery` mantém os índices e acrônimos de ruas em memória RAM, sem recalcular regex a cada visita.

### 9.5. Sincronização Completa de Pedidos, Auto-Refresh de Token JWT e Dashboard de Picos (v1.1.5)
- **Auto-Renovação de Sessão Supabase (Zero Falhas por Token Expirado):**
  - Implementado mecanismo de `refresh_session()` no `SupabaseAuthManager` via `POST /auth/v1/token?grant_type=refresh_token`.
  - `get_auth_headers()` e `_fazer_requisicao` interceptam e renovam o token JWT de forma transparente antes de expirar ou após retorno HTTP 401, mantendo a sincronização ativa ininterruptamente sem exigir que o operador faça login novamente.
- **Sincronização Bidirecional Completa de Histórico de Pedidos:**
  - Adicionada coluna `supabase_id` na tabela `pedidos` via migração retrocompatível dinâmica e índice `idx_pedidos_supabase_id`.
  - **Upload de Pedidos Existentes e Pendentes:** Pedidos da loja ainda não sincronizados (inclusive os 15 pedidos reais da base) são identificados e enviados ao Supabase com seus respectivos itens.
  - **Prevenção de Erro de Chave Estrangeira (HTTP 409):** `itens_pedido` enviados para a nuvem utilizam `produto_id: None`, evitando que IDs de produtos locais sem correspondência no Supabase quebrem a inserção de itens.
  - **Download Automático para Máquinas Limpas/Novos Terminais:** `sincronizar_pedidos_com_supabase` baixa todos os pedidos remotos e seus itens que não constam no SQLite local, normalizando datas UTC para o fuso de Brasília (UTC-3).
  - **Exclusão Sincronizada:** Ao excluir pedido no histórico (`ScreenHistory`), a remoção é replicada na nuvem (`DELETE itens_pedido` e `DELETE pedidos`).
  - **Atualização Manual no Histórico:** Botão `🔄 Atualizar Lista` dispara verificação assíncrona com a nuvem e recarrega os pedidos na tela instantaneamente.
- **Gráfico e Métricas de Picos de Pedidos (`ScreenBalanco`):**
  - Nova seção no Balanço Geral com abas alternáveis via segmented button:
    1. `⏰ Por Horário do Dia`: mapeia as faixas horárias com pedidos, destacando o horário campeão (`🔥 Horário de Maior Pico: HH:00 às HH:00`) com barra em cor ouro/âmbar, faturamento e participação percentual.
    2. `📅 Por Dia da Semana`: distribuição detalhada de Domingo a Sábado apontando o dia mais movimentado (`🏆 Dia Mais Movimentado`).
    3. `📆 Evolução Diária / Mensal`: visão diária (se filtro mensal) ou mensal acumulada (se visão anual).
  - Copiar Resumo Financeiro agora inclui automaticamente as estatísticas de pico no clipboard.
- **Recibo de Saída Elgin i8 Atualizado:**
  - Valores impressos ao lado dos itens de bebidas (`_formatar_item_aumentado`).
  - Subtotal, Taxa de Entrega e Total com fonte ampliada (altura dupla + negrito `CMD_ITEM_ON`).
  - Telefone fixo `(51) 3564-1305` removido, exibindo exclusivamente os celulares `(51) 99919-1721 | (51) 98034-8622`.

### 9.6. Central de Logs de Erros, Diagnóstico e Auditoria em Tempo Real (v1.1.6)
- **Captura Global e Automática de Erros (`services/error_logger.py`):**
  - Interceptação global de falhas em tempo de execução via `sys.excepthook`, `threading.excepthook` e `Tk.report_callback_exception`.
  - Captura estruturada de falhas de impressão térmica (Elgin i8 offline/desconectada), erros de rede e sincronização REST com o Supabase.
- **Persistência Local e Nuvem (`logs_erro`):**
  - Tabela `logs_erro` no SQLite com indexação cronológica (`idx_logs_erro_data`), registrando data/hora, tipo, módulo, mensagem, traceback detalhado, versão do app e `supabase_id`.
  - Envio assíncrono para o Supabase REST sem travar a interface do caixa, com fallback de contingência na tabela `configuracoes` (`chave = 'ultimo_log_erro'`).
- **Interface Gráfica Dedicada (`ScreenLogs` / `ui/screen_logs.py`):**
  - Botão de acesso direto `📜` na `TopBar` da tela inicial de cardápio, posicionado ao lado do botão de Ajustes (`⚙`).
  - Visualização dividida em duas colunas:
    - **Esquerda:** Registros cronológicos agrupados por data (Hoje, Ontem, etc.) e hora, com badges visuais coloridos por tipo de falha (`ERRO`, `EXCEÇÃO`, `IMPRESSORA`, `SUPABASE`, `AVISO`) e indicador de sincronização na nuvem.
    - **Direita:** Painel de detalhes técnicos com metadados completos, mensagem descritiva, caixa de texto com o traceback/stacktrace completo em fonte monoespaçada e botão de cópia rápida para o clipboard (`📋 Copiar Detalhes do Erro`).
  - Filtro por tipo de log, atualização manual com sincronização imediata (`🔄 Atualizar`) e limpeza com diálogo de confirmação (`🗑️ Limpar Logs`).

### 9.7. Estabilidade do Painel de Ajustes, Correção de Congelamento e Performance Máxima (v1.1.7)
- **Correção Definitiva do Congelamento e Fechamento Espontâneo do Painel de Ajustes (`ScreenAdmin`):**
  - **Eliminação de Conflito de Janela e Grab:** Removida lógica de pré-aquecimento com `start_hidden=True` e `withdraw()` que entrava em conflito com a manipulação interna de título escuro do CustomTkinter no Windows (`_windows_set_titlebar_color`), que deixava a janela em estado invisível enquanto o `grab_set()` bloqueava a aplicação inteira.
  - **Vinculação Transitória Segura (`transient(parent)`):** A janela `ScreenAdmin` agora utiliza `self.transient(parent)`, garantindo que o Windows a mantenha rigorosamente à frente da janela principal do PDV, impedindo que deslize para trás ou desapareça ao perder foco.
  - **Destruição Limpa ao Fechar:** Fechamento com liberação garantida de grab (`self.grab_release()`) e descarte limpo de memória e timers via `self.destroy()`, eliminando instâncias fantasmas.
- **Carregamento Sob Demanda (Lazy-Loading) por Aba:**
  - Em vez de construir e carregar todas as 6 abas no `__init__` (o que provocava bloqueios de até 7,5 segundos na UI thread), o sistema agora carrega instantaneamente apenas a aba visível (`Cardápio`).
  - As demais abas (`Categorias`, `Adicionais`, `Taxas`, `Obs. Rápidas`, `Impressora`) são povoadas sob demanda em menos de 50ms apenas quando o operador clica em suas respectivas guias.
- **Renderização Progressiva de Produtos:**
  - No catálogo de produtos do painel administrativo, os itens são renderizados progressivamente em lotes de 15, garantindo que o viewport inicial apareça de forma quase instantânea (<250ms).
- **Otimização do `LoadingOverlay` e `AnimatedGif`:**
  - Implementado cache global de frames (`_GIF_CACHE`) e amostragem inteligente de quadros do GIF de carregamento (`BILINEAR`), eliminando a sobrecarga de 150 frames de redimensionamento Lanczos que bloqueava a CPU no carregamento.
- **Segurança de Encoding no Logger de Erros:**
  - Tratamento com fallback ASCII em `_safe_print` no `error_logger.py`, impedindo que caracteres Unicode (emojis de botões e abas) causem exceções silenciosas de encoding (`cp1252`) no Windows.

### 9.8. Sincronização Persistente de Categorias e Ordenação Cronológica Estrita (v1.1.8)
- **Persistência e Sincronização Global da Classificação de Bebidas:**
  - Identificada incompatibilidade de schema onde a tabela `categorias` no Supabase não possui a coluna `eh_bebida`, provocando falhas HTTP 400 (`PGRST204: Could not find the 'eh_bebida' column of 'categorias' in the schema cache`) que abortavam atualizações de categorias (nome, ordem e status).
  - Implementado canal de propagação global via tabela `configuracoes` sob a chave `categorias_bebidas` (mapa JSON `{id: eh_bebida}`), sincronizado assincronamente via upsert (`resolution=merge-duplicates`).
  - Removida auto-marcação agressiva em `listar_categorias()` que sobrescrevia a escolha do operador toda vez que o catálogo era lido.
  - O motor de sincronização `puxar_dados_do_supabase` agora une o mapa compartilhado na nuvem ao estado local (`_resolver_eh_bebida`), garantindo persistência absoluta das preferências em todos os terminais sem sobrescrever bebidas para zero.
  - Para a tabela remota `categorias`, o sistema envia estritamente os campos aceitos pelo schema (`id`, `nome`, `ordem`), prevenindo erros 400.
- **Ordenação Cronológica Rigorosa no Histórico de Pedidos:**
  - Corrigida a consulta `listar_pedidos` que utilizava `ORDER BY id DESC`. Quando múltiplos terminais criavam pedidos ou quando o histórico era sincronizado do Supabase, `id`s locais auto-incrementados causavam inversões e desordem visual nas comandas.
  - Nova consulta força ordenação cronológica estrita: `SELECT * FROM pedidos ORDER BY COALESCE(datetime(criado_em), criado_em) DESC, numero DESC, id DESC LIMIT ?`.
  - Garante que novos pedidos e comandas importadas da nuvem apareçam sempre na ordem exata de criação (mais recentes no topo).

### 9.9. Módulo KDS (Kitchen Display System - Tela da Cozinha & Chapeiro) (v1.1.9)
- **Painel em Tempo Real para Produção e Chapa (`ui/screen_kds.py`):**
  - Criação da interface dedicada `ScreenKDS` em janela Toplevel com grid responsivo de comandas para operadores de cozinha e chapeiros.
  - Botão de acesso rápido `👨‍🍳 KDS` integrado em destaque nas `TopBars` de todas as telas operacionais (`ScreenCart`, `ScreenDelivery`, `ScreenPayment`).
- **Eliminação Imediata dos Pedidos Concluídos da Fila de Produção:**
  - A aba principal `"🔥 Em Produção"` exibe estritamente os pedidos ativos (`pendente` e `preparando`).
  - Ao clicar no botão verde `[✅ Concluir / Saiu p/ Entrega]`, o pedido é marcado como `entregue` e **sai imediatamente da tela do chapeiro**, mantendo a bancada limpa e sem poluição visual.
- **Aba de Recuperação `"📋 Concluídos / Reabrir"`:**
  - Nova aba com seletor direto no cabeçalho do KDS (`listar_pedidos_kds_finalizados`).
  - Exibe a lista dos pedidos finalizados recentemente com detalhes de comanda, cliente, endereço, itens e valor.
  - **Botão `[↩️ Reabrir p/ Chapa]`:** Caso o operador encerre uma comanda sem querer, basta 1 toque para o pedido retornar instantaneamente à produção na chapa (`status_preparo = 'preparando'`).
  - Botão `[💬 Copiar Zap]` para regerar e copiar a mensagem do pedido para a área de transferência.
  - Botão `[🖨]` para reimpressão imediata de cupom térmico.
- **Geração Automática de Mensagem Personalizada para WhatsApp:**
  - Função `gerar_mensagem_whatsapp(pedido)`: Monta mensagem formatada com negritos nativos do WhatsApp:
    - **Para Tele-Entrega:** Saudação calorosa com primeiro nome do cliente, número do pedido com 3 dígitos, aviso de que acabou de sair para entrega, endereço detalhado com complemento, itens e observações, total em R$ com forma de pagamento (e cálculo de troco se houver).
    - **Para Balcão:** Notificação informando que o pedido já está quentinho pronto para retirada no balcão.
  - **Cópia Instantânea para o Clipboard do Windows:**
    - Ao concluir o pedido, a mensagem é copiada automaticamente para a Área de Transferência (`clipboard_append`).
    - Exibição de banner de notificação verde no topo do KDS avisando que o texto já está pronto no `Ctrl+V` para colar no WhatsApp.
    - Botão `[👁️ Ver Mensagem]` no banner que permite visualizar a mensagem completa e recopiar a qualquer momento.
- **Semáforo Cronológico de Tempo de Espera (Rigoroso Zero Laranja):**
  - Cálculo dinâmico do tempo decorrido desde a abertura da comanda:
    - `< 15 min`: Normal (Borda Azul Point `#0284C7`)
    - `15 a 30 min`: Alerta de tempo (Borda Azul Claro `#38BDF8`)
    - `> 30 min`: Atraso crítico (Borda Vermelha `#EF4444`)
  - Auto-refresh não-bloqueante a cada 5 segundos com cronômetro contínuo.
- **Visualização de Itens e Observações Críticas:**
  - Destaque chamativo em amarelo (`#FDE047`) para todas as observações do cliente (*"Sem cebola"*, *"Bem passado"*, *"Molho à parte"*).
  - Ícones para rápida identificação de comida (🍔) vs bebidas (🥤).
- **Sincronização em Nuvem (Supabase):**
  - Envio e atualização do `status_preparo` propagado assincronamente via Supabase REST (`PATCH pedidos?id=eq.X`), com tolerância a schemas remotos em transição.

### 9.10. Módulo de Gestão de Despesas e Custos Operacionais (v1.1.9)
- **Persistência Estruturada (`despesas`):**
  - Criação da tabela `despesas` e do índice cronológico `idx_despesas_data` em `database/db.py` através do motor de migração retrocompatível automática.
  - Campos suportados: `id`, `tipo_categoria` (`moto_manutencao`, `combustivel`, `insumos_nf`, `fixo`, `outros`), `descricao`, `numero_nf`, `valor`, `data_pagamento`, `observacoes`, `supabase_id`, `criado_em`.
  - Funções CRUD implementadas: `salvar_despesa`, `excluir_despesa`, `listar_despesas` e `obter_total_despesas_por_periodo`.
- **Interface Gráfica Dedicada (`ScreenDespesas` / `ui/screen_despesas.py`):**
  - Formulário com validação monetária, preenchimento inteligente da data atual e alturas de entrada em 34px (conforme padrão de UI).
  - Tabela lateral com histórico ordenado por data decrescente, visualização de notas fiscais/comprovantes e botão de exclusão rápida (`🗑️`).
  - Totalizadores dinâmicos no topo (Total no período e quantidade de lançamentos).
- **Consolidação no Painel de Balanço Geral (`ScreenBalanco`):**
  - Integração de `calcular_balanco_mensal` com despesas reais, apurando:
    - **Faturamento Bruto:** Soma total dos pedidos fechados.
    - **Total de Despesas / NFs:** Soma dos custos operacionais no período (em `COR_VERMELHO` `#EF4444`).
    - **Lucro Líquido Real:** `(Faturamento Bruto - Total de Despesas)` com coloração dinâmica (`COR_VERDE` para lucro e `COR_VERMELHO` para prejuízo).
    - **Margem de Lucro (%):** `(Lucro Líquido / Faturamento Bruto) * 100`.
  - Novo gráfico visual de barras com distribuição de despesas por categoria (`moto_manutencao`, `combustivel`, `insumos_nf`, `fixo`, `outros`).
  - Atualização do botão `📋 Copiar Resumo` para incluir Faturamento Bruto, Total de Despesas e Lucro Líquido Consolidado.
- **Atalhos e Acessos Rápidos:**
  - Botão `💸 Despesas & NFs` no cabeçalho da `ScreenBalanco` e no header da `ScreenAdmin`.
  - Botão `💸` adicionado nas `TopBars` das telas operacionais (`Cardápio`, `Entrega`, `Pagamento`).

### 9.11. Importação em Lote via Planilhas, Modelo Automatizado e Reversão em Lote (v1.1.9)
- **Estrutura de Lote no Banco de Dados (`database/db.py`):**
  - Adição retrocompatível das colunas `importacao_lote_id TEXT` e `nome_arquivo_origem TEXT` na tabela `despesas`.
  - Criação do índice `idx_despesas_lote` para buscas, exclusões e agrupamentos atômicos em lote.
  - Implementação de `salvar_despesas_em_lote(lista_despesas, nome_arquivo)`:
    - Gera `lote_id` único baseado em `uuid.uuid4().hex[:12]`.
    - Executa inserção em transação atômica única no SQLite via `executemany`.
    - Dispara sincronização em lote assíncrona para a nuvem (`POST /rest/v1/despesas`).
  - Implementação de `reverter_importacao_lote(lote_id)`:
    - Exclui em 1 comando todas as despesas vinculadas ao `importacao_lote_id`.
    - Dispara expurgo remoto no Supabase (`DELETE /rest/v1/despesas?importacao_lote_id=eq.{lote_id}`).
    - Recalcula automaticamente o balanço e totalizadores.
  - Implementação de `listar_lotes_importacao()`:
    - Agrupa os lotes ativos com metadados de arquivo, data/hora da importação, quantidade de itens e valor total somado.
- **Serviço de Processamento de Planilhas (`services/despesas_import_service.py`):**
  - `gerar_modelo_despesas(caminho_destino)`:
    - Criação de planilha modelo estruturada `.xlsx` (com `openpyxl`) ou `.csv` (com UTF-8-BOM).
    - Cabeçalhos formatados com preenchimento em Azul Point (`#0284C7`), fontes em negrito e colunas auto-dimensionadas.
    - Exemplos comentados de despesas cobrindo manutenção de motos, combustível e notas fiscais de insumos.
  - `parse_planilha_despesas(caminho_arquivo)`:
    - Parser universal tolerante a `.xlsx`, `.xls` e `.csv` (detecção automática de separadores `,` ou `;`).
    - Validação de datas nos formatos `YYYY-MM-DD` e `DD/MM/YYYY`.
    - Normalização de categorias para chaves do sistema (`moto_manutencao`, `combustivel`, `insumos_nf`, `fixo`, `outros`).
    - Conversão monetária tolerante a padrões brasileiros (`380,50` ou `380.50` com prefixos `R$`).
    - Tratamento de linhas inválidas ou em branco com lista detalhada de alertas e avisos ao operador.
- **Interface Gráfica Integrada (`ui/screen_despesas.py`):**
  - Botão `[📥 Baixar Modelo]`: Diálogo nativo `filedialog.asksaveasfilename` para salvar o modelo em branco pronto para preenchimento.
  - Botão `[📊 Importar Planilha]`: Diálogo `filedialog.askopenfilename`, validação em tempo real e abertura de modal de confirmação:
    - Resumo claro: nome do arquivo, quantidade de lançamentos e valor total somado.
    - Caixa com rolagem contendo linhas e avisos ignorados, se houver.
    - Gravação atômica instantânea e atualização em tempo real de balanço e tabela.
  - Painel de Reversão `[↩️ Reverter Lote]`:
    - Listagem de todos os lotes de planilhas importadas com botão `[🗑️ Reverter Lote]`.
    - Modal de confirmação crítica com alerta de recálculo de balanço.
    - Exclusão instantânea do lote sem travar a interface.
  - Marcador visual `📊 [Planilha]` na descrição das despesas originadas de importação.


### 9.12. WhatsApp Web Integrado ao App (v1.2.0)
- **Módulo `ui/screen_whatsapp.py` (`ScreenWhatsApp`):**
  - Embute o WhatsApp Web (`https://web.whatsapp.com`) em uma janela nativa do Windows via **pywebview** (engine Microsoft Edge WebView2).
  - O operador escaneia o QR Code uma única vez; a sessão é persistida automaticamente pelo WebView2 (cookies mantidos entre reinicializações).
  - Abertura em thread separada (`daemon=True`) para jamais bloquear o mainloop CustomTkinter.
  - Flag global com lock (`threading.Lock`) garante que apenas 1 janela WebView esteja ativa por vez.
  - Detecta ausência do WebView2 no sistema via `winreg` e oferece diálogo de confirmação antes de tentar abrir.
  - Fallback gracioso se `pywebview` não estiver instalado: exibe modal de instrução de instalação.
  - **Funcionalidades nativas disponíveis:** Enviar e receber mensagens, fotos, vídeos e áudios — idêntico ao WhatsApp Web oficial.
- **Botão `💬 Zap` na TopBar:**
  - Adicionado parâmetro `on_whatsapp` na classe `TopBar` (`ui/components/widgets.py`).
  - Botão verde (`#16A34A`) de 68×32px posicionado ao lado do botão KDS em todas as TopBars operacionais.
  - Integrado em: `ScreenCart`, `ScreenDelivery`, `ScreenPayment` via `main.py._abrir_whatsapp()`.
- **Requisito de Sistema:**
  - `pywebview >= 5.0.0` adicionado em `requirements.txt`.
  - Windows 11: WebView2 já incluso no SO. Windows 10: pode requerer instalação manual gratuita em `microsoft.com/edge/webview2`.
  - PyInstaller: adicionar `--hidden-import webview --collect-all webview` ao `PointLanches.spec`.
- **Correção Adicional:** Botão KDS na TopBar corrigido de laranja (`#D97706`) para azul (`#1D4ED8`) em conformidade com a Regra Zero Laranja do CLAUDE.md.

### 9.13. Confirmação de Item via Tecla Enter no Modal (v1.2.0)
- **Localização:** `ui/screen_cart.py`, método `_abrir_modal_item`.
- **Comportamento Anterior:** A tecla Enter no modal de personalização de item (quantidades, adicionais, observações) não fazia nada — o operador precisava obrigatoriamente clicar com o mouse no botão `[✔ Adicionar ao Carrinho]`.
- **Novo Comportamento:** `modal.bind("<Return>", lambda e: confirmar())` vincula a tecla Enter ao modal inteiro, executando a função `confirmar()` que adiciona o item ao carrinho e fecha o modal.
- **Escopo:** A binding é aplicada ao `CTkToplevel` do modal, portanto funciona independentemente de qual widget está em foco (Entry de observação, chips de adicionais, etc.).
