import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_cors import CORS

# Adiciona o diretório raiz ao sys.path para permitir execução direta ou via módulo
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Carrega variáveis de ambiente
env_path = BASE_DIR / '.env'
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    load_dotenv()

from backend.database import init_db
from backend.routers.bilhetes import bilhetes_bp

# Inicializa as tabelas e índices do banco de dados
init_db()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('FLASK_SECRET_KEY', 'bilhetepro-default-dev-secret-key')

# Configuração Segura de CORS
cors_origins_env = os.getenv("CORS_ORIGINS", "http://localhost:4200,http://127.0.0.1:4200,http://localhost:4201,http://localhost:4202")
allowed_origins = [orig.strip() for orig in cors_origins_env.split(",") if orig.strip()]

CORS(app, resources={
    r"/api/*": {
        "origins": allowed_origins,
        "methods": ["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        "allow_headers": ["Content-Type", "Authorization"]
    }
}, supports_credentials=True)

# Registro de rotas
app.register_blueprint(bilhetes_bp)

@app.route('/', methods=['GET'])
def read_root():
    return jsonify({
        "name": "BilhetePro API",
        "status": "online",
        "version": "1.0.0"
    })

@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({
        "status": "healthy",
        "service": "bilhetepro-backend"
    }), 200

if __name__ == '__main__':
    port = int(os.getenv("FLASK_PORT", 8000))
    debug_mode = os.getenv("FLASK_DEBUG", "False").lower() in ("true", "1", "yes")
    
    print(f"[*] BilhetePro Backend iniciando na porta {port} (Debug: {debug_mode})")
    print(f"[*] Origens CORS permitidas: {allowed_origins}")
    
    if debug_mode:
        app.run(host="127.0.0.1", port=port, debug=True)
    else:
        try:
            from waitress import serve
            print(f"[*] Executando servidor WSGI de produção (Waitress) em http://127.0.0.1:{port}")
            serve(app, host="127.0.0.1", port=port)
        except ImportError:
            print("[*] Waitress não disponível, iniciando Flask server padrão sem debug.")
            app.run(host="127.0.0.1", port=port, debug=False)
