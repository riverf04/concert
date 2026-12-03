import click
from flask import Flask
from concert_app.config import config_by_name
from concert_app.extensions import db, migrate
from concert_app.api import api_bp


def create_app(config_name="development"):
    app = Flask(__name__)

    # Load configuration object from config_by_name mapping
    config_class = config_by_name.get(config_name, config_by_name["default"])
    app.config.from_object(config_class)

    # Initialize extensions with the app
    db.init_app(app)
    migrate.init_app(app, db)

    # Import models so SQLAlchemy and Alembic register them in metadata
    from concert_app import models  # noqa: F401
    from concert_app.models import User

    # Register the blueprint with the /api prefix
    app.register_blueprint(api_bp, url_prefix="/api")

    # Import inside create_app after api_bp setup to avoid circular imports
    from concert_app.api import error_response

    @app.errorhandler(400)
    def handle_bad_request(err):
        return error_response("bad_request", "Malformed request.", 400)

    @app.errorhandler(401)
    def handle_unauthorized(err):
        return error_response("unauthorized", "Authentication required.", 401)

    @app.errorhandler(403)
    def handle_forbidden(err):
        return error_response(
            "forbidden",
            "You do not have access to this resource.",
            403,
        )

    @app.errorhandler(404)
    def handle_not_found(err):
        return error_response("not_found", "Resource not found.", 404)

    @app.errorhandler(405)
    def handle_method_not_allowed(err):
        return error_response(
            "method_not_allowed",
            "Method not allowed on this endpoint.",
            405,
        )

    @app.errorhandler(500)
    def handle_internal_server_error(err):
        return error_response(
            "internal_server_error",
            "An unexpected error occurred.",
            500,
        )

    @app.cli.command("make-admin")
    @click.option("--username", required=True, help="Username of the user to promote to admin.")
    def make_admin(username):
        """Promote an existing user to the admin role."""
        user = User.query.filter_by(username=username).first()
        if user is None:
            click.echo(f"User '{username}' not found.")
            raise SystemExit(1)

        user.role = "admin"
        db.session.commit()
        click.echo(f"User '{username}' is now an admin.")

    return app