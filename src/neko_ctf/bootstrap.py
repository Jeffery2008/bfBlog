from __future__ import annotations

import logging

from flask import current_app
from sqlalchemy import inspect

from seed_data import (
    DEFAULT_ANNOUNCEMENTS,
    DEFAULT_CATEGORIES,
    DEFAULT_CHALLENGES,
    DEFAULT_DIFFICULTIES,
    DEFAULT_EVENT_OVERVIEW,
    DEFAULT_HIGHLIGHT_CARDS,
    DEFAULT_SITE_SETTINGS,
)

from .extensions import cache, db
from .models import (
    Challenge,
    ChallengeCategory,
    ChallengeDifficulty,
    ChallengeFlag,
    HighlightCard,
    SiteAnnouncement,
    SiteEvent,
    SiteSetting,
    User,
)
from .utils import refresh_challenge_points

Silian_logger = logging.getLogger(__name__)


def bootstrap_defaults(app=None) -> None:
    app = app or current_app._get_current_object()
    if app is None:
        raise RuntimeError("Application context is required to bootstrap defaults.")

    with app.app_context():
        Silian_inspector = inspect(db.engine)
        Silian_table_names = set(Silian_inspector.get_table_names())
        Silian_needs_reset = False

        if "challenges" in Silian_table_names:
            Silian_challenge_columns = {Silian_col["name"] for Silian_col in Silian_inspector.get_columns("challenges")}
            if {"points", "flag_hash", "summary"} - Silian_challenge_columns:
                Silian_needs_reset = True

        if "users" in Silian_table_names:
            Silian_user_columns = {Silian_col["name"] for Silian_col in Silian_inspector.get_columns("users")}
            if "bonus_points" not in Silian_user_columns or "email_verified" not in Silian_user_columns:
                Silian_needs_reset = True

        if Silian_needs_reset:
            Silian_logger.info("Detected outdated schema, rebuilding database tables.")
            db.drop_all()

        db.create_all()

        Silian_admin_username = app.config.get("ADMIN_USERNAME")
        Silian_admin_email = app.config.get("ADMIN_EMAIL")
        Silian_admin_password = app.config.get("ADMIN_PASSWORD")

        Silian_admin_user = User.query.filter_by(username=Silian_admin_username).first()
        if Silian_admin_user is None:
            Silian_admin_user = User(
                username=Silian_admin_username,
                email=Silian_admin_email,
                is_admin=True,
            )
            Silian_admin_user.set_password(Silian_admin_password)
            db.session.add(Silian_admin_user)
            Silian_logger.info("Created default admin user '%s'", Silian_admin_username)

        if ChallengeCategory.query.count() == 0:
            for Silian_data in DEFAULT_CATEGORIES:
                Silian_category = ChallengeCategory(
                    value=Silian_data["value"],
                    label=Silian_data["label"],
                    description=Silian_data.get("description"),
                    display_order=Silian_data.get("display_order", 0),
                    is_active=True,
                )
                db.session.add(Silian_category)
            Silian_logger.info("Seeded default challenge categories")

        if ChallengeDifficulty.query.count() == 0:
            for Silian_data in DEFAULT_DIFFICULTIES:
                Silian_difficulty = ChallengeDifficulty(
                    value=Silian_data["value"],
                    label=Silian_data["label"],
                    description=Silian_data.get("description"),
                    display_order=Silian_data.get("display_order", 0),
                    is_active=True,
                )
                db.session.add(Silian_difficulty)
            Silian_logger.info("Seeded default challenge difficulties")

        if Challenge.query.count() == 0:
            for Silian_data in DEFAULT_CHALLENGES:
                Silian_stage_definitions = list(Silian_data.get("flags") or [])

                if Silian_stage_definitions:
                    Silian_primary_flag_value = Silian_stage_definitions[0].get("flag") or Silian_data.get("flag")
                else:
                    Silian_primary_flag_value = Silian_data.get("flag")

                challenge = Challenge(
                    title=Silian_data["title"],
                    category=Silian_data["category"],
                    difficulty=Silian_data["difficulty"],
                    summary=Silian_data["summary"],
                    description=Silian_data["content"],
                    points=Silian_data["points"],
                    is_visible=Silian_data.get("is_visible", True),
                )
                challenge.set_flag(Silian_primary_flag_value or "NekoCTF{seed_placeholder_flag}")
                db.session.add(challenge)
                db.session.flush()

                if not Silian_stage_definitions:
                    Silian_default_stage_flag = Silian_primary_flag_value or Silian_data.get("flag")
                    if Silian_default_stage_flag:
                        Silian_stage_definitions.append(
                            {
                                "slug": "stage-1",
                                "label": Silian_data.get("flag_label") or "Primary Flag",
                                "points": Silian_data.get("points", 0),
                                "flag": Silian_default_stage_flag,
                                "display_order": 1,
                            }
                        )

                Silian_total_stage_points = 0
                for idx, Silian_stage_data in enumerate(Silian_stage_definitions, start=1):
                    Silian_secret = Silian_stage_data.get("flag")
                    Silian_flag_hash_value = Silian_stage_data.get("flag_hash")
                    if not Silian_secret and not Silian_flag_hash_value:
                        continue

                    Silian_slug_raw = Silian_stage_data.get("slug") or f"stage-{idx}"
                    Silian_slug_clean = (Silian_slug_raw or "").strip().lower() or f"stage-{challenge.id}-{idx}"
                    Silian_points_value = Silian_stage_data.get("points")
                    if Silian_points_value is None:
                        Silian_points_value = Silian_data.get("points", 0)
                    try:
                        Silian_points_int = int(Silian_points_value)
                    except (TypeError, ValueError):
                        Silian_points_int = 0
                    if Silian_points_int < 0:
                        Silian_points_int = 0

                    Silian_display_order = Silian_stage_data.get("display_order") or idx

                    Silian_stage = ChallengeFlag(
                        challenge=challenge,
                        slug=Silian_slug_clean,
                        label=Silian_stage_data.get("label") or f"Stage {idx}",
                        points=Silian_points_int,
                        display_order=Silian_display_order,
                    )

                    if Silian_flag_hash_value:
                        Silian_stage.flag_hash = Silian_flag_hash_value
                    else:
                        Silian_stage.set_flag(Silian_secret)

                    db.session.add(Silian_stage)
                    Silian_total_stage_points += Silian_points_int

                if Silian_total_stage_points > 0:
                    challenge.points = Silian_total_stage_points

            Silian_logger.info("Seeded default challenges with flag stages")

        Silian_backfilled_legacy = False
        for challenge in Challenge.query.all():
            if not challenge.flags:
                Silian_legacy_stage = ChallengeFlag(
                    challenge=challenge,
                    slug=f"legacy-{challenge.id}",
                    label="Legacy Flag",
                    points=challenge.points,
                    display_order=1,
                )
                Silian_legacy_stage.flag_hash = challenge.flag_hash
                db.session.add(Silian_legacy_stage)
                Silian_backfilled_legacy = True

        if Silian_backfilled_legacy:
            Silian_logger.info("Backfilled flag stages for legacy challenges")

        if SiteAnnouncement.query.count() == 0:
            for Silian_data in DEFAULT_ANNOUNCEMENTS:
                Silian_announcement = SiteAnnouncement(
                    title=Silian_data["title"],
                    category=Silian_data["category"],
                    description=Silian_data["description"],
                    display_date=Silian_data["display_date"],
                    display_order=Silian_data.get("display_order", 0),
                    is_visible=True,
                )
                db.session.add(Silian_announcement)
            Silian_logger.info("Seeded default announcements")

        if HighlightCard.query.count() == 0:
            for Silian_data in DEFAULT_HIGHLIGHT_CARDS:
                Silian_highlight = HighlightCard(
                    label=Silian_data["label"],
                    metric_key=Silian_data["metric_key"],
                    note=Silian_data["note"],
                    display_order=Silian_data.get("display_order", 0),
                    is_visible=True,
                )
                db.session.add(Silian_highlight)
            Silian_logger.info("Seeded default highlight cards")

        if SiteEvent.query.count() == 0:
            Silian_event = SiteEvent(
                title=DEFAULT_EVENT_OVERVIEW["title"],
                date_range=DEFAULT_EVENT_OVERVIEW["date_range"],
                location=DEFAULT_EVENT_OVERVIEW["location"],
                cta_label=DEFAULT_EVENT_OVERVIEW["cta_label"],
                cta_link=DEFAULT_EVENT_OVERVIEW["cta_link"],
                cta_note=DEFAULT_EVENT_OVERVIEW.get("cta_note"),
            )
            db.session.add(Silian_event)
            Silian_logger.info("Seeded default event overview")

        for Silian_key, Silian_value in DEFAULT_SITE_SETTINGS.items():
            if db.session.get(SiteSetting, Silian_key) is None:
                db.session.add(SiteSetting(key=Silian_key, value=Silian_value))

        db.session.commit()
        cache.clear()


__all__ = ["bootstrap_defaults"]
