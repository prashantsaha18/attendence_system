import logging
from flask import Flask, jsonify, render_template
from flask_jwt_extended import JWTManager
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from config import config
from models.database import db
from services.face_service import face_service
from routes import auth_bp, employees_bp, recognize_bp, attendance_bp, me_bp

jwt     = JWTManager()
limiter = Limiter(key_func=get_remote_address)


def create_app(config_name: str = "default") -> Flask:
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
        static_url_path="/static",
    )

    cfg = config[config_name]
    app.config.from_object(cfg)
    cfg.init_app(app)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    )

    db.init_app(app)
    jwt.init_app(app)
    limiter.init_app(app)
    CORS(app, resources={r"/api/*": {"origins": app.config.get("ALLOWED_ORIGINS", "*")}})

    face_service.init_app(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(employees_bp)
    app.register_blueprint(recognize_bp)
    app.register_blueprint(attendance_bp)
    app.register_blueprint(me_bp)

    with app.app_context():
        db.create_all()

    _register_error_handlers(app)

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"})

    # all routes go to index.html — JS handles routing
    @app.get("/")
    @app.get("/<path:path>")
    def index(path=None):
        return render_template("index.html")

    return app


def _register_error_handlers(app: Flask):
    @app.errorhandler(400)
    def bad_request(e):
        return jsonify({"error": "Bad request.", "detail": str(e)}), 400

    @app.errorhandler(401)
    def unauthorised(e):
        return jsonify({"error": "Please log in."}), 401

    @app.errorhandler(403)
    def forbidden(e):
        return jsonify({"error": "You don't have permission for this."}), 403

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"error": "Not found."}), 404

    @app.errorhandler(413)
    def too_large(e):
        return jsonify({"error": "File too large. Max 10MB."}), 413

    @app.errorhandler(429)
    def rate_limit(e):
        return jsonify({"error": "Too many requests. Please slow down."}), 429

    @app.errorhandler(500)
    def server_error(e):
        logging.getLogger(__name__).exception("server error")
        return jsonify({"error": "Something went wrong."}), 500
