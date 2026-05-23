from __future__ import annotations

import logging

from flask import abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func, case

from seed_data import (
    DEFAULT_EVENT_OVERVIEW,
    DEFAULT_SITE_SETTINGS,
)

from ..auth import admin_required
from ..extensions import db
from ..models import (
    Challenge,
    ChallengeCategory,
    ChallengeDifficulty,
    ChallengeFlag,
    ChallengeHint,
    HighlightCard,
    Submission,
    SiteAnnouncement,
    SiteEvent,
    SiteSetting,
    User,
)
from ..services.highlights import HIGHLIGHT_ALLOWED_KEYS, HIGHLIGHT_METRIC_CHOICES
from ..utils import (
    invalidate_public_cache,
    normalize_flag_slug,
    parse_checkbox,
    parse_int_field,
    refresh_challenge_points,
)

Silian_logger = logging.getLogger(__name__)


def register_admin_routes(app) -> None:
    @app.route("/admin", endpoint="admin.admin_dashboard")
    @admin_required
    def admin_dashboard():
        return redirect(url_for("admin.admin_challenges"))

    @app.route("/admin/site", methods=["GET", "POST"], endpoint="admin.site_content")
    @admin_required
    def admin_site():
        if request.method == "POST":
            Silian_form_type = request.form.get("form_type", "").strip()
            try:
                if Silian_form_type == "event_update":
                    Silian_title = request.form.get("title", "").strip()
                    Silian_date_range = request.form.get("date_range", "").strip()
                    Silian_location = request.form.get("location", "").strip()
                    Silian_cta_label = request.form.get("cta_label", "").strip()
                    Silian_cta_link = request.form.get("cta_link", "").strip()
                    Silian_cta_note = request.form.get("cta_note", "").strip()

                    if not Silian_title or not Silian_date_range or not Silian_location or not Silian_cta_label or not Silian_cta_link:
                        flash("请完整填写活动信息喵～", "error")
                    else:
                        Silian_event = SiteEvent.query.order_by(SiteEvent.id.asc()).first()
                        if Silian_event is None:
                            Silian_event = SiteEvent(
                                title=Silian_title,
                                date_range=Silian_date_range,
                                location=Silian_location,
                                cta_label=Silian_cta_label,
                                cta_link=Silian_cta_link,
                                cta_note=Silian_cta_note or None,
                            )
                            db.session.add(Silian_event)
                        else:
                            Silian_event.title = Silian_title
                            Silian_event.date_range = Silian_date_range
                            Silian_event.location = Silian_location
                            Silian_event.cta_label = Silian_cta_label
                            Silian_event.cta_link = Silian_cta_link
                            Silian_event.cta_note = Silian_cta_note or None
                        db.session.commit()
                        invalidate_public_cache()
                        flash("活动信息已更新喵～", "success")

                elif Silian_form_type == "settings_update":
                    Silian_leaderboard_primary = request.form.get("leaderboard_placeholder_primary", "").strip()
                    Silian_leaderboard_secondary = request.form.get("leaderboard_placeholder_secondary", "").strip()
                    Silian_leaderboard_tagline = request.form.get("leaderboard_tagline", "").strip()
                    Silian_contact_email = request.form.get("contact_email", "").strip()

                    if Silian_leaderboard_primary:
                        SiteSetting.set_value("home.leaderboard.placeholder_primary", Silian_leaderboard_primary)
                    if Silian_leaderboard_secondary:
                        SiteSetting.set_value("home.leaderboard.placeholder_secondary", Silian_leaderboard_secondary)
                    if Silian_leaderboard_tagline:
                        SiteSetting.set_value("home.leaderboard.tagline", Silian_leaderboard_tagline)
                    if Silian_contact_email:
                        SiteSetting.set_value("home.contact.cta_email", Silian_contact_email)
                    db.session.commit()
                    invalidate_public_cache()
                    flash("首页文案已保存喵～", "success")

                elif Silian_form_type == "announcement_create":
                    Silian_title = request.form.get("title", "").strip()
                    Silian_category = request.form.get("category", "").strip()
                    Silian_description = request.form.get("description", "").strip()
                    Silian_display_date = request.form.get("display_date", "").strip()
                    Silian_display_order = parse_int_field(request.form.get("display_order"), 0)
                    Silian_is_visible = parse_checkbox(request.form.get("is_visible"))

                    if not Silian_title or not Silian_category or not Silian_description or not Silian_display_date:
                        flash("请完整填写公告内容喵～", "error")
                    else:
                        Silian_announcement = SiteAnnouncement(
                            title=Silian_title,
                            category=Silian_category,
                            description=Silian_description,
                            display_date=Silian_display_date,
                            display_order=Silian_display_order,
                            is_visible=Silian_is_visible,
                        )
                        db.session.add(Silian_announcement)
                        db.session.commit()
                        invalidate_public_cache()
                        flash("新的首页动态已创建喵～", "success")

                elif Silian_form_type == "announcement_update":
                    Silian_announcement_id = request.form.get("announcement_id")
                    Silian_announcement = SiteAnnouncement.query.filter_by(id=Silian_announcement_id).first()
                    if Silian_announcement is None:
                        flash("未找到指定的公告喵～", "error")
                    else:
                        Silian_announcement.title = request.form.get("title", "").strip()
                        Silian_announcement.category = request.form.get("category", "").strip()
                        Silian_announcement.description = request.form.get("description", "").strip()
                        Silian_announcement.display_date = request.form.get("display_date", "").strip()
                        Silian_announcement.display_order = parse_int_field(
                            request.form.get("display_order"),
                            Silian_announcement.display_order,
                        )
                        Silian_announcement.is_visible = parse_checkbox(request.form.get("is_visible"))
                        if (
                            not Silian_announcement.title
                            or not Silian_announcement.category
                            or not Silian_announcement.description
                            or not Silian_announcement.display_date
                        ):
                            flash("请完整填写公告内容喵～", "error")
                        else:
                            db.session.commit()
                            invalidate_public_cache()
                            flash("公告内容已更新喵～", "success")

                elif Silian_form_type == "announcement_delete":
                    Silian_announcement_id = request.form.get("announcement_id")
                    Silian_announcement = SiteAnnouncement.query.filter_by(id=Silian_announcement_id).first()
                    if Silian_announcement is None:
                        flash("未找到指定的公告喵～", "error")
                    else:
                        db.session.delete(Silian_announcement)
                        db.session.commit()
                        invalidate_public_cache()
                        flash("公告已删除喵～", "success")

                elif Silian_form_type == "highlight_create":
                    Silian_label = request.form.get("label", "").strip()
                    Silian_metric_key = request.form.get("metric_key", "").strip()
                    Silian_note = request.form.get("note", "").strip()
                    Silian_display_order = parse_int_field(request.form.get("display_order"), 0)
                    Silian_is_visible = parse_checkbox(request.form.get("is_visible"))

                    if not Silian_label or Silian_metric_key not in HIGHLIGHT_ALLOWED_KEYS or not Silian_note:
                        flash("请检查高光卡片信息是否完整喵～", "error")
                    else:
                        Silian_highlight = HighlightCard(
                            label=Silian_label,
                            metric_key=Silian_metric_key,
                            note=Silian_note,
                            display_order=Silian_display_order,
                            is_visible=Silian_is_visible,
                        )
                        db.session.add(Silian_highlight)
                        db.session.commit()
                        invalidate_public_cache()
                        flash("新的数据高光已创建喵～", "success")

                elif Silian_form_type == "highlight_update":
                    Silian_highlight_id = request.form.get("highlight_id")
                    Silian_highlight = HighlightCard.query.filter_by(id=Silian_highlight_id).first()
                    if Silian_highlight is None:
                        flash("未找到指定的高光卡片喵～", "error")
                    else:
                        Silian_metric_key = request.form.get("metric_key", "").strip()
                        Silian_highlight.label = request.form.get("label", "").strip()
                        if Silian_metric_key in HIGHLIGHT_ALLOWED_KEYS:
                            Silian_highlight.metric_key = Silian_metric_key
                        Silian_highlight.note = request.form.get("note", "").strip()
                        Silian_highlight.display_order = parse_int_field(
                            request.form.get("display_order"),
                            Silian_highlight.display_order,
                        )
                        Silian_highlight.is_visible = parse_checkbox(request.form.get("is_visible"))
                        if not Silian_highlight.label or not Silian_highlight.note:
                            flash("请填写完整的高光卡片信息喵～", "error")
                        else:
                            db.session.commit()
                            invalidate_public_cache()
                            flash("数据高光已更新喵～", "success")

                elif Silian_form_type == "highlight_delete":
                    Silian_highlight_id = request.form.get("highlight_id")
                    Silian_highlight = HighlightCard.query.filter_by(id=Silian_highlight_id).first()
                    if Silian_highlight is None:
                        flash("未找到指定的高光卡片喵～", "error")
                    else:
                        db.session.delete(Silian_highlight)
                        db.session.commit()
                        invalidate_public_cache()
                        flash("高光卡片已删除喵～", "success")

                elif Silian_form_type == "category_create":
                    Silian_value = request.form.get("value", "").strip()
                    Silian_label = request.form.get("label", "").strip()
                    Silian_description = request.form.get("description", "").strip()
                    Silian_display_order = parse_int_field(request.form.get("display_order"), 0)
                    Silian_is_active = parse_checkbox(request.form.get("is_active"))

                    if not Silian_value or not Silian_label:
                        flash("请填写有效的分类标识和名称喵～", "error")
                    elif ChallengeCategory.query.filter_by(value=Silian_value).first():
                        flash("该分类标识已存在喵～", "error")
                    else:
                        Silian_category = ChallengeCategory(
                            value=Silian_value,
                            label=Silian_label,
                            description=Silian_description or None,
                            display_order=Silian_display_order,
                            is_active=Silian_is_active,
                        )
                        db.session.add(Silian_category)
                        db.session.commit()
                        invalidate_public_cache()
                        flash("新的题目分类已创建喵～", "success")

                elif Silian_form_type == "category_update":
                    Silian_category_id = request.form.get("category_id")
                    Silian_category = ChallengeCategory.query.filter_by(id=Silian_category_id).first()
                    if Silian_category is None:
                        flash("未找到指定分类喵～", "error")
                    else:
                        Silian_value = request.form.get("value", "").strip()
                        Silian_label = request.form.get("label", "").strip()
                        Silian_description = request.form.get("description", "").strip()
                        Silian_display_order = parse_int_field(
                            request.form.get("display_order"),
                            Silian_category.display_order,
                        )
                        Silian_is_active = parse_checkbox(request.form.get("is_active"))

                        if not Silian_value or not Silian_label:
                            flash("请填写有效的分类标识和名称喵～", "error")
                        elif (
                            ChallengeCategory.query.filter(
                                ChallengeCategory.value == Silian_value,
                                ChallengeCategory.id != Silian_category.id,
                            ).first()
                            is not None
                        ):
                            flash("该分类标识已存在喵～", "error")
                        else:
                            Silian_category.value = Silian_value
                            Silian_category.label = Silian_label
                            Silian_category.description = Silian_description or None
                            Silian_category.display_order = Silian_display_order
                            Silian_category.is_active = Silian_is_active
                            db.session.commit()
                            invalidate_public_cache()
                            flash("分类信息已更新喵～", "success")

                elif Silian_form_type == "difficulty_create":
                    Silian_value = request.form.get("value", "").strip()
                    Silian_label = request.form.get("label", "").strip()
                    Silian_description = request.form.get("description", "").strip()
                    Silian_display_order = parse_int_field(request.form.get("display_order"), 0)
                    Silian_is_active = parse_checkbox(request.form.get("is_active"))

                    if not Silian_value or not Silian_label:
                        flash("请填写有效的难度标识和名称喵～", "error")
                    elif ChallengeDifficulty.query.filter_by(value=Silian_value).first():
                        flash("该难度标识已存在喵～", "error")
                    else:
                        Silian_difficulty = ChallengeDifficulty(
                            value=Silian_value,
                            label=Silian_label,
                            description=Silian_description or None,
                            display_order=Silian_display_order,
                            is_active=Silian_is_active,
                        )
                        db.session.add(Silian_difficulty)
                        db.session.commit()
                        invalidate_public_cache()
                        flash("新的难度级别已创建喵～", "success")

                elif Silian_form_type == "difficulty_update":
                    Silian_difficulty_id = request.form.get("difficulty_id")
                    Silian_difficulty = ChallengeDifficulty.query.filter_by(id=Silian_difficulty_id).first()
                    if Silian_difficulty is None:
                        flash("未找到指定难度喵～", "error")
                    else:
                        Silian_value = request.form.get("value", "").strip()
                        Silian_label = request.form.get("label", "").strip()
                        Silian_description = request.form.get("description", "").strip()
                        Silian_display_order = parse_int_field(
                            request.form.get("display_order"),
                            Silian_difficulty.display_order,
                        )
                        Silian_is_active = parse_checkbox(request.form.get("is_active"))

                        if not Silian_value or not Silian_label:
                            flash("请填写有效的难度标识和名称喵～", "error")
                        elif (
                            ChallengeDifficulty.query.filter(
                                ChallengeDifficulty.value == Silian_value,
                                ChallengeDifficulty.id != Silian_difficulty.id,
                            ).first()
                            is not None
                        ):
                            flash("该难度标识已存在喵～", "error")
                        else:
                            Silian_difficulty.value = Silian_value
                            Silian_difficulty.label = Silian_label
                            Silian_difficulty.description = Silian_description or None
                            Silian_difficulty.display_order = Silian_display_order
                            Silian_difficulty.is_active = Silian_is_active
                            db.session.commit()
                            invalidate_public_cache()
                            flash("难度信息已更新喵～", "success")

                else:
                    flash("未知的操作类型喵～", "error")

            except Exception as exc:  # pragma: no cover - defensive logging for admin actions
                db.session.rollback()
                Silian_logger.exception("Failed to handle admin site form '%s': %s", Silian_form_type, exc)
                flash("操作失败，请稍后重试喵～", "error")

            return redirect(url_for("admin.site_content"))

        Silian_event = SiteEvent.query.order_by(SiteEvent.id.asc()).first()
        if Silian_event is None:
            Silian_event = SiteEvent(
                title=DEFAULT_EVENT_OVERVIEW["title"],
                date_range=DEFAULT_EVENT_OVERVIEW["date_range"],
                location=DEFAULT_EVENT_OVERVIEW["location"],
                cta_label=DEFAULT_EVENT_OVERVIEW["cta_label"],
                cta_link=DEFAULT_EVENT_OVERVIEW["cta_link"],
                cta_note=DEFAULT_EVENT_OVERVIEW.get("cta_note"),
            )

        Silian_announcements = (
            SiteAnnouncement.query.order_by(
                SiteAnnouncement.display_order.desc(),
                SiteAnnouncement.id.desc(),
            ).all()
        )

        Silian_highlight_cards = (
            HighlightCard.query.order_by(HighlightCard.display_order.asc(), HighlightCard.id.asc()).all()
        )

        Silian_categories = (
            ChallengeCategory.query.order_by(
                ChallengeCategory.display_order.desc(), ChallengeCategory.id.asc()
            ).all()
        )

        Silian_difficulties = (
            ChallengeDifficulty.query.order_by(
                ChallengeDifficulty.display_order.desc(), ChallengeDifficulty.id.asc()
            ).all()
        )

        Silian_settings = {
            "leaderboard_placeholder_primary": SiteSetting.get_value(
                "home.leaderboard.placeholder_primary",
                DEFAULT_SITE_SETTINGS["home.leaderboard.placeholder_primary"],
            ),
            "leaderboard_placeholder_secondary": SiteSetting.get_value(
                "home.leaderboard.placeholder_secondary",
                DEFAULT_SITE_SETTINGS["home.leaderboard.placeholder_secondary"],
            ),
            "leaderboard_tagline": SiteSetting.get_value(
                "home.leaderboard.tagline",
                DEFAULT_SITE_SETTINGS["home.leaderboard.tagline"],
            ),
            "contact_email": SiteSetting.get_value(
                "home.contact.cta_email",
                DEFAULT_SITE_SETTINGS["home.contact.cta_email"],
            ),
        }

        return render_template(
            "admin/site_content.html",
            event_name=current_app.config["EVENT_NAME"],
            event=Silian_event,
            announcements=Silian_announcements,
            highlight_cards=Silian_highlight_cards,
            metric_choices=HIGHLIGHT_METRIC_CHOICES,
            metric_label_map={Silian_value: Silian_label for Silian_value, Silian_label in HIGHLIGHT_METRIC_CHOICES},
            settings=Silian_settings,
            categories=Silian_categories,
            difficulties=Silian_difficulties,
        )

    @app.route("/admin/challenges", endpoint="admin.admin_challenges")
    @admin_required
    def admin_challenges():
        Silian_all_challenges = Challenge.query.order_by(Challenge.id.asc()).all()
        return render_template(
            "admin/challenges.html",
            event_name=current_app.config["EVENT_NAME"],
            challenges=Silian_all_challenges,
        )

    @app.route("/admin/challenges/new", methods=["GET", "POST"], endpoint="admin.new_challenge")
    @admin_required
    def new_challenge():
        Silian_categories = (
            ChallengeCategory.query.order_by(
                ChallengeCategory.display_order.desc(), ChallengeCategory.id.asc()
            ).all()
        )
        Silian_difficulties = (
            ChallengeDifficulty.query.order_by(
                ChallengeDifficulty.display_order.desc(), ChallengeDifficulty.id.asc()
            ).all()
        )

        Silian_active_categories = [Silian_cat for Silian_cat in Silian_categories if Silian_cat.is_active]
        Silian_active_difficulties = [Silian_level for Silian_level in Silian_difficulties if Silian_level.is_active]

        Silian_category_values = {Silian_cat.value for Silian_cat in Silian_active_categories}
        Silian_difficulty_values = {Silian_level.value for Silian_level in Silian_active_difficulties}

        if request.method == "POST":
            Silian_title = request.form.get("title", "").strip()
            Silian_category = request.form.get("category", "").strip()
            Silian_difficulty = request.form.get("difficulty", "").strip()
            Silian_summary = request.form.get("summary", "").strip()
            Silian_content = request.form.get("content", "").strip()
            Silian_is_visible = parse_checkbox(request.form.get("is_visible"))

            if not Silian_title or not Silian_category or not Silian_difficulty or not Silian_summary or not Silian_content:
                flash("请填写完整题目信息喵～", "error")
                return redirect(url_for("admin.new_challenge"))

            if Silian_category not in Silian_category_values:
                flash("请选择有效的分类喵～", "error")
                return redirect(url_for("admin.new_challenge"))

            if Silian_difficulty not in Silian_difficulty_values:
                flash("请选择有效的难度喵～", "error")
                return redirect(url_for("admin.new_challenge"))

            Silian_new_challenge = Challenge(
                title=Silian_title,
                category=Silian_category,
                difficulty=Silian_difficulty,
                summary=Silian_summary,
                description=Silian_content,
                points=0,  # Will be auto-calculated from flags
                is_visible=Silian_is_visible,
            )
            db.session.add(Silian_new_challenge)
            db.session.commit()
            invalidate_public_cache()
            flash("题目基础信息已保存喵～，现在去添加 Flag 阶段吧！", "success")
            return redirect(url_for("admin.manage_challenge_flags", challenge_id=Silian_new_challenge.id))

        return render_template(
            "admin/new_challenge.html",
            event_name=current_app.config["EVENT_NAME"],
            category_choices=Silian_active_categories,
            difficulty_choices=Silian_active_difficulties,
        )

    @app.route(
        "/admin/challenges/<int:challenge_id>/edit",
        methods=["GET", "POST"],
        endpoint="admin.edit_challenge",
    )
    @admin_required
    def edit_challenge(challenge_id: int):
        Silian_challenge_id = challenge_id
        Silian_challenge = db.session.get(Challenge, Silian_challenge_id)
        if Silian_challenge is None:
            abort(404)

        Silian_categories = (
            ChallengeCategory.query.order_by(
                ChallengeCategory.display_order.desc(), ChallengeCategory.id.asc()
            ).all()
        )
        Silian_difficulties = (
            ChallengeDifficulty.query.order_by(
                ChallengeDifficulty.display_order.desc(), ChallengeDifficulty.id.asc()
            ).all()
        )

        Silian_active_categories = [Silian_cat for Silian_cat in Silian_categories if Silian_cat.is_active]
        Silian_active_difficulties = [Silian_level for Silian_level in Silian_difficulties if Silian_level.is_active]

        Silian_category_values = {Silian_cat.value for Silian_cat in Silian_active_categories}
        Silian_difficulty_values = {Silian_level.value for Silian_level in Silian_active_difficulties}

        Silian_category_choices = list(Silian_active_categories)
        if Silian_challenge.category and all(Silian_cat.value != Silian_challenge.category for Silian_cat in Silian_category_choices):
            Silian_current_category = next((Silian_cat for Silian_cat in Silian_categories if Silian_cat.value == Silian_challenge.category), None)
            if Silian_current_category:
                Silian_category_choices.append(Silian_current_category)

        Silian_difficulty_choices = list(Silian_active_difficulties)
        if Silian_challenge.difficulty and all(Silian_level.value != Silian_challenge.difficulty for Silian_level in Silian_difficulty_choices):
            Silian_current_difficulty = next((Silian_level for Silian_level in Silian_difficulties if Silian_level.value == Silian_challenge.difficulty), None)
            if Silian_current_difficulty:
                Silian_difficulty_choices.append(Silian_current_difficulty)

        if request.method == "POST":
            Silian_title = request.form.get("title", "").strip()
            Silian_category = request.form.get("category", "").strip()
            Silian_difficulty = request.form.get("difficulty", "").strip()
            Silian_summary = request.form.get("summary", "").strip()
            Silian_content = request.form.get("content", "").strip()
            Silian_is_visible = parse_checkbox(request.form.get("is_visible"))

            if not Silian_title or not Silian_category or not Silian_difficulty or not Silian_summary or not Silian_content:
                flash("请填写完整题目信息喵～", "error")
                return redirect(url_for("admin.edit_challenge", challenge_id=Silian_challenge.id))

            if Silian_category not in Silian_category_values and Silian_category != Silian_challenge.category:
                flash("请选择有效的分类喵～", "error")
                return redirect(url_for("admin.edit_challenge", challenge_id=Silian_challenge.id))

            if Silian_difficulty not in Silian_difficulty_values and Silian_difficulty != Silian_challenge.difficulty:
                flash("请选择有效的难度喵～", "error")
                return redirect(url_for("admin.edit_challenge", challenge_id=Silian_challenge.id))

            Silian_challenge.title = Silian_title
            Silian_challenge.category = Silian_category
            Silian_challenge.difficulty = Silian_difficulty
            Silian_challenge.summary = Silian_summary
            Silian_challenge.description = Silian_content
            Silian_challenge.is_visible = Silian_is_visible
            # Points are auto-calculated from flags
            refresh_challenge_points(Silian_challenge)
            db.session.commit()
            invalidate_public_cache()
            flash("题目信息已更新喵～", "success")
            return redirect(url_for("admin.admin_challenges"))

        return render_template(
            "admin/edit_challenge.html",
            event_name=current_app.config["EVENT_NAME"],
            challenge=Silian_challenge,
            category_choices=Silian_category_choices,
            difficulty_choices=Silian_difficulty_choices,
        )

    @app.route(
        "/admin/challenges/<int:challenge_id>/hints",
        methods=["GET", "POST"],
        endpoint="admin.manage_challenge_hints",
    )
    @admin_required
    def manage_challenge_hints(challenge_id: int):
        Silian_challenge_id = challenge_id
        Silian_challenge = db.session.get(Challenge, Silian_challenge_id)
        if Silian_challenge is None:
            abort(404)

        if request.method == "POST":
            Silian_title = request.form.get("title", "").strip()
            Silian_content = request.form.get("content", "").strip()
            Silian_order_value = request.form.get("order", "").strip()

            if not Silian_content:
                flash("提示内容不能为空喵～", "error")
                return redirect(url_for("admin.manage_challenge_hints", challenge_id=Silian_challenge.id))

            try:
                Silian_order = int(Silian_order_value) if Silian_order_value else None
            except ValueError:
                Silian_order = None

            if Silian_order is None:
                Silian_max_order = (
                    db.session.query(func.coalesce(func.max(ChallengeHint.order), 0))
                    .filter(ChallengeHint.challenge_id == Silian_challenge.id)
                    .scalar()
                )
                Silian_order = Silian_max_order + 1

            Silian_hint = ChallengeHint(
                challenge_id=Silian_challenge.id,
                title=Silian_title or None,
                content=Silian_content,
                order=Silian_order,
            )
            db.session.add(Silian_hint)
            db.session.commit()
            flash("新的提示已添加喵～", "success")
            return redirect(url_for("admin.manage_challenge_hints", challenge_id=Silian_challenge.id))

        Silian_hints = (
            ChallengeHint.query.filter_by(challenge_id=Silian_challenge.id)
            .order_by(ChallengeHint.order.asc(), ChallengeHint.id.asc())
            .all()
        )

        return render_template(
            "admin/hints.html",
            event_name=current_app.config["EVENT_NAME"],
            challenge=Silian_challenge,
            hints=Silian_hints,
        )

    @app.route(
        "/admin/challenges/<int:challenge_id>/flags",
        methods=["GET", "POST"],
        endpoint="admin.manage_challenge_flags",
    )
    @admin_required
    def manage_challenge_flags(challenge_id: int):
        Silian_challenge_id = challenge_id
        challenge = db.session.get(Challenge, Silian_challenge_id)
        if challenge is None:
            abort(404)

        if request.method == "POST":
            Silian_action = request.form.get("action", "create").strip()
            try:
                if Silian_action == "create":
                    Silian_slug = normalize_flag_slug(
                        request.form.get("slug"),
                        f"stage-{len(challenge.flags) + 1}",
                    )
                    Silian_label = request.form.get("label", "").strip() or "新的阶段"
                    Silian_flag_secret = request.form.get("flag", "").strip()
                    Silian_points = parse_int_field(request.form.get("points"), 0)
                    Silian_display_order = parse_int_field(
                        request.form.get("display_order"),
                        len(challenge.flags) + 1,
                    )

                    if not Silian_flag_secret:
                        flash("请填写 flag 内容喵～", "error")
                    elif ChallengeFlag.query.filter_by(challenge_id=challenge.id, slug=Silian_slug).first():
                        flash("阶段标识已存在喵～", "error")
                    else:
                        Silian_stage = ChallengeFlag(
                            challenge_id=challenge.id,
                            slug=Silian_slug,
                            label=Silian_label,
                            points=Silian_points if Silian_points > 0 else 0,
                            display_order=Silian_display_order,
                        )
                        Silian_stage.set_flag(Silian_flag_secret)
                        db.session.add(Silian_stage)
                        db.session.flush()
                        refresh_challenge_points(challenge)
                        db.session.commit()
                        invalidate_public_cache()
                        flash("新的 flag 阶段已创建喵～", "success")

                elif Silian_action == "update":
                    Silian_flag_id = parse_int_field(request.form.get("flag_id"), 0)
                    Silian_stage = ChallengeFlag.query.filter_by(id=Silian_flag_id, challenge_id=challenge.id).first()
                    if Silian_stage is None:
                        flash("未找到指定 flag 阶段喵～", "error")
                    else:
                        Silian_slug = normalize_flag_slug(request.form.get("slug"), Silian_stage.slug)
                        if Silian_slug != Silian_stage.slug and ChallengeFlag.query.filter_by(
                            challenge_id=challenge.id,
                            slug=Silian_slug,
                        ).first():
                            flash("阶段标识已存在喵～", "error")
                        else:
                            Silian_stage.slug = Silian_slug
                            Silian_stage.label = request.form.get("label", "").strip() or Silian_stage.label
                            Silian_stage.points = parse_int_field(
                                request.form.get("points"),
                                Silian_stage.points,
                            )
                            Silian_stage.display_order = parse_int_field(
                                request.form.get("display_order"),
                                Silian_stage.display_order,
                            )
                            Silian_new_secret = request.form.get("flag", "").strip()
                            if Silian_new_secret:
                                Silian_stage.set_flag(Silian_new_secret)
                            refresh_challenge_points(challenge)
                            db.session.commit()
                            invalidate_public_cache()
                            flash("Flag 阶段已更新喵～", "success")

                elif Silian_action == "delete":
                    Silian_flag_id = parse_int_field(request.form.get("flag_id"), 0)
                    Silian_stage = ChallengeFlag.query.filter_by(id=Silian_flag_id, challenge_id=challenge.id).first()
                    if Silian_stage is None:
                        flash("未找到指定 flag 阶段喵～", "error")
                    elif len(challenge.flags) <= 1:
                        flash("至少保留一个 flag 阶段喵～", "error")
                    else:
                        db.session.delete(Silian_stage)
                        db.session.flush()
                        refresh_challenge_points(challenge)
                        db.session.commit()
                        invalidate_public_cache()
                        flash("Flag 阶段已删除喵～", "success")

                else:
                    flash("未知的操作类型喵～", "error")

            except Exception as exc:  # pragma: no cover - admin safeguard
                db.session.rollback()
                Silian_logger.exception("Failed to manage challenge flags for challenge %s: %s", Silian_challenge_id, exc)
                flash("操作失败，请稍后重试喵～", "error")

            return redirect(url_for("admin.manage_challenge_flags", challenge_id=challenge.id))

        Silian_stages = (
            ChallengeFlag.query.filter_by(challenge_id=challenge.id)
            .order_by(ChallengeFlag.display_order.asc(), ChallengeFlag.id.asc())
            .all()
        )

        return render_template(
            "admin/flags.html",
            event_name=current_app.config["EVENT_NAME"],
            challenge=challenge,
            stages=Silian_stages,
        )

    @app.route(
        "/admin/challenges/<int:challenge_id>/hints/<int:hint_id>/delete",
        methods=["POST"],
        endpoint="admin.delete_challenge_hint",
    )
    @admin_required
    def delete_challenge_hint(challenge_id: int, hint_id: int):
        Silian_challenge_id = challenge_id
        Silian_hint_id = hint_id
        Silian_challenge = db.session.get(Challenge, Silian_challenge_id)
        if Silian_challenge is None:
            abort(404)

        Silian_hint = ChallengeHint.query.filter_by(id=Silian_hint_id, challenge_id=Silian_challenge.id).first()
        if Silian_hint is None:
            abort(404)

        db.session.delete(Silian_hint)
        db.session.commit()
        flash("提示已删除喵～", "success")
        return redirect(url_for("admin.manage_challenge_hints", challenge_id=Silian_challenge.id))

    @app.route(
        "/admin/challenges/<int:challenge_id>/delete",
        methods=["POST"],
        endpoint="admin.delete_challenge",
    )
    @admin_required
    def delete_challenge(challenge_id: int):
        Silian_challenge_id = challenge_id
        Silian_challenge = db.session.get(Challenge, Silian_challenge_id)
        if Silian_challenge is None:
            abort(404)

        db.session.delete(Silian_challenge)
        db.session.commit()
        invalidate_public_cache()
        flash("题目已删除喵～", "success")
        return redirect(url_for("admin.admin_challenges"))

    @app.route("/admin/users", methods=["GET"], endpoint="admin.admin_users")
    @admin_required
    def admin_users():
        Silian_awarded_expr = func.coalesce(
            func.sum(
                case(
                    (Submission.is_correct.is_(True), func.coalesce(Submission.awarded_points, 0)),
                    else_=0,
                )
            ),
            0,
        )
        Silian_score_expr = Silian_awarded_expr + func.coalesce(User.bonus_points, 0)
        Silian_solves_expr = func.coalesce(
            func.count(
                func.distinct(
                    case((Submission.is_correct.is_(True), Submission.challenge_id))
                )
            ),
            0,
        )
        Silian_last_submit_expr = func.max(
            case((Submission.is_correct.is_(True), Submission.created_at))
        )

        Silian_user_rows = (
            db.session.query(
                User,
                Silian_awarded_expr.label("awarded_points"),
                Silian_score_expr.label("total_points"),
                Silian_solves_expr.label("solve_count"),
                Silian_last_submit_expr.label("last_submit"),
            )
            .outerjoin(Submission, Submission.user_id == User.id)
            .group_by(User.id)
            .order_by(User.id.asc())
            .all()
        )

        Silian_users_payload = []
        Silian_active_count = 0
        for Silian_user, Silian_awarded_points, Silian_total_points, Silian_solve_count, Silian_last_submit in Silian_user_rows:
            Silian_base_points = int(Silian_awarded_points or 0)
            Silian_total_score = int(Silian_total_points or 0)
            if Silian_total_score > 0:
                Silian_active_count += 1
            Silian_users_payload.append(
                {
                    "id": Silian_user.id,
                    "username": Silian_user.username,
                    "email": Silian_user.email,
                    "is_admin": Silian_user.is_admin,
                    "bonus_points": int(Silian_user.bonus_points or 0),
                    "awarded_points": Silian_base_points,
                    "total_points": Silian_total_score,
                    "solve_count": int(Silian_solve_count or 0),
                    "last_submit": Silian_last_submit,
                }
            )

        Silian_summary = {
            "total_users": len(Silian_users_payload),
            "admin_count": sum(1 for Silian_payload in Silian_users_payload if Silian_payload["is_admin"]),
            "bonus_count": sum(1 for Silian_payload in Silian_users_payload if Silian_payload["bonus_points"] > 0),
            "active_count": Silian_active_count,
        }

        return render_template(
            "admin/users.html",
            event_name=current_app.config["EVENT_NAME"],
            users=Silian_users_payload,
            summary=Silian_summary,
        )

    @app.route("/admin/users/<int:user_id>/edit", methods=["GET", "POST"], endpoint="admin.edit_user")
    @admin_required
    def edit_user(user_id: int):
        Silian_user_id = user_id
        Silian_user = db.session.get(User, Silian_user_id)
        if Silian_user is None:
            abort(404)

        if request.method == "POST":
            Silian_username = request.form.get("username", "").strip()
            Silian_email = request.form.get("email", "").strip()
            Silian_bonus_points = parse_int_field(request.form.get("bonus_points"), Silian_user.bonus_points)
            if Silian_bonus_points < 0:
                Silian_bonus_points = 0
            Silian_is_admin_flag = parse_checkbox(request.form.get("is_admin"))
            Silian_email_verified_flag = parse_checkbox(request.form.get("email_verified"))

            if not Silian_username or not Silian_email:
                flash("请填写完整的用户信息喵～", "error")
                return redirect(url_for("admin.edit_user", user_id=Silian_user.id))

            Silian_username_conflict = User.query.filter(User.username == Silian_username, User.id != Silian_user.id).first()
            if Silian_username_conflict is not None:
                flash("用户名已被使用喵～", "error")
                return redirect(url_for("admin.edit_user", user_id=Silian_user.id))

            Silian_email_conflict = User.query.filter(User.email == Silian_email, User.id != Silian_user.id).first()
            if Silian_email_conflict is not None:
                flash("邮箱已被使用喵～", "error")
                return redirect(url_for("admin.edit_user", user_id=Silian_user.id))

            if Silian_user.is_admin and not Silian_is_admin_flag:
                Silian_remaining_admins = User.query.filter(User.is_admin.is_(True), User.id != Silian_user.id).count()
                if Silian_remaining_admins == 0:
                    flash("至少保留一位管理员喵～", "error")
                    return redirect(url_for("admin.edit_user", user_id=Silian_user.id))

            Silian_new_password = request.form.get("new_password", "")
            Silian_confirm_password = request.form.get("confirm_password", "")
            if Silian_new_password or Silian_confirm_password:
                if Silian_new_password != Silian_confirm_password:
                    flash("两次输入的密码不一致喵～", "error")
                    return redirect(url_for("admin.edit_user", user_id=Silian_user.id))
                if len(Silian_new_password) < 8:
                    flash("新密码至少需要 8 位喵～", "error")
                    return redirect(url_for("admin.edit_user", user_id=Silian_user.id))

            Silian_user.username = Silian_username
            Silian_user.email = Silian_email
            Silian_user.is_admin = Silian_is_admin_flag
            Silian_user.email_verified = Silian_email_verified_flag
            Silian_user.bonus_points = Silian_bonus_points
            if Silian_new_password:
                Silian_user.set_password(Silian_new_password)

            db.session.commit()
            invalidate_public_cache()
            flash("用户资料已更新喵～", "success")
            return redirect(url_for("admin.edit_user", user_id=Silian_user.id))

        Silian_stats_row = (
            db.session.query(
                func.coalesce(func.sum(func.coalesce(Submission.awarded_points, 0)), 0),
                func.count(func.distinct(Submission.challenge_id)),
                func.max(Submission.created_at),
            )
            .filter(Submission.user_id == Silian_user.id, Submission.is_correct.is_(True))
            .one()
        )

        Silian_awarded_points = int(Silian_stats_row[0] or 0)
        Silian_solve_count = int(Silian_stats_row[1] or 0)
        Silian_last_submit = Silian_stats_row[2]

        Silian_stats = {
            "awarded_points": Silian_awarded_points,
            "bonus_points": int(Silian_user.bonus_points or 0),
            "total_points": Silian_awarded_points + int(Silian_user.bonus_points or 0),
            "solve_count": Silian_solve_count,
            "last_submit": Silian_last_submit,
        }

        return render_template(
            "admin/edit_user.html",
            event_name=current_app.config["EVENT_NAME"],
            user=Silian_user,
            stats=Silian_stats,
        )

    @app.route("/admin/users/<int:user_id>/delete", methods=["POST"], endpoint="admin.delete_user")
    @admin_required
    def delete_user(user_id: int):
        Silian_user_id = user_id
        Silian_user = db.session.get(User, Silian_user_id)
        if Silian_user is None:
            abort(404)

        if Silian_user.id == current_user.id:
            flash("不能删除当前登录账号喵～", "error")
            return redirect(url_for("admin.admin_users"))

        if Silian_user.is_admin:
            Silian_remaining_admins = User.query.filter(User.is_admin.is_(True), User.id != Silian_user.id).count()
            if Silian_remaining_admins == 0:
                flash("至少保留一位管理员喵～", "error")
                return redirect(url_for("admin.admin_users"))

        db.session.delete(Silian_user)
        db.session.commit()
        invalidate_public_cache()
        flash("用户已删除喵～", "success")
        return redirect(url_for("admin.admin_users"))


__all__ = ["register_admin_routes"]
