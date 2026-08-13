from flask import Flask, jsonify
from flask_cors import CORS
from .database import init_db
from .routers.bilhetes import bilhetes_bp

# Create database tables
init_db()

app = Flask(__name__)
# Configure CORS for Angular Frontend (qualquer porta localhost: 4200, 4202, etc.)
CORS(app, resources={r"/*": {"origins": "*"}})

app.register_blueprint(bilhetes_bp)

@app.route('/', methods=['GET'])
def read_root():
    return jsonify({"message": "Welcome to BilhetePro Flask API"})

if __name__ == '__main__':
    app.run(port=8000, debug=True)
