from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from markupsafe import Markup

db = SQLAlchemy()
migrate = Migrate()


def csrf_input():
    from flask import session

    return Markup(f'<input type="hidden" name="csrf" value="{session["csrf"]}">')


def init_extensions(app):
    db.init_app(app)
    migrate.init_app(app, db)
    app.jinja_env.globals["csrf"] = csrf_input
