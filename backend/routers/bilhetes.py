import sqlite3
import json
from flask import Blueprint, request, jsonify
from ..database import get_db_connection
from ..services.stats import calcular_roi, gerar_bilhete_do_dia, fetch_placares_finais, avaliar_selecao

bilhetes_bp = Blueprint('bilhetes', __name__, url_prefix='/api/bilhetes')

@bilhetes_bp.route('/checar-resultados', methods=['POST'])
def checar_resultados():
    """Consulta os placares finais dos jogos do dia e resolve automaticamente
    os bilhetes PENDENTES para GREEN (todas as seleções bateram) ou RED (alguma
    seleção perdeu). A banca é recalculada na próxima leitura de /dashboard/stats."""
    try:
        data = request.json or {}
        username = data.get('username', 'Adriel')

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM bilhetes WHERE username = ? AND status = 'PENDENTE'", (username,))
        bilhetes_rows = cursor.fetchall()

        placares = fetch_placares_finais()

        atualizados = []
        detalhes = []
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
                continue  # nenhum jogo deste bilhete terminou ainda

            if perdeu:
                novo_status = "RED"
            elif resolvidos == len(jogos):
                novo_status = "GREEN"
            else:
                continue  # parcialmente resolvido: continua PENDENTE

            cursor.execute("UPDATE bilhetes SET status = ? WHERE id = ?", (novo_status, b["id"]))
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
        print("Erro interno no POST /checar-resultados:", str(e))
        return jsonify({"detail": "Falha ao consultar os placares dos jogos.", "error_msg": str(e)}), 400

@bilhetes_bp.route('/', methods=['GET'])
def get_bilhetes():
    username = request.args.get('username', 'Adriel')
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM bilhetes WHERE username = ? ORDER BY id DESC", (username,))
    rows = cursor.fetchall()
    
    bilhetes = []
    for r in rows:
        b_dict = dict(r)
        
        # Load jogos
        cursor.execute("SELECT * FROM jogos WHERE bilhete_id = ?", (b_dict["id"],))
        jogos_rows = cursor.fetchall()
        b_dict["jogos"] = [dict(j) for j in jogos_rows]
        
        bilhetes.append(b_dict)
        
    conn.close()
    return jsonify(bilhetes)

@bilhetes_bp.route('/gerar', methods=['POST'])
def generate_and_save_bilhete():
    try:
        data = request.json or {}
        valor_apostado = float(data.get('valor_apostado', 50.0))
        qtd_jogos = data.get('qtd_jogos', 5)
        username = data.get('username', 'Adriel')
        
        conn = get_db_connection()
        cursor = conn.cursor()
            
        # 1. Gerar um bilhete para cada perfil de risco
        perfis = ['conservador', 'moderado', 'agressivo']
        bilhetes_gerados = []
        
        for perfil in perfis:
            jogos = gerar_bilhete_do_dia(qtd_jogos, perfil)
            if not jogos:
                continue
            
            # 2. Calcular bilhete
            odd_total = 1.0
            for j in jogos:
                odd_total *= j["odd"]
                
            odd_total = round(odd_total, 2)
            retorno_potencial = round(valor_apostado * odd_total, 2)
            
            # 3. Salvar no banco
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
        
        # Assegura que o usuario existe
        cursor.execute("INSERT OR IGNORE INTO usuarios (username, banca_inicial, saldo_atual) VALUES (?, 1000.0, 1000.0)", (username,))
            
        conn.commit()
        conn.close()
        
        if not bilhetes_gerados:
            return jsonify({"detail": "Nenhum bilhete pôde ser gerado no momento."}), 400
        
        return jsonify({"bilhetes": bilhetes_gerados}), 201
    except Exception as e:
        # Se qualquer coisa falhar, loga o erro mas retorna JSON seguro sem estourar 500 no Angular
        print("Erro interno no POST /gerar:", str(e))
        return jsonify({"detail": "Falha segura no processamento das rotas.", "error_msg": str(e)}), 400

@bilhetes_bp.route('/<int:bilhete_id>/status', methods=['PATCH'])
def update_status(bilhete_id):
    data = request.json or {}
    status = data.get('status')
    
    if status not in ['GREEN', 'RED']:
        return jsonify({"detail": "Invalid status"}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE bilhetes SET status = ? WHERE id = ?", (status, bilhete_id))
    
    if cursor.rowcount == 0:
        conn.close()
        return jsonify({"detail": "Bilhete not found"}), 404
        
    conn.commit()
    conn.close()
    
    return jsonify({"success": True, "id": bilhete_id, "status": status})

@bilhetes_bp.route('/dashboard/stats', methods=['GET'])
def get_dashboard_stats():
    username = request.args.get('username', 'Adriel')
    banca_inicial_param = request.args.get('banca_inicial', None, type=float)
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Atualiza ou cria o usuario se mandou banca
    if banca_inicial_param is not None:
        cursor.execute("INSERT INTO usuarios (username, banca_inicial, saldo_atual) VALUES (?, ?, ?) ON CONFLICT(username) DO UPDATE SET banca_inicial=?", (username, banca_inicial_param, banca_inicial_param, banca_inicial_param))
        conn.commit()
        
    cursor.execute("SELECT banca_inicial FROM usuarios WHERE username = ?", (username,))
    u_row = cursor.fetchone()
    banca_inicial = u_row['banca_inicial'] if u_row else 1000.0

    cursor.execute("SELECT status, valor_apostado, retorno_potencial FROM bilhetes WHERE username = ?", (username,))
    rows = cursor.fetchall()
    conn.close()
    
    valor_total_apostado = 0
    retorno_total = 0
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
    taxa_acerto = (bilhetes_green / total_finalizados * 100) if total_finalizados > 0 else 0.0
    
    return jsonify({
        "saldo_atual": round(saldo_atual, 2),
        "roi_percentage": round(roi, 2),
        "taxa_acerto": round(taxa_acerto, 2),
        "bilhetes_green": bilhetes_green,
        "bilhetes_red": bilhetes_red,
        "banca_inicial": round(banca_inicial, 2)
    })

@bilhetes_bp.route('/<int:bilhete_id>', methods=['DELETE'])
def delete_bilhete(bilhete_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Needs to delete jogos first due to sqlite limitations if ON DELETE CASCADE isn't enabled properly
    cursor.execute("DELETE FROM jogos WHERE bilhete_id = ?", (bilhete_id,))
    cursor.execute("DELETE FROM bilhetes WHERE id = ?", (bilhete_id,))
    
    if cursor.rowcount == 0:
        conn.close()
        return jsonify({"detail": "Bilhete not found"}), 404
        
    conn.commit()
    conn.close()
    
    return jsonify({"success": True, "id": bilhete_id}), 200

@bilhetes_bp.route('/zerar-tudo', methods=['DELETE'])
def zerar_tudo():
    username = request.args.get('username', 'Adriel')
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Delete todos os jogos atrelados aos bilhetes desse usuario
    cursor.execute("DELETE FROM jogos WHERE bilhete_id IN (SELECT id FROM bilhetes WHERE username = ?)", (username,))
    cursor.execute("DELETE FROM bilhetes WHERE username = ?", (username,))
    
    conn.commit()
    conn.close()
    
    return jsonify({"success": True, "message": "Histórico apagado com sucesso"}), 200
