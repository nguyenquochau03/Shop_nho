from markupsafe import Markup


def csrf_input():
    from flask import session

    return Markup(f'<input type="hidden" name="csrf" value="{session["csrf"]}">')


def init_extensions(app):
    app.jinja_env.globals["csrf"] = csrf_input
