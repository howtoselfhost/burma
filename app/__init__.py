from flask import Flask
from .config import settings
from .db import init_db
from .services.scheduler import start_scheduler

def create_app():
    app = Flask(
        __name__,
        static_folder="web/static",
        template_folder="web/templates",
    )

    # Config
    app.config["SECRET_KEY"] = settings.APP_SECRET_KEY
    app.config["SCHEDULER_MINUTES"] = settings.SCHEDULER_MINUTES

    # Initialize database
    init_db()

    # Import and register blueprint
    from .web.routes import bp as web_bp
    app.register_blueprint(web_bp)

    # Start scheduler (this now happens after app is fully configured)
    start_scheduler(app)

    return app