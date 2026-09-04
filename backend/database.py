import sqlite3
import json
import os

# Caminho da base SQLite: permite override via variável de ambiente DATABASE_PATH
DB_PATH = os.getenv("DATABASE_PATH", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bilhetepro.db"))

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    # Garante integridade referencial e deleções em cascata ativas no SQLite
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():

    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create usuarios table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS usuarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        banca_inicial REAL DEFAULT 1000.0,
        saldo_atual REAL DEFAULT 1000.0
    )
    ''')
    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS bilhetes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT DEFAULT 'Adriel',
        valor_apostado REAL NOT NULL,
        odd_total REAL NOT NULL,
        retorno_potencial REAL NOT NULL,
        status TEXT DEFAULT 'PENDENTE',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    
    # Simple migration: add username column if it doesn't exist
    try:
        cursor.execute("ALTER TABLE bilhetes ADD COLUMN username TEXT DEFAULT 'Adriel'")
    except sqlite3.OperationalError:
        pass # Column already exists
        
    # SQLite não permite ADD COLUMN com DEFAULT CURRENT_TIMESTAMP (non-constant).
    # Adiciona sem default e preenche os registros antigos.
    try:
        cursor.execute("ALTER TABLE bilhetes ADD COLUMN created_at TIMESTAMP")
    except sqlite3.OperationalError:
        pass # Column already exists
    cursor.execute("UPDATE bilhetes SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL")

    # Perfil de risco do bilhete (conservador | moderado | agressivo)
    try:
        cursor.execute("ALTER TABLE bilhetes ADD COLUMN perfil TEXT")
    except sqlite3.OperationalError:
        pass # Column already exists
    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS jogos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bilhete_id INTEGER NOT NULL,
        time_casa TEXT NOT NULL,
        time_fora TEXT NOT NULL,
        mercado TEXT NOT NULL,
        odd REAL NOT NULL,
        probabilidade REAL NOT NULL,
        FOREIGN KEY (bilhete_id) REFERENCES bilhetes (id) ON DELETE CASCADE
    )
    ''')
    # Índices para performance de consulta
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_bilhetes_user ON bilhetes(username)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_jogos_bilhete ON jogos(bilhete_id)")
    
    conn.commit()
    conn.close()

