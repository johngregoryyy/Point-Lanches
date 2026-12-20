# services/supabase_sync.py - Sincronização Bidirecional SQLite <-> Supabase
# =============================================================================

import json
import ssl
import threading
import time
import urllib.request
import urllib.error
import urllib.parse
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional

from services.supabase_auth import auth_manager, _get_credentials

TZ_BRASILIA = timezone(timedelta(hours=-3))

# Envio e recebimento nunca rodam juntos: sem isto o mesmo pedido podia subir duas vezes
_LOCK_SYNC = threading.RLock()

# Maior número de pedido visto na nuvem (0 = ainda não consultado ou sem login)
_ultimo_numero_nuvem = 0


def get_ultimo_numero_nuvem() -> int:
    return _ultimo_numero_nuvem


def atualizar_ultimo_numero_async(timeout: int = 4):
    """Consulta em segundo plano o último número de pedido na nuvem, para dois caixas não repetirem o número."""
    if not auth_manager.is_authenticated():
        return

    def _worker():
        global _ultimo_numero_nuvem
        try:
            resp = _fazer_requisicao("pedidos?select=numero&order=numero.desc&limit=1", timeout=timeout)
            if resp:
                _ultimo_numero_nuvem = max(_ultimo_numero_nuvem, int(resp[0].get("numero") or 0))
        except Exception:
            pass  # Sem internet: segue a numeração local

    threading.Thread(target=_worker, daemon=True).start()


def normalizar_data_iso(data_str: str) -> str:
    """Converte timestamp ISO do Supabase para formato local do SQLite (YYYY-MM-DD HH:MM:SS)."""
    if not data_str:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        if "T" in data_str:
            clean = data_str.replace("Z", "+00:00")
            dt = datetime.fromisoformat(clean)
            if dt.tzinfo is not None:
                dt = dt.astimezone(TZ_BRASILIA)
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        return data_str[:19]
    except Exception:
        return str(data_str)[:19]


def _fazer_requisicao(endpoint: str, metodo: str = "GET", dados: Any = None, timeout: int = 8, prefer: Optional[str] = None) -> Any:
    url, _ = _get_credentials()
    full_url = f"{url}/rest/v1/{endpoint}"

    for tentativa in range(2):
        headers = auth_manager.get_auth_headers()
        headers["Prefer"] = prefer if prefer else "return=representation"

        ctx = ssl._create_unverified_context()
        body = json.dumps(dados).encode("utf-8") if dados is not None else None
        req = urllib.request.Request(full_url, data=body, headers=headers, method=metodo)

        try:
            with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
                content = resp.read().decode("utf-8")
                return json.loads(content) if content else None
        except urllib.error.HTTPError as e:
            if e.code == 401 and tentativa == 0:
                # Token expirado: tenta refresh transparente e reexecuta
                if auth_manager.refresh_session(headers["Authorization"][7:]):
                    continue
            raise e
        except Exception as e:
            raise e


def _buscar_todas_as_linhas(endpoint: str, timeout: int = 8) -> List[Dict[str, Any]]:
    """GET paginado: o Supabase devolve no máximo 1000 linhas por consulta. O endpoint precisa ter 'order'."""
    linhas = []
    while True:
        pagina = _fazer_requisicao(f"{endpoint}&limit=1000&offset={len(linhas)}", timeout=timeout) or []
        linhas += pagina
        if len(pagina) < 1000:
            return linhas


def puxar_dados_do_supabase(timeout: int = 8) -> bool:
    """
    Puxa do Supabase todas as tabelas mestras (categorias, produtos, adicionais,
    taxas de tele, observações rápidas, ruas, configurações) em PARALELO e atualiza o SQLite em lote.
    Se há mudança deste PC ainda não enviada, o cardápio local é mantido.
    """
    if not auth_manager.is_authenticated():
        return False  # Sem login, vale o banco local: não ler da nuvem
    with _LOCK_SYNC:
        return _puxar_dados(timeout)


def _puxar_dados(timeout: int) -> bool:
    conn = None
    try:
        import concurrent.futures
        from database.db import get_connection, _notificar_ruas_modificadas

        def ultima_mudanca():
            r = get_connection().execute("SELECT seq FROM sqlite_sequence WHERE name='fila_sync'").fetchone()
            return r[0] if r else 0

        mudanca_antes = ultima_mudanca()

        # 1. Puxar dados da nuvem em PARALELO (7 requisições simultâneas)
        endpoints = {
            "cat": "categorias?select=*&order=ordem.asc,id.asc",
            "prod": "produtos?select=*&order=id.asc",
            "adic": "adicionais?select=*&order=id.asc",
            "taxas": "taxas_entrega?select=*&order=ordem.asc,id.asc",
            "obs": "observacoes_padrao?select=*&order=id.asc",
            "ruas": "ruas?select=*&order=nome.asc",
            "cfg": "configuracoes?select=*",
        }

        resultados = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=7) as executor:
            future_to_key = {
                executor.submit(_fazer_requisicao, ep, timeout=timeout): k
                for k, ep in endpoints.items()
            }
            for future in concurrent.futures.as_completed(future_to_key):
                k = future_to_key[future]
                try:
                    resultados[k] = future.result()
                except Exception:
                    resultados[k] = None

        cat_data   = resultados.get("cat")
        prod_data  = resultados.get("prod")
        adic_data  = resultados.get("adic")
        taxas_data = resultados.get("taxas")
        obs_data   = resultados.get("obs")
        ruas_data  = resultados.get("ruas")
        cfg_data   = resultados.get("cfg")

        # 2. Atualização atômica e em lote no SQLite (executemany)
        conn = get_connection()
        conn.execute("PRAGMA foreign_keys = OFF;")  # Só vale fora da transação
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            if ultima_mudanca() != mudanca_antes or conn.execute("SELECT 1 FROM fila_sync LIMIT 1").fetchone():
                return True  # O operador mudou algo que a nuvem ainda não tem: não sobrescrever

            # Ordem do cardápio: nuvem, depois banco local, depois em branco.
            # Lista vazia ou falha na nuvem nunca apaga o que existe no banco local.
            # Categorias e produtos só são trocados juntos, para um não ficar sem o outro.
            tem_produtos_locais = conn.execute("SELECT 1 FROM produtos LIMIT 1").fetchone() is not None
            catalogo_ok = bool(cat_data) and prod_data is not None and (bool(prod_data) or not tem_produtos_locais)

            # Carregar mapeamento compartilhado de bebidas e preservar o local
            cat_bebidas_map = {}
            if cfg_data:
                for cfg in cfg_data:
                    if cfg.get("chave") == "categorias_bebidas":
                        try:
                            cat_bebidas_map = json.loads(cfg.get("valor") or "{}")
                        except Exception:
                            pass
            try:
                local_bebidas = {row[0]: row[1] for row in conn.execute("SELECT id, eh_bebida FROM categorias").fetchall()}
            except Exception:
                local_bebidas = {}

            if catalogo_ok:
                def _resolver_eh_bebida(c):
                    cid = c["id"]
                    str_cid = str(cid)
                    if str_cid in cat_bebidas_map:
                        return int(cat_bebidas_map[str_cid])
                    if cid in cat_bebidas_map:
                        return int(cat_bebidas_map[cid])
                    if "eh_bebida" in c and c["eh_bebida"] is not None:
                        return int(c["eh_bebida"])
                    if cid in local_bebidas and local_bebidas[cid] is not None:
                        return int(local_bebidas[cid])
                    nome_lower = c.get("nome", "").lower()
                    return 1 if any(b in nome_lower for b in ["bebida", "refrigerante", "cerveja", "suco", "água", "agua"]) else 0

                conn.execute("DELETE FROM categorias;")
                conn.executemany(
                    "INSERT INTO categorias (id, nome, ordem, eh_bebida) VALUES (?, ?, ?, ?);",
                    [
                        (
                            c["id"],
                            c["nome"],
                            c.get("ordem", 0),
                            _resolver_eh_bebida(c)
                        )
                        for c in cat_data
                    ]
                )

            if catalogo_ok:
                conn.execute("DELETE FROM produtos;")
                conn.executemany(
                    "INSERT INTO produtos (id, categoria_id, nome, descricao, preco, ativo) VALUES (?, ?, ?, ?, ?, ?);",
                    [(p["id"], p["categoria_id"], p["nome"], p.get("descricao", ""), float(p["preco"]), p.get("ativo", 1)) for p in prod_data]
                )

            if adic_data:
                conn.execute("DELETE FROM adicionais;")
                conn.executemany(
                    "INSERT INTO adicionais (id, nome, preco, ativo) VALUES (?, ?, ?, ?);",
                    [(a["id"], a["nome"], float(a["preco"]), a.get("ativo", 1)) for a in adic_data]
                )

            if taxas_data:
                conn.execute("DELETE FROM taxas_entrega;")
                conn.executemany(
                    "INSERT INTO taxas_entrega (id, valor, label, ativo, ordem) VALUES (?, ?, ?, ?, ?);",
                    [(t["id"], float(t["valor"]), t["label"], t.get("ativo", 1), t.get("ordem", 0)) for t in taxas_data]
                )

            if obs_data:
                conn.execute("DELETE FROM observacoes_padrao;")
                conn.executemany(
                    "INSERT INTO observacoes_padrao (id, texto, ativo) VALUES (?, ?, ?);",
                    [(o["id"], o["texto"], o.get("ativo", 1)) for o in obs_data]
                )

            if ruas_data is not None and len(ruas_data) > 0:
                conn.execute("DELETE FROM ruas;")
                conn.executemany(
                    "INSERT INTO ruas (id, nome, ativo, bairro, taxa) VALUES (?, ?, ?, ?, ?);",
                    [(r["id"], r["nome"], r.get("ativo", 1), r.get("bairro", ""), float(r.get("taxa", 0.0) or 0.0)) for r in ruas_data]
                )

            if cfg_data is not None and len(cfg_data) > 0:
                # A impressora é de cada PC: a da nuvem só vale onde ainda não há uma configurada
                for cfg in cfg_data:
                    acao = "IGNORE" if cfg["chave"].startswith("printer_") else "REPLACE"
                    conn.execute(f"INSERT OR {acao} INTO configuracoes (chave, valor) VALUES (?, ?);", (cfg["chave"], cfg["valor"]))

            if catalogo_ok:
                # A partir daqui os ids locais são os da nuvem, e mudanças no cardápio podem ser enviadas (ver enfileirar)
                conn.execute("INSERT OR REPLACE INTO configuracoes (chave, valor) VALUES ('sync_cardapio_da_nuvem', '1')")
                conn.execute("DELETE FROM configuracoes WHERE chave='sync_baixar_cardapio'")

        _notificar_ruas_modificadas()
        return all(v is not None for v in resultados.values())
    except Exception as e:
        print(f"Aviso: Não foi possível sincronizar catálogo do Supabase: {e}")
        try:
            from services.error_logger import log_exception
            log_exception(modulo="supabase_sync", exc=e, contexto="Falha ao puxar catálogo do Supabase", tipo="SUPABASE")
        except Exception:
            pass
        return False
    finally:
        if conn is not None:
            conn.execute("PRAGMA foreign_keys = ON;")


# ── Envio: o que foi feito neste PC sobe para a nuvem ─────────────────────────

# Respostas em que vale guardar e tentar de novo. As demais recusas (400, 404, 409...) nunca vão passar
_HTTP_TENTAR_DE_NOVO = {401, 403, 408, 425, 429}

# Campo que identifica o registro em cada tabela do cardápio
_CAMPO_NOME = {"categorias": "nome", "produtos": "nome", "adicionais": "nome", "ruas": "nome",
               "taxas_entrega": "label", "observacoes_padrao": "texto"}

_recusas_registradas = set()
_reenvio_ligado = False


def _recusado(e: Exception) -> bool:
    """True se a nuvem recusou aquele registro. False se é falta de internet, login vencido ou nuvem fora do ar."""
    return isinstance(e, urllib.error.HTTPError) and e.code not in _HTTP_TENTAR_DE_NOVO and e.code < 500


def _registrar_falha(e: Exception, contexto: str, chave=None):
    """Grava a falha nos Logs. Com 'chave', só na primeira vez que ela acontece."""
    if chave is not None:
        if chave in _recusas_registradas:
            return
        _recusas_registradas.add(chave)
    if isinstance(e, urllib.error.HTTPError):
        try:
            contexto = f"{contexto} ({e.read().decode('utf-8', 'replace')[:300]})"
        except Exception:
            pass
    try:
        from services.error_logger import log_exception
        log_exception(modulo="supabase_sync", exc=e, contexto=contexto, tipo="SUPABASE")
    except Exception:
        pass


def _data_para_nuvem(data_local: str, fuso: str) -> Optional[str]:
    """'2026-12-19 20:15:00' -> '2026-12-19T20:15:00-03:00'. Sem isto a nuvem gravaria a hora do envio."""
    texto = str(data_local or "")[:19].replace("T", " ")
    try:
        datetime.strptime(texto, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return texto.replace(" ", "T") + fuso


def _instante(data: Any, fuso=timezone.utc) -> Optional[datetime]:
    try:
        dt = datetime.fromisoformat(str(data).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=fuso)
    except ValueError:
        return None


def _mesma_hora(a: Optional[datetime], b: Optional[datetime]) -> bool:
    return a is not None and b is not None and abs(a - b) <= timedelta(minutes=10)


def _blocos(lista: list, tamanho: int = 150):
    """Divide a lista para o endereço da consulta não ficar longo demais."""
    return (lista[i:i + tamanho] for i in range(0, len(lista), tamanho))


def _enviar_pedidos(timeout: int, prazo: Optional[float]) -> bool:
    """Envia os pedidos que só existem neste PC, com a data da venda. Devolve False se algum ficou para trás."""
    from database.db import get_connection, enfileirar

    conn = get_connection()
    pendentes = [dict(r) for r in conn.execute("SELECT * FROM pedidos WHERE supabase_id IS NULL ORDER BY id").fetchall()]
    if not pendentes:
        return True

    # Pedido que chegou à nuvem, mas cuja resposta se perdeu, é só vinculado. Nunca sobe de novo
    na_nuvem = []
    for bloco in _blocos(sorted({int(p["numero"] or 0) for p in pendentes})):
        na_nuvem += _buscar_todas_as_linhas(
            f"pedidos?select=id,numero,total,endereco_rua,criado_em&numero=in.({','.join(map(str, bloco))})&order=id.asc", timeout)
    vinculados = {r[0] for r in conn.execute("SELECT supabase_id FROM pedidos WHERE supabase_id IS NOT NULL").fetchall()}

    tudo_enviado = True
    for ped in pendentes:
        if prazo and time.monotonic() > prazo:
            return False
        atual = conn.execute("SELECT supabase_id FROM pedidos WHERE id=?", (ped["id"],)).fetchone()
        if not atual or atual["supabase_id"]:
            continue  # Excluído ou enviado enquanto os outros subiam

        total = float(ped["total"] or 0)
        rua = (ped["endereco_rua"] or "").strip().lower()
        hora = _instante(ped["criado_em"], TZ_BRASILIA)
        id_nuvem = next((
            r["id"] for r in na_nuvem
            if r["id"] not in vinculados and r["numero"] == ped["numero"]
            and abs(float(r["total"] or 0) - total) < 0.05
            and (r["endereco_rua"] or "").strip().lower() == rua
            and _mesma_hora(hora, _instante(r["criado_em"]))
        ), None)

        if id_nuvem is None:
            textos = ("cliente_nome", "cliente_fone", "endereco_rua", "endereco_num", "endereco_comp",
                      "endereco_bairro", "endereco_ref", "forma_pgto")
            payload = {c: ped.get(c) or "" for c in textos}
            payload.update({c: float(ped.get(c) or 0) for c in ("subtotal", "taxa_entrega", "total", "valor_pago", "troco")})
            payload.update(numero=int(ped["numero"] or 0), status=ped.get("status") or "fechado",
                           status_preparo=ped.get("status_preparo") or "pendente")
            data = _data_para_nuvem(ped["criado_em"], "-03:00")
            if data:
                payload["criado_em"] = data
            try:
                id_nuvem = _fazer_requisicao("pedidos", metodo="POST", dados=[payload], timeout=timeout)[0]["id"]
            except Exception as e:
                if not _recusado(e):
                    raise
                _registrar_falha(e, f"Pedido #{ped['numero']} recusado pela nuvem", ("pedido", ped["id"]))
                tudo_enviado = False
                continue
        vinculados.add(id_nuvem)

        # O vínculo e os itens são gravados juntos: se o app fechar aqui, os itens sobem depois
        with conn:
            itens = [{
                "pedido_id": id_nuvem,
                "produto_id": None,  # O cardápio da nuvem pode não ter mais esse produto
                "nome": it["nome"], "preco_unit": float(it["preco_unit"] or 0), "quantidade": int(it["quantidade"] or 1),
                "observacao": it["observacao"] or "", "categoria": it["categoria"] or "",
            } for it in conn.execute("SELECT * FROM itens_pedido WHERE pedido_id=? ORDER BY id", (ped["id"],)).fetchall()]
            if conn.execute("UPDATE pedidos SET supabase_id=? WHERE id=?", (id_nuvem, ped["id"])).rowcount == 0:
                enfileirar(conn, "pedidos", "DELETE", query=f"id=eq.{id_nuvem}")  # Excluído durante o envio
            elif itens:
                enfileirar(conn, "itens_pedido", "POST", itens, query=f"pedido_id=eq.{id_nuvem}")
    return tudo_enviado


def _chave_despesa(d) -> tuple:
    return (str(d["tipo_categoria"] or ""), str(d["descricao"] or ""), str(d["numero_nf"] or ""), round(float(d["valor"] or 0), 2),
            str(d["data_pagamento"] or "")[:10], str(d["importacao_lote_id"] or ""))


def _enviar_despesas(timeout: int) -> bool:
    """Envia as despesas que só existem neste PC e guarda o id da nuvem em cada uma."""
    from database.db import get_connection, enfileirar

    conn = get_connection()
    pendentes = [dict(r) for r in conn.execute("SELECT * FROM despesas WHERE supabase_id IS NULL ORDER BY id").fetchall()]
    if not pendentes:
        return True
    usados = {str(r[0]) for r in conn.execute("SELECT supabase_id FROM despesas WHERE supabase_id IS NOT NULL").fetchall()}

    def vincular(linhas_nuvem, lista):
        """Grava o id da nuvem em cada despesa da lista. Devolve as que não foram encontradas."""
        sobraram = []
        with conn:
            for d in lista:
                hora = _instante(d["criado_em"])
                achada = next((r for r in linhas_nuvem if str(r["id"]) not in usados and _chave_despesa(r) == _chave_despesa(d)
                               and _mesma_hora(hora, _instante(r["criado_em"]))), None)
                if achada is None:
                    sobraram.append(d)
                    continue
                usados.add(str(achada["id"]))
                if conn.execute("UPDATE despesas SET supabase_id=? WHERE id=?", (str(achada["id"]), d["id"])).rowcount == 0:
                    enfileirar(conn, "despesas", "DELETE", query=f"id=eq.{achada['id']}")  # Excluída durante o envio
        return sobraram

    def enviar(lista):
        payload = []
        for d in lista:
            linha = {c: d[c] or "" for c in ("tipo_categoria", "descricao", "numero_nf", "data_pagamento", "observacoes")}
            linha.update(valor=float(d["valor"] or 0), importacao_lote_id=d["importacao_lote_id"],
                         nome_arquivo_origem=d["nome_arquivo_origem"],
                         criado_em=_data_para_nuvem(d["criado_em"], "+00:00") or datetime.now(timezone.utc).isoformat())
            payload.append(linha)
        try:
            return not vincular(_fazer_requisicao("despesas", metodo="POST", dados=payload, timeout=timeout) or [], lista)
        except Exception as e:
            if not _recusado(e):
                raise
            if len(lista) > 1:  # Uma linha ruim derruba o bloco todo: tenta uma por uma
                return all([enviar([d]) for d in lista])
            _registrar_falha(e, f"Despesa '{lista[0]['descricao']}' recusada pela nuvem", ("despesa", lista[0]["id"]))
            return False

    faltam = vincular(_buscar_todas_as_linhas("despesas?select=*&order=id.asc", timeout), pendentes)
    return all([enviar(bloco) for bloco in _blocos(faltam)])


def _enviar_fila(timeout: int, prazo: Optional[float]) -> bool:
    """Envia, na ordem em que foram feitas, as mudanças guardadas em fila_sync. Cada uma só sai da fila depois de aceita."""
    from database.db import get_connection

    conn = get_connection()
    tudo_enviado = True
    while True:
        if prazo and time.monotonic() > prazo:
            return False
        item = conn.execute("SELECT * FROM fila_sync ORDER BY id LIMIT 1").fetchone()
        if item is None:
            return tudo_enviado
        try:
            _enviar_item_da_fila(conn, item, timeout)
        except Exception as e:
            if not _recusado(e):
                raise
            # Não adianta insistir: fica registrado nos Logs e vale o que está na nuvem
            _registrar_falha(e, f"Mudança recusada pela nuvem: {item['metodo']} {item['tabela']} {item['query']} {item['dados']}")
            tudo_enviado = False
        with conn:
            conn.execute("DELETE FROM fila_sync WHERE id=?", (item["id"],))


def _enviar_item_da_fila(conn, item, timeout: int):
    tabela, metodo, query = item["tabela"], item["metodo"], item["query"]
    dados = json.loads(item["dados"]) if item["dados"] else None

    if tabela == "categorias_bebidas":
        # O mapa é um só para todos os PCs: muda apenas as categorias alteradas aqui
        resp = _fazer_requisicao("configuracoes?select=valor&chave=eq.categorias_bebidas", timeout=timeout)
        mapa = json.loads(resp[0]["valor"] or "{}") if resp else {}
        mapa.update(dados)
        mapa = {k: v for k, v in mapa.items() if v is not None}
        _fazer_requisicao("configuracoes?on_conflict=chave", metodo="POST", timeout=timeout,
                          dados={"chave": "categorias_bebidas", "valor": json.dumps(mapa)},
                          prefer="resolution=merge-duplicates,return=representation")
        return

    if tabela == "itens_pedido" and metodo == "POST":
        if _fazer_requisicao(f"itens_pedido?select=id&{query}&limit=1", timeout=timeout):
            return  # Já tinham subido; só a resposta se perdeu
        query = ""

    try:
        _fazer_requisicao(f"{tabela}?{query}" if query else tabela, metodo=metodo, dados=dados, timeout=timeout)
    except urllib.error.HTTPError as e:
        if e.code != 409 or metodo != "POST" or tabela not in _CAMPO_NOME:
            raise
        _resolver_id_repetido(conn, tabela, dados, timeout)


def _resolver_id_repetido(conn, tabela: str, dados: dict, timeout: int):
    """Outro PC já criou um registro com este id (ou com este nome): usa o da nuvem ou cria com o próximo id livre."""
    campo, id_antigo = _CAMPO_NOME[tabela], dados["id"]
    mesmo = _fazer_requisicao(f"{tabela}?select=*&id=eq.{id_antigo}", timeout=timeout)
    if mesmo and mesmo[0][campo] == dados[campo]:
        return  # Já tinha subido; só a resposta se perdeu
    igual = []
    if tabela in ("categorias", "ruas"):  # Nome único na nuvem
        igual = _fazer_requisicao(f"{tabela}?select=id&nome=eq.{urllib.parse.quote(dados['nome'], safe='')}", timeout=timeout)
    if igual:
        id_novo = igual[0]["id"]
    else:
        ultimo = _fazer_requisicao(f"{tabela}?select=id&order=id.desc&limit=1", timeout=timeout)
        id_novo = max(ultimo[0]["id"] if ultimo else 0, id_antigo) + 1
        _fazer_requisicao(tabela, metodo="POST", dados={**dados, "id": id_novo}, timeout=timeout)

    # As próximas mudanças da fila sobre este registro passam a apontar para o id novo
    with conn:
        for r in conn.execute("SELECT * FROM fila_sync ORDER BY id").fetchall():
            q, d = r["query"], json.loads(r["dados"]) if r["dados"] else None
            if r["tabela"] == tabela and q == f"id=eq.{id_antigo}":
                q = f"id=eq.{id_novo}"
            elif tabela == "categorias" and r["tabela"] == "produtos" and d and d.get("categoria_id") == id_antigo:
                d["categoria_id"] = id_novo
            elif tabela == "categorias" and r["tabela"] == "categorias_bebidas" and str(id_antigo) in d:
                d[str(id_novo)] = d.pop(str(id_antigo))
            else:
                continue
            conn.execute("UPDATE fila_sync SET query=?, dados=? WHERE id=?", (q, json.dumps(d) if d is not None else None, r["id"]))
        conn.execute("INSERT OR REPLACE INTO configuracoes (chave, valor) VALUES ('sync_baixar_cardapio', '1')")


def _enviar_tudo(timeout: int, prazo: Optional[float] = None) -> bool:
    """Pedidos, despesas e mudanças guardadas. Lança exceção se não há internet ou o login venceu."""
    ok = _enviar_pedidos(timeout, prazo)
    ok = _enviar_despesas(timeout) and ok
    return _enviar_fila(timeout, prazo) and ok


def tem_pendencias() -> bool:
    from database.db import get_connection
    return bool(get_connection().execute(
        "SELECT EXISTS(SELECT 1 FROM pedidos WHERE supabase_id IS NULL) OR EXISTS(SELECT 1 FROM despesas WHERE supabase_id IS NULL) "
        "OR EXISTS(SELECT 1 FROM fila_sync)").fetchone()[0])


def enviar_pendencias(timeout: int = 8, segundos: Optional[int] = None) -> bool:
    """
    Envia o que está guardado neste PC, sem baixar nada. Com 'segundos', para quando o tempo acaba.
    O que não subir continua guardado para a próxima vez.
    """
    if not auth_manager.is_authenticated():
        return False
    prazo = time.monotonic() + segundos if segundos else None
    if not _LOCK_SYNC.acquire(timeout=segundos or -1):
        return False
    try:
        ok = _enviar_tudo(timeout, prazo)
        from database.db import get_config
        if get_config("sync_baixar_cardapio") == "1":
            puxar_dados_do_supabase(timeout)  # Algum id mudou na nuvem: o cardápio local precisa acompanhar
        return ok
    except Exception as e:
        print(f"Aviso: envio adiado, fica guardado neste PC: {e}")
        return False
    finally:
        _LOCK_SYNC.release()


def enviar_pendencias_async():
    """Chamado depois de cada venda ou alteração. Não trava o caixa."""
    threading.Thread(target=enviar_pendencias, daemon=True).start()


def iniciar_reenvio_automatico(intervalo: int = 180):
    """Enquanto o app está aberto, tenta de tempos em tempos o que ficou guardado (por exemplo, quando a internet volta)."""
    global _reenvio_ligado
    if _reenvio_ligado:
        return
    _reenvio_ligado = True

    def _worker():
        while True:
            time.sleep(intervalo)
            try:
                if auth_manager.is_authenticated() and tem_pendencias():
                    enviar_pendencias()
            except Exception as e:
                print(f"Aviso no reenvio automático: {e}")

    threading.Thread(target=_worker, daemon=True).start()


# ── Recebimento: a nuvem é a versão mais atualizada ───────────────────────────

def _ids_excluidos_na_nuvem(tabela: str, locais: set, remotos: set, timeout: int) -> list:
    """
    Ids que este PC tem e a nuvem não tem mais. Confere cada um antes de devolver e, por segurança,
    não devolve nada se a nuvem veio vazia ou se faltam registros demais.
    """
    faltam = sorted(locais - remotos)
    if not faltam or not remotos:
        return []
    if len(faltam) > max(20, len(locais) // 10):
        _registrar_falha(RuntimeError(f"{len(faltam)} de {len(locais)} registros de {tabela} não estão na nuvem"),
                         "Exclusão em massa ignorada por segurança", ("massa", tabela, len(faltam)))
        return []
    ainda_existem = set()
    for bloco in _blocos(faltam):
        ainda_existem |= {str(r["id"]) for r in _fazer_requisicao(f"{tabela}?select=id&id=in.({','.join(map(str, bloco))})", timeout=timeout)}
    return [i for i in faltam if str(i) not in ainda_existem]


def _baixar_pedidos(timeout: int):
    """Traz os pedidos que faltam neste PC e tira os que foram excluídos na nuvem. Pedido ainda não enviado nunca é tocado."""
    from database.db import get_connection

    remotos = _buscar_todas_as_linhas("pedidos?select=*&order=id.asc", timeout=timeout)
    conn = get_connection()
    locais = {r[0] for r in conn.execute("SELECT supabase_id FROM pedidos WHERE supabase_id IS NOT NULL").fetchall()}
    excluidos = _ids_excluidos_na_nuvem("pedidos", locais, {r["id"] for r in remotos}, timeout)

    with conn:
        conn.execute("BEGIN IMMEDIATE")
        # O mesmo pedido baixado duas vezes por versões antigas: fica um só
        repetidos = [r[0] for r in conn.execute("""
            SELECT p.id FROM pedidos p JOIN pedidos o ON o.supabase_id = p.supabase_id AND o.id < p.id
             AND o.numero = p.numero AND o.total = p.total AND o.criado_em = p.criado_em""").fetchall()]
        for id_nuvem in excluidos:
            repetidos += [r[0] for r in conn.execute("SELECT id FROM pedidos WHERE supabase_id=?", (id_nuvem,)).fetchall()]
        for id_local in repetidos:
            conn.execute("DELETE FROM itens_pedido WHERE pedido_id=?", (id_local,))
            conn.execute("DELETE FROM pedidos WHERE id=?", (id_local,))

        # Excluído aqui enquanto a lista baixava: não volta
        a_excluir = {r[0] for r in conn.execute("SELECT query FROM fila_sync WHERE tabela='pedidos' AND metodo='DELETE'").fetchall()}
        textos = ("cliente_nome", "cliente_fone", "endereco_rua", "endereco_num", "endereco_comp", "endereco_bairro", "endereco_ref", "forma_pgto")
        valores = ("subtotal", "taxa_entrega", "total", "valor_pago", "troco")
        colunas = ("numero", *textos, *valores, "status", "status_preparo", "criado_em", "supabase_id")
        conn.executemany(
            f"INSERT INTO pedidos ({','.join(colunas)}) SELECT {','.join('?' * len(colunas))} "
            "WHERE NOT EXISTS (SELECT 1 FROM pedidos WHERE supabase_id=?)",
            [(r.get("numero") or 0, *(r.get(c) or "" for c in textos), *(float(r.get(c) or 0) for c in valores),
              r.get("status") or "fechado", r.get("status_preparo") or "pendente", normalizar_data_iso(r.get("criado_em")), r["id"], r["id"])
             for r in remotos if r["id"] not in locais and f"id=eq.{r['id']}" not in a_excluir]
        )

    # Itens dos pedidos que ainda estão sem eles (recém-baixados ou de uma sincronização interrompida)
    sem_itens = {r["supabase_id"]: r["id"] for r in conn.execute(
        "SELECT id, supabase_id FROM pedidos WHERE supabase_id IS NOT NULL AND id NOT IN (SELECT pedido_id FROM itens_pedido)").fetchall()}
    for bloco in _blocos(sorted(sem_itens)):
        itens = _buscar_todas_as_linhas(f"itens_pedido?select=*&pedido_id=in.({','.join(map(str, bloco))})&order=id.asc", timeout=timeout)
        with conn:
            conn.executemany(
                "INSERT INTO itens_pedido (pedido_id, nome, preco_unit, quantidade, observacao, categoria) "
                "SELECT ?,?,?,?,?,? WHERE EXISTS (SELECT 1 FROM pedidos WHERE id=?)",
                [(sem_itens[i["pedido_id"]], i.get("nome") or "", float(i.get("preco_unit") or 0), int(i.get("quantidade") or 1),
                  i.get("observacao") or "", i.get("categoria") or "", sem_itens[i["pedido_id"]]) for i in itens]
            )


def _baixar_despesas(timeout: int):
    """Traz as despesas lançadas em outros PCs e tira as que foram excluídas na nuvem."""
    from database.db import get_connection

    remotas = _buscar_todas_as_linhas("despesas?select=*&order=id.asc", timeout=timeout)
    conn = get_connection()
    locais = {str(r[0]) for r in conn.execute("SELECT supabase_id FROM despesas WHERE supabase_id IS NOT NULL").fetchall()}
    excluidas = _ids_excluidos_na_nuvem("despesas", locais, {str(r["id"]) for r in remotas}, timeout)

    with conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.executemany("DELETE FROM despesas WHERE supabase_id=?", [(i,) for i in excluidas])
        fila = {r[0] for r in conn.execute("SELECT query FROM fila_sync WHERE tabela='despesas' AND metodo='DELETE'").fetchall()}
        for r in remotas:
            if str(r["id"]) in locais or f"id=eq.{r['id']}" in fila or f"importacao_lote_id=eq.{r.get('importacao_lote_id')}" in fila:
                continue
            criado = _instante(r.get("criado_em")) or datetime.now(timezone.utc)
            conn.execute(
                "INSERT INTO despesas (tipo_categoria, descricao, numero_nf, valor, data_pagamento, observacoes, importacao_lote_id, "
                "nome_arquivo_origem, criado_em, supabase_id) SELECT ?,?,?,?,?,?,?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM despesas WHERE supabase_id=?)",
                (r.get("tipo_categoria") or "outros", r.get("descricao") or "", r.get("numero_nf") or "", float(r.get("valor") or 0),
                 str(r.get("data_pagamento") or "")[:10], r.get("observacoes") or "", r.get("importacao_lote_id"), r.get("nome_arquivo_origem"),
                 criado.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), str(r["id"]), str(r["id"])))


def sincronizar_pedidos_com_supabase(timeout: int = 8) -> bool:
    """Envia o que está guardado neste PC e traz os pedidos da nuvem. Uma execução por vez (ver _LOCK_SYNC)."""
    if not auth_manager.is_authenticated():
        return False  # Sem login, vale o banco local: não ler da nuvem
    with _LOCK_SYNC:
        try:
            ok = _enviar_tudo(timeout)
            _baixar_pedidos(timeout)
            return ok
        except Exception as e:
            print(f"Aviso ao sincronizar pedidos com Supabase: {e}")
            _registrar_falha(e, "Falha na sincronização de pedidos")
            return False


def sincronizar_log_supabase_async(log_id: int, log_data: Dict[str, Any]):
    """Envia o log de erro para o Supabase em segundo plano com fallback transparente."""
    def _worker():
        try:
            from database.db import get_connection

            payload = {
                "tipo": log_data.get("tipo", "ERRO"),
                "modulo": log_data.get("modulo", ""),
                "mensagem": str(log_data.get("mensagem", ""))[:500],
                "detalhes": str(log_data.get("detalhes", ""))[:4000],
                "versao_app": str(log_data.get("versao_app", "1.1.6"))
            }

            try:
                resp = _fazer_requisicao("logs_erro", metodo="POST", dados=[payload], timeout=5)
                if resp and len(resp) > 0:
                    supa_id = resp[0].get("id")
                    if supa_id:
                        with get_connection() as conn:
                            conn.execute("UPDATE logs_erro SET supabase_id=? WHERE id=?", (supa_id, log_id))
                            conn.commit()
                        return
            except urllib.error.HTTPError as he:
                if he.code == 404:
                    # Tabela logs_erro ainda não criada no Supabase Dashboard
                    # Fallback de contingência: grava na tabela configuracoes
                    try:
                        cfg_payload = {
                            "chave": "ultimo_log_erro",
                            "valor": json.dumps(payload, ensure_ascii=False)
                        }
                        _fazer_requisicao("configuracoes", metodo="POST", dados=[cfg_payload], timeout=4)
                    except Exception:
                        pass
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


def sincronizar_logs_pendentes_supabase(timeout: int = 5):
    """Envia logs de erro locais ainda não sincronizados para o Supabase."""
    try:
        from database.db import get_connection

        with get_connection() as conn:
            pendentes = conn.execute("SELECT * FROM logs_erro WHERE supabase_id IS NULL ORDER BY id ASC LIMIT 50").fetchall()
            for row in pendentes:
                r = dict(row)
                payload = {
                    "tipo": r.get("tipo", "ERRO"),
                    "modulo": r.get("modulo", ""),
                    "mensagem": str(r.get("mensagem", ""))[:500],
                    "detalhes": str(r.get("detalhes", ""))[:4000],
                    "versao_app": str(r.get("versao_app", "1.1.6"))
                }
                try:
                    resp = _fazer_requisicao("logs_erro", metodo="POST", dados=[payload], timeout=timeout)
                    if resp and len(resp) > 0:
                        supa_id = resp[0].get("id")
                        if supa_id:
                            conn.execute("UPDATE logs_erro SET supabase_id=? WHERE id=?", (supa_id, r["id"]))
                except urllib.error.HTTPError as he:
                    if he.code == 404:
                        break  # Tabela logs_erro ainda não criada no Supabase
                except Exception:
                    pass
            conn.commit()
    except Exception:
        pass


def sincronizar_tudo_com_supabase(timeout: int = 8) -> bool:
    """
    Sincronização completa: envia o que está guardado neste PC e depois baixa pedidos, despesas e cardápio.
    Só devolve True se tudo foi enviado e recebido.
    """
    if not auth_manager.is_authenticated():
        return False  # Sem login, vale o banco local: não ler da nuvem
    with _LOCK_SYNC:
        try:
            ok = _enviar_tudo(timeout)
            _baixar_pedidos(timeout)
            _baixar_despesas(timeout)
        except Exception as e:
            print(f"Erro na sincronização completa: {e}")
            _registrar_falha(e, "Falha na sincronização")
            return False
        ok = puxar_dados_do_supabase(timeout=timeout) and ok
        sincronizar_logs_pendentes_supabase(timeout=timeout)
        return ok
