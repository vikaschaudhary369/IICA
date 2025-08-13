from flask import Flask
from flask_session import Session
from flask_cors import CORS
from config import FLASK_SECRET_KEY
from routes.home import home_bp
from routes.reset import reset_bp
from routes.ask import ask_bp

def create_app():
    app = Flask(__name__)
    app.secret_key = FLASK_SECRET_KEY

    # Session configuration
    app.config["SESSION_TYPE"] = "filesystem"
    app.config["SESSION_COOKIE_SAMESITE"] = "None"
    app.config["SESSION_COOKIE_SECURE"] = True

    # Initialize extensions
    Session(app)
    CORS(app, supports_credentials=True)

    # Register Blueprints
    app.register_blueprint(home_bp)
    app.register_blueprint(reset_bp)
    app.register_blueprint(ask_bp)

    return app

if __name__ == "__main__":
    app = create_app()
    app.run(debug=True)
