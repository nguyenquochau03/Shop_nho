from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from markupsafe import Markup
from sqlalchemy import event
from sqlalchemy.engine import Engine

db = SQLAlchemy()
migrate = Migrate()


@event.listens_for(Engine, "connect")
def register_sqlite_functions(connection, _):
    if connection.__class__.__module__.startswith("sqlite3"):
        connection.create_function("fold", 1, str.casefold)


def csrf_input():
    from flask import session

    return Markup(f'<input type="hidden" name="csrf" value="{session["csrf"]}">')


def init_extensions(app):
    db.init_app(app)
    migrate.init_app(app, db)
    app.jinja_env.globals["csrf"] = csrf_input
