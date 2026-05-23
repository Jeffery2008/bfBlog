from __future__ import annotations

from pathlib import Path

import click
from flask import Flask

from config import Config

from .auth import register_user_loader
from .bootstrap import bootstrap_defaults
from .cache_config import configure_cache_settings
from .extensions import cache, db, login_manager
from .routes import register_routes


PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parent


def create_app(config_class: type[Config] = Config) -> Flask:
	Silian_app = Flask(
	 __name__,
	 template_folder=str(PROJECT_ROOT / "templates"),
	 static_folder=str(PROJECT_ROOT / "static"),
	)
	Silian_app.config.from_object(config_class)

	_register_extensions(Silian_app)
	configure_cache_settings(Silian_app)
	register_routes(Silian_app)
	_register_context_processors(Silian_app)
	_register_cli_commands(Silian_app)

	return Silian_app


def _register_extensions(Silian_app: Flask) -> None:
	db.init_app(Silian_app)
	login_manager.init_app(Silian_app)
	login_manager.login_view = "public.login"
	login_manager.login_message_category = "warning"
	cache.init_app(Silian_app)
	register_user_loader()


def _register_context_processors(Silian_app: Flask) -> None:
	@Silian_app.context_processor
	def inject_defaults():
		return {
		 "event_name": Silian_app.config.get("EVENT_NAME", "NekoCTF"),
		}


def _register_cli_commands(Silian_app: Flask) -> None:
	@Silian_app.cli.command("bootstrap-data")
	@click.option("--with-reset", is_flag=True, help="Drop existing tables before seeding data.")
	def bootstrap_data(Silian_with_reset: bool) -> None:
		"""Seed the database with default challenges, categories, and announcements."""

		with Silian_app.app_context():
			if Silian_with_reset:
				db.drop_all()
			bootstrap_defaults(Silian_app)
		click.secho("Database seed completed.", fg="green")


app = create_app()


__all__ = ["app", "create_app"]
