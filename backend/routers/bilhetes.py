import sqlite3
import json
import logging
from flask import Blueprint, request, jsonify
from ..database import get_db_connection
from ..services.stats import calcular_roi, gerar_bilhete_do_dia, fetch_placares_finais, avaliar_selecao

logger = logging.getLogger(__name__)
bilhetes_bp = Blueprint('bilhetes', __name__, url_prefix='/api/bilhetes')

def sanitize_username(raw) -> str:
    """Valida e higieniza o identificador de usuário."""
    if not raw or not isinstance(raw, str):
        return ""
    cleaned = raw.strip()
    if len(cleaned) == 0 or len(cleaned) > 50:
        return ""
    return cleaned

def calcular_saldo_usuario(cursor, username: str) -> tuple[float, float]:
    """Retorna (saldo_atual, banca_inicial) baseado no histórico do usuário."""
    cursor.execute("SELECT banca_inicial FROM usuarios WHERE username = ?", (username,))
    u_row = cursor.fetchone()
    banca_inicial = u_row['banca_inicial'] if u_row else 1000.0

    cursor.execute("SELECT status, valor_apostado, retorno_potencial FROM bilhetes WHERE username = ?", (username,))
    rows = cursor.fetchall()

    valor_total_apostado = 0.0
    retorno_total = 0.0
    for b in rows:
        status = b["status"]
        if status != 'PENDENTE':
            valor_total_apostado += b["valor_apostado"]
            if status == 'GREEN':
                retorno_total += b["retorno_potencial"]

    saldo_atual = banca_inicial - valor_total_apostado + retorno_total
    return round(saldo_atual, 2), round(banca_inicial, 2)

@bilhetes_bp.route('/checar-resultados', methods=['POST'])
def checar_resultados():
    """Consulta os placares finais dos jogos do dia e resolve automaticamente
    os bilhetes PENDENTES para GREEN (todas as seleções bateram) ou RED (alguma
    seleção perdeu)."""
    try:
        data = request.get_json(silent=True) or {}
        username = sanitize_username(data.get('username'))
        if not username:
            return jsonify({"detail": "Nome de usuário é obrigatório."}), 400

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM bilhetes WHERE username = ? AND status = 'PENDENTE'", (username,))
        bilhetes_rows = cursor.fetchall()

        placares = fetch_placares_finais()

        atualizados = []
        for b in bilhetes_rows:
            cursor.execute("SELECT * FROM jogos WHERE bilhete_id = ?", (b["id"],))
            jogos = [dict(j) for j in cursor.fetchall()]

            resolvidos = 0
            perdeu = False
            for j in jogos:
                placar = placares.get((j["time_casa"], j["time_fora"]))
                if placar is None:
                    continue  # jogo ainda não finalizado
                resolvidos += 1
                if not avaliar_selecao(j["mercado"], placar):
                    perdeu = True

            if resolvidos == 0:
                continue

            if perdeu:
                novo_status = "RED"
            elif resolvidos == len(jogos):
                novo_status = "GREEN"
            else:
                continue

            cursor.execute("UPDATE bilhetes SET status = ? WHERE id = ? AND username = ?", (novo_status, b["id"], username))
            atualizados.append({
                "id": b["id"],
                "perfil": b["perfil"],
                "status": novo_status,
                "jogos_resolvidos": resolvidos,
                "total_jogos": len(jogos),
            })

        conn.commit()
        conn.close()
        return jsonify({
            "success": True,
            "atualizados": len(atualizados),
            "bilhetes": atualizados,
            "placares_encontrados": len(placares),
        }), 200
    except Exception as e:
        logger.error(f"Erro no POST /checar-resultados: {e}", exc_info=True)
        return jsonify({"detail": "Falha ao consultar os placares dos jogos no momento."}), 500

@bilhetes_bp.route('/', methods=['GET'])
def get_bilhetes():
    """Retorna todos os bilhetes do usuário informado."""
    username = sanitize_username(request.args.get('username'))
    if not username:
        return jsonify({"detail": "Nome de usuário é obrigatório."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM bilhetes WHERE username = ? ORDER BY id DESC", (username,))
    rows = cursor.fetchall()

    bilhetes = []
    for r in rows:
        b_dict = dict(r)
        cursor.execute("SELECT * FROM jogos WHERE bilhete_id = ?", (b_dict["id"],))
        b_dict["jogos"] = [dict(j) for j in cursor.fetchall()]
        bilhetes.append(b_dict)

    conn.close()
    return jsonify(bilhetes), 200

@bilhetes_bp.route('/gerar', methods=['POST'])
def generate_and_save_bilhete():
    """Gera bilhetes baseados nas cotações do dia e valida limites e saldo da banca."""
    conn = None
    try:
        data = request.get_json(silent=True) or {}
        username = sanitize_username(data.get('username'))
        if not username:
            return jsonify({"detail": "Nome de usuário é obrigatório."}), 400

        # Validação estrita de valor apostado
        try:
            valor_apostado = float(data.get('valor_apostado', 50.0))
            if valor_apostado <= 0 or valor_apostado > 50000.0 or valor_apostado != valor_apostado:
                return jsonify({"detail": "Valor apostado deve ser entre R$ 0,01 e R$ 50.000,00."}), 400
        except (ValueError, TypeError):
            return jsonify({"detail": "Valor apostado numérico inválido."}), 400

        # Validação de quantidade de jogos
        try:
            qtd_jogos = int(data.get('qtd_jogos', 5))
            if qtd_jogos < 1 or qtd_jogos > 20:
                qtd_jogos = 5
        except (ValueError, TypeError):
            qtd_jogos = 5

        conn = get_db_connection()
        cursor = conn.cursor()

        # Garante registro do usuário se inexistente
        cursor.execute("INSERT OR IGNORE INTO usuarios (username, banca_inicial, saldo_atual) VALUES (?, 1000.0, 1000.0)", (username,))
        conn.commit()

        # Checagem de saldo antes de permitir aposta
        saldo_atual, _ = calcular_saldo_usuario(cursor, username)
        if saldo_atual < valor_apostado:
            conn.close()
            return jsonify({
                "detail": f"Saldo insuficiente para esta aposta. Saldo atual: R$ {saldo_atual:.2f}"
            }), 400

        # Gerar bilhetes para cada perfil
        perfis = ['conservador', 'moderado', 'agressivo']
        bilhetes_gerados = []

        for perfil in perfis:
            jogos = gerar_bilhete_do_dia(qtd_jogos, perfil)
            if not jogos:
                continue

            odd_total = 1.0
            for j in jogos:
                odd_total *= j["odd"]

            odd_total = round(odd_total, 2)
            retorno_potencial = round(valor_apostado * odd_total, 2)

            cursor.execute('''
                INSERT INTO bilhetes (username, valor_apostado, odd_total, retorno_potencial, status, perfil, created_at)
                VALUES (?, ?, ?, ?, 'PENDENTE', ?, CURRENT_TIMESTAMP)
            ''', (username, valor_apostado, odd_total, retorno_potencial, perfil))
            bilhete_id = cursor.lastrowid

            for j in jogos:
                cursor.execute('''
                    INSERT INTO jogos (bilhete_id, time_casa, time_fora, mercado, odd, probabilidade)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (bilhete_id, j["time_casa"], j["time_fora"], j["mercado"], j["odd"], j["probabilidade"]))

            bilhetes_gerados.append({
                "id": bilhete_id,
                "username": username,
                "perfil": perfil,
                "valor_apostado": valor_apostado,
                "odd_total": odd_total,
                "retorno_potencial": retorno_potencial,
                "status": "PENDENTE",
                "jogos": jogos
            })

        conn.commit()
        conn.close()

        if not bilhetes_gerados:
            return jsonify({"detail": "Nenhum bilhete pôde ser gerado no momento. Tente novamente mais tarde."}), 400

        return jsonify({"bilhetes": bilhetes_gerados}), 201

    except Exception as e:
        if conn:
            conn.rollback()
            conn.close()
        logger.error(f"Erro no POST /gerar: {e}", exc_info=True)
        return jsonify({"detail": "Falha ao processar as cotações e gerar os bilhetes."}), 500

@bilhetes_bp.route('/<int:bilhete_id>/status', methods=['PATCH'])
def update_status(bilhete_id):
    """Atualiza o status de um bilhete com validação de titularidade (Proteção BOLA/IDOR)."""
    data = request.get_json(silent=True) or {}
    username = sanitize_username(data.get('username') or request.args.get('username'))
    if not username:
        return jsonify({"detail": "Usuário não autenticado ou não informado."}), 401

    status = data.get('status')
    if status not in ['GREEN', 'RED']:
        return jsonify({"detail": "Status inválido. Permitidos: GREEN, RED."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    # Validação de titularidade: só altera se pertencer ao usuário
    cursor.execute("UPDATE bilhetes SET status = ? WHERE id = ? AND username = ?", (status, bilhete_id, username))

    if cursor.rowcount == 0:
        conn.close()
        return jsonify({"detail": "Bilhete não encontrado ou você não tem permissão para alterá-lo."}), 404

    conn.commit()
    conn.close()
    return jsonify({"success": True, "id": bilhete_id, "status": status}), 200

@bilhetes_bp.route('/dashboard/banca', methods=['POST'])
def definir_banca():
    """Endpoint dedicado para definir ou atualizar a banca inicial do usuário."""
    data = request.get_json(silent=True) or {}
    username = sanitize_username(data.get('username'))
    if not username:
        return jsonify({"detail": "Nome de usuário é obrigatório."}), 400

    try:
        banca_inicial = float(data.get('banca_inicial', 0.0))
        if banca_inicial <= 0 or banca_inicial > 10000000.0 or banca_inicial != banca_inicial:
            return jsonify({"detail": "Valor de banca inicial deve ser entre R$ 1,00 e R$ 10.000.000,00."}), 400
    except (ValueError, TypeError):
        return jsonify({"detail": "Valor numérico de banca inválido."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO usuarios (username, banca_inicial, saldo_atual) 
        VALUES (?, ?, ?) 
        ON CONFLICT(username) DO UPDATE SET banca_inicial=?
    """, (username, banca_inicial, banca_inicial, banca_inicial))
    conn.commit()
    conn.close()

    return jsonify({"success": True, "username": username, "banca_inicial": round(banca_inicial, 2)}), 200

@bilhetes_bp.route('/dashboard/stats', methods=['GET'])
def get_dashboard_stats():
    """Retorna estatísticas consolidadas da banca e operações do usuário."""
    username = sanitize_username(request.args.get('username'))
    if not username:
        return jsonify({"detail": "Nome de usuário é obrigatório."}), 400

    banca_inicial_param = request.args.get('banca_inicial', None, type=float)

    conn = get_db_connection()
    cursor = conn.cursor()

    # Suporte retrocompatível para ajuste de banca via query param se validado
    if banca_inicial_param is not None and 0 < banca_inicial_param <= 10000000.0:
        cursor.execute("""
            INSERT INTO usuarios (username, banca_inicial, saldo_atual) 
            VALUES (?, ?, ?) 
            ON CONFLICT(username) DO UPDATE SET banca_inicial=?
        """, (username, banca_inicial_param, banca_inicial_param, banca_inicial_param))
        conn.commit()

    cursor.execute("SELECT banca_inicial FROM usuarios WHERE username = ?", (username,))
    u_row = cursor.fetchone()
    banca_inicial = u_row['banca_inicial'] if u_row else 1000.0

    cursor.execute("SELECT status, valor_apostado, retorno_potencial FROM bilhetes WHERE username = ?", (username,))
    rows = cursor.fetchall()
    conn.close()

    valor_total_apostado = 0.0
    retorno_total = 0.0
    bilhetes_green = 0
    bilhetes_red = 0
    total_finalizados = 0

    for b in rows:
        status = b["status"]
        if status != 'PENDENTE':
            valor_total_apostado += b["valor_apostado"]
            total_finalizados += 1
            if status == 'GREEN':
                retorno_total += b["retorno_potencial"]
                bilhetes_green += 1
            elif status == 'RED':
                bilhetes_red += 1

    saldo_atual = banca_inicial - valor_total_apostado + retorno_total
    roi = calcular_roi(valor_total_apostado, retorno_total)
    taxa_acerto = (bilhetes_green / total_finalizados * 100.0) if total_finalizados > 0 else 0.0

    return jsonify({
        "saldo_atual": round(saldo_atual, 2),
        "roi_percentage": round(roi, 2),
        "taxa_acerto": round(taxa_acerto, 2),
        "bilhetes_green": bilhetes_green,
        "bilhetes_red": bilhetes_red,
        "banca_inicial": round(banca_inicial, 2)
    }), 200

@bilhetes_bp.route('/<int:bilhete_id>', methods=['DELETE'])
def delete_bilhete(bilhete_id):
    """Exclui um bilhete permanentemente com verificação de titularidade (Proteção BOLA/IDOR)."""
    username = sanitize_username(request.args.get('username') or (request.get_json(silent=True) or {}).get('username'))
    if not username:
        return jsonify({"detail": "Usuário não autenticado ou não informado."}), 401

    conn = get_db_connection()
    cursor = conn.cursor()

    # Validação de titularidade: garante que o bilhete pertence ao usuário
    cursor.execute("SELECT id FROM bilhetes WHERE id = ? AND username = ?", (bilhete_id, username))
    if not cursor.fetchone():
        conn.close()
        return jsonify({"detail": "Bilhete não encontrado ou acesso não autorizado."}), 404

    cursor.execute("DELETE FROM jogos WHERE bilhete_id = ?", (bilhete_id,))
    cursor.execute("DELETE FROM bilhetes WHERE id = ? AND username = ?", (bilhete_id, username))

    conn.commit()
    conn.close()
    return jsonify({"success": True, "id": bilhete_id}), 200

@bilhetes_bp.route('/zerar-tudo', methods=['DELETE'])
def zerar_tudo():
    """Remove todo o histórico de bilhetes e jogos exclusivamente do usuário solicitante."""
    username = sanitize_username(request.args.get('username'))
    if not username:
        return jsonify({"detail": "Nome de usuário é obrigatório."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("DELETE FROM jogos WHERE bilhete_id IN (SELECT id FROM bilhetes WHERE username = ?)", (username,))
    cursor.execute("DELETE FROM bilhetes WHERE username = ?", (username,))

    conn.commit()
    conn.close()
    return jsonify({"success": True, "message": f"Histórico de {username} apagado com sucesso."}), 200
