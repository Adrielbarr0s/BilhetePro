import os
import random
import requests
import time
from datetime import datetime
from typing import List
from pathlib import Path
from dotenv import load_dotenv

# Carrega variáveis de ambiente do .env na raiz do projeto
_env_path = Path(__file__).resolve().parent.parent.parent / '.env'
if _env_path.exists():
    load_dotenv(dotenv_path=_env_path)
else:
    load_dotenv()

ODDS_API_KEY = os.getenv("ODDS_API_KEY", "")
if not ODDS_API_KEY:
    print("[AVISO DE SEGURANÇA] ODDS_API_KEY não configurada no ambiente (.env). O sistema operará com a base de contingência.")


# Cache da API de odds por liga (10 min) para a geração responder rápido,
# sem bater na API externa a cada clique
_ODDS_CACHE = {}  # sport -> (timestamp, dados)
ODDS_CACHE_TTL = 600

# Cache dos placares finais por liga (2 min): placares mudam conforme os
# jogos do dia vão terminando
_SCORES_CACHE = {}  # sport -> (timestamp, dados)
SCORES_CACHE_TTL = 120

# Ligas alternativas consultadas quando o Brasileirão tiver menos de 5
# partidas agendadas para HOJE
LIGAS_ALTERNATIVAS = [
    "soccer_conmebol_copa_libertadores",
    "soccer_conmebol_copa_sudamericana",
    "soccer_usa_mls",
    "soccer_epl",
    "soccer_mexico_ligamx",
    "soccer_concacaf_leagues_cup",
]

# Base de contingência (usada se a API não responder) — variedade de mercados:
# gols, ambas marcam e vitórias
JOGOS_FIXOS = [
    {"time_casa": "Palmeiras", "time_fora": "Cerro Porteño", "mercado": "Mais de 1.5 Gols", "odd": 1.22, "probabilidade": 81.2, "categoria": "gols"},
    {"time_casa": "Real Madrid", "time_fora": "Atalanta", "mercado": "Vitória Mandante", "odd": 1.30, "probabilidade": 78.5, "categoria": "vitoria"},
    {"time_casa": "Cruzeiro", "time_fora": "Flamengo", "mercado": "Menos de 2.5 Gols", "odd": 1.38, "probabilidade": 71.0, "categoria": "gols"},
    {"time_casa": "São Paulo", "time_fora": "Nacional", "mercado": "Vitória Mandante", "odd": 1.55, "probabilidade": 66.4, "categoria": "vitoria"},
    {"time_casa": "RB Bragantino", "time_fora": "Atlético-MG", "mercado": "Ambas Marcam", "odd": 1.97, "probabilidade": 60.0, "categoria": "ambas"},
    {"time_casa": "Inter Miami", "time_fora": "Club León", "mercado": "Mais de 1.5 Gols", "odd": 1.20, "probabilidade": 81.2, "categoria": "gols"},
    {"time_casa": "Boca Juniors", "time_fora": "Independiente", "mercado": "Ambas Marcam: Não", "odd": 1.75, "probabilidade": 57.0, "categoria": "ambas"},
    {"time_casa": "Corinthians", "time_fora": "Fluminense", "mercado": "Menos de 2.5 Gols", "odd": 1.62, "probabilidade": 61.7, "categoria": "gols"},
    {"time_casa": "Grêmio", "time_fora": "Internacional", "mercado": "Ambas Marcam", "odd": 2.25, "probabilidade": 48.0, "categoria": "ambas"},
    {"time_casa": "PSG", "time_fora": "Aston Villa", "mercado": "Vitória Mandante", "odd": 1.45, "probabilidade": 71.8, "categoria": "vitoria"},
]

# Probabilidade mínima por perfil de risco (foco em sugestões "quase certas")
LIMIARES_PROB = {
    "conservador": 75.0,  # odds <= ~1.33
    "moderado": 62.0,     # odds <= ~1.61
    "agressivo": 48.0,    # odds <= ~2.08
}

# Piso mínimo de relaxamento por perfil (nunca sugere abaixo disso)
LIMIARES_MIN = {
    "conservador": 62.0,
    "moderado": 50.0,
    "agressivo": 35.0,
}

def calcular_roi(valor_total_apostado: float, retorno_total: float) -> float:
    if valor_total_apostado == 0:
        return 0.0
    lucro = retorno_total - valor_total_apostado
    return (lucro / valor_total_apostado) * 100

def fetch_odds_data(sport="soccer_brazil_campeonato", region="eu", markets="h2h,totals,spreads"):
    """Fetch live data from The Odds API with a short cache, or fallback to None"""
    if not ODDS_API_KEY:
        return None

    agora = time.time()
    cache = _ODDS_CACHE.get(sport)
    if cache is not None and (agora - cache[0]) < ODDS_CACHE_TTL:
        return cache[1]

    url = f"https://api.the-odds-api.com/v4/sports/{sport}/odds/?apiKey={ODDS_API_KEY}&regions={region}&markets={markets}"
    try:
        response = requests.get(url, timeout=3)
        response.raise_for_status()
        dados = response.json()
        _ODDS_CACHE[sport] = (agora, dados)
        return dados
    except Exception:
        return None

def _extrair_jogos_da_api(dados: list, hoje_str: str) -> List[dict]:
    """Converte a resposta do The Odds API em jogos com variedade de mercados:
    vitórias (h2h), gols (totals) e handicap (spreads).
    Inclui APENAS partidas que começam HOJE (commence_time começa com hoje_str)."""
    jogos = []
    for evento in dados:
        if not str(evento.get("commence_time", "")).startswith(hoje_str):
            continue  # descarta rigorosamente partidas de amanhã ou futuras
        home = evento.get("home_team")
        away = evento.get("away_team")
        if not home or not away:
            continue

        mercados = {}
        for bk in evento.get("bookmakers", []):
            for m in bk.get("markets", []):
                if m.get("key") in ("h2h", "totals", "spreads") and m.get("outcomes"):
                    mercados.setdefault(m["key"], m["outcomes"])

        def _adicionar(mercado: str, odd: float, categoria: str):
            odd = float(odd)
            if 1.05 <= odd <= 2.5:
                jogos.append({
                    "time_casa": home,
                    "time_fora": away,
                    "mercado": mercado,
                    "odd": round(odd, 2),
                    "probabilidade": round(100.0 / odd, 1),
                    "categoria": categoria,
                })

        # 1X2 (vitórias e empate)
        for o in mercados.get("h2h", []):
            if o["name"] == home:
                _adicionar("Vitória Mandante", o["price"], "vitoria")
            elif o["name"] == away:
                _adicionar("Vitória Visitante", o["price"], "vitoria")
            elif o["name"] == "Draw":
                _adicionar("Empate", o["price"], "vitoria")

        # Totais de gols (Mais/Menos de X.5)
        for o in mercados.get("totals", []):
            ponto = o.get("point")
            if ponto is None:
                continue
            mercado = f"Mais de {ponto:g} Gols" if o["name"] == "Over" else f"Menos de {ponto:g} Gols"
            _adicionar(mercado, o["price"], "gols")

        # Handicap de gols (spreads) — ex.: Mandante +1.5 (não perde por 2+)
        for o in mercados.get("spreads", []):
            ponto = o.get("point")
            if ponto is None:
                continue
            if o["name"] == home:
                mercado = f"Mandante +{ponto:g} (Handicap)" if ponto >= 0 else f"Mandante {ponto:g} (Handicap)"
                _adicionar(mercado, o["price"], "handicap")
            elif o["name"] == away:
                mercado = f"Visitante +{ponto:g} (Handicap)" if ponto >= 0 else f"Visitante {ponto:g} (Handicap)"
                _adicionar(mercado, o["price"], "handicap")

    return jogos

def _selecionar_variado(pool: List[dict], quantidade: int) -> List[dict]:
    """Monta o bilhete com 1 seleção POR PARTIDA e variedade de mercados:
    prioriza gols, depois dupla chance/ambas, handicap e por fim vitórias."""
    ordem_cat = {"gols": 0, "dupla": 1, "ambas": 2, "handicap": 3, "vitoria": 4, "outros": 9}

    por_partida = {}
    for j in pool:
        por_partida.setdefault((j["time_casa"], j["time_fora"]), []).append(j)

    partidas = []
    for chave, selecoes in por_partida.items():
        selecoes.sort(key=lambda s: (ordem_cat.get(s.get("categoria", "outros"), 9), -s["probabilidade"]))
        partidas.append((chave, selecoes))

    random.shuffle(partidas)
    escolhidos = []
    for chave, selecoes in partidas:
        if len(escolhidos) >= quantidade:
            break
        escolhidos.append(selecoes[0])

    return escolhidos

def _buscar_jogos_de_hoje() -> List[dict]:
    """Busca partidas que acontecem HOJE: primeiro no Brasileirão e, se houver
    menos de 5 jogos hoje, varre outras ligas (Libertadores, Sul-Americana,
    MLS, Premier League etc.) para preencher o bilhete apenas com jogos de HOJE."""
    hoje_str = datetime.now().strftime("%Y-%m-%d")
    selecoes = []
    eventos_brasileirao = 0

    for sport in ["soccer_brazil_campeonato"] + LIGAS_ALTERNATIVAS:
        dados = fetch_odds_data(sport=sport) or []
        eventos_hoje = [e for e in dados if str(e.get("commence_time", "")).startswith(hoje_str)]
        if sport == "soccer_brazil_campeonato":
            eventos_brasileirao = len(eventos_hoje)
        selecoes += _extrair_jogos_da_api(eventos_hoje, hoje_str)
        # Brasileirão já tem 5+ jogos hoje: não precisa varrear as outras ligas
        if sport == "soccer_brazil_campeonato" and eventos_brasileirao >= 5:
            break

    return selecoes

def gerar_bilhete_do_dia(quantidade_jogos: int = 5, perfil: str = "moderado") -> List[dict]:
    # 1. Busca APENAS partidas de HOJE (Brasileirão + ligas alternativas);
    #    se nada suficiente para hoje, usa a base fixa como contingência
    todos_jogos = JOGOS_FIXOS
    try:
        jogos_de_hoje = _buscar_jogos_de_hoje()
        if len(jogos_de_hoje) >= 3:
            todos_jogos = jogos_de_hoje
    except Exception:
        pass

    # 2. Filtra pelas probabilidades do perfil (foco em "quase certas").
    #    Só relaxa o limite se faltarem opções, mas nunca abaixo do piso do perfil.
    limiar = LIMIARES_PROB.get(perfil, 62.0)
    pool = [j for j in todos_jogos if j["probabilidade"] >= limiar]
    if len(pool) < min(3, quantidade_jogos):
        limiar = max(LIMIARES_MIN.get(perfil, 50.0), limiar - 15)
        pool = [j for j in todos_jogos if j["probabilidade"] >= limiar]

    # 3. Monta o bilhete com variedade de mercados
    quantidade = min(quantidade_jogos, len(pool))
    if quantidade == 0:
        return []
    return _selecionar_variado(pool, quantidade)

def fetch_placares_finais() -> dict:
    """Consulta os placares finais das ligas usadas na geração (The Odds API,
    endpoint /scores) e retorna {(time_casa, time_fora): (gols_casa, gols_fora)}
    apenas de jogos já finalizados (completed=True)."""
    placares = {}
    for sport in ["soccer_brazil_campeonato"] + LIGAS_ALTERNATIVAS:
        agora = time.time()
        cache = _SCORES_CACHE.get(sport)
        if cache is None or (agora - cache[0]) >= SCORES_CACHE_TTL:
            dados = None
            try:
                url = f"https://api.the-odds-api.com/v4/sports/{sport}/scores/?apiKey={ODDS_API_KEY}&daysFrom=1"
                response = requests.get(url, timeout=5)
                response.raise_for_status()
                dados = response.json()
                _SCORES_CACHE[sport] = (agora, dados)
            except Exception:
                cache = _SCORES_CACHE.get(sport)
                dados = cache[1] if cache else None
        else:
            dados = cache[1]

        if not dados:
            continue
        for evento in dados:
            if not evento.get("completed"):
                continue
            home = evento.get("home_team")
            away = evento.get("away_team")
            if not home or not away:
                continue
            gols = {}
            for s in evento.get("scores") or []:
                try:
                    gols[s.get("name")] = int(float(s.get("score") or 0))
                except (TypeError, ValueError):
                    continue
            if home in gols and away in gols:
                placares[(home, away)] = (gols[home], gols[away])
    return placares

def avaliar_selecao(mercado: str, placar: tuple) -> bool:
    """Verifica se a seleção do bilhete bateu com o placar final (gols_casa, gols_fora)."""
    casa, fora = placar
    m = (mercado or "").strip()

    # Vitórias / Empate
    if m == "Vitória Mandante":
        return casa > fora
    if m == "Vitória Visitante":
        return fora > casa
    if m == "Empate":
        return casa == fora

    # Totais: "Mais de 2.5 Gols" / "Menos de 1.5 Gols"
    if "Gols" in m:
        try:
            if m.startswith("Mais de"):
                ponto = float(m.replace("Mais de", "").replace("Gols", "").strip())
                return (casa + fora) > ponto
            if m.startswith("Menos de"):
                ponto = float(m.replace("Menos de", "").replace("Gols", "").strip())
                return (casa + fora) < ponto
        except ValueError:
            pass

    # Handicap: "Mandante +1.5 (Handicap)" / "Visitante -0.5 (Handicap)"
    if "Handicap" in m:
        try:
            if m.startswith("Mandante"):
                valor = float(m.replace("Mandante", "").replace("(Handicap)", "").strip())
                return (casa + valor) > fora
            if m.startswith("Visitante"):
                valor = float(m.replace("Visitante", "").replace("(Handicap)", "").strip())
                return (fora + valor) > casa
        except ValueError:
            pass

    # Ambas Marcam (base fixa de contingência)
    if m == "Ambas Marcam":
        return casa >= 1 and fora >= 1
    if m == "Ambas Marcam: Não":
        return casa == 0 or fora == 0

    return False