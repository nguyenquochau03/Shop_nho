from flask import Flask

import models  # noqa: F401
from blueprints.admin import admin_bp
from blueprints.auth import auth_bp
from blueprints.main import main_bp
from commands import register_commands
from config import get_config
from database import db as db
from database import init_database
from database import init_db as init_db
from extensions import init_extensions
from security import load_user_and_check_csrf
from services.coupons import tinh_giam_gia as tinh_giam_gia
from services.stats import thong_ke as thong_ke
from utils import an_email, vnd


def create_app(config_class=None, test_config=None):
    app = Flask(__name__)

    app.config.from_object(config_class or get_config())

    if test_config:
        app.config.update(test_config)

        if (
            app.config.get("TESTING")
            and "DATABASE" in test_config
            and "SQLALCHEMY_DATABASE_URI" not in test_config
        ):
            database_path = str(app.config["DATABASE"]).replace("\\", "/")
            app.config["SQLALCHEMY_DATABASE_URI"] = (
                f"sqlite:///{database_path}"
            )

    init_database(app)
    init_extensions(app)

    app.add_template_filter(vnd, "vnd")
    app.add_template_filter(an_email, "an_email")

    app.before_request(load_user_and_check_csrf)

    register_commands(app)

    app.register_blueprint(admin_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)

    return app


# =========Main============
if __name__ == "__main__":
    create_app().run()
