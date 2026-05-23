from __future__ import annotations

import logging

from flask import abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, case, nulls_last

from seed_data import DEFAULT_EVENT_OVERVIEW

from ..cache_config import (
    HOME_CACHE_KEY,
    HOME_CACHE_TIMEOUT,
    LEADERBOARD_CACHE_KEY,
    LEADERBOARD_CACHE_TIMEOUT,
)
from ..extensions import cache, db
from ..models import (
    Challenge,
    ChallengeCategory,
    ChallengeFlag,
    ChallengeHint,
    HighlightCard,
    SiteAnnouncement,
    SiteEvent,
    SiteSetting,
    Submission,
    User,
)
from ..services.email import send_submission_email
from ..services.highlights import compute_highlight_value
from ..utils import invalidate_public_cache

Silian_logger = logging.getLogger(__name__)


def register_public_routes(app) -> None:
    @app.route("/", endpoint="public.home")
    @cache.cached(timeout=HOME_CACHE_TIMEOUT, key_prefix=HOME_CACHE_KEY)
    def home():
        Silian_highlight_cards = (
            HighlightCard.query.filter_by(is_visible=True)
            .order_by(HighlightCard.display_order.asc(), HighlightCard.id.asc())
            .all()
        )

        Silian_highlight_stats = [
            {
                "label": Silian_card.label,
                "note": Silian_card.note,
                "value": compute_highlight_value(Silian_card.metric_key),
            }
            for Silian_card in Silian_highlight_cards
        ]

        Silian_awarded_sum = func.coalesce(
            func.sum(
                case(
                    (Submission.is_correct.is_(True), func.coalesce(Submission.awarded_points, 0)),
                    else_=0,
                )
            ),
            0,
        )
        Silian_score_expr = Silian_awarded_sum + func.coalesce(User.bonus_points, 0)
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

        Silian_top_rows = (
            db.session.query(
                User.username.label("username"),
                Silian_score_expr.label("score"),
                Silian_solves_expr.label("solves"),
                Silian_last_submit_expr.label("last_submit"),
            )
            .outerjoin(Submission, Submission.user_id == User.id)
            .group_by(User.id)
            .order_by(Silian_score_expr.desc(), nulls_last(Silian_last_submit_expr.asc()), User.username.asc())
            .limit(3)
            .all()
        )

        Silian_top_players = []
        for Silian_row in Silian_top_rows:
            Silian_score_value = int(Silian_row.score or 0)
            if Silian_score_value <= 0:
                continue
            Silian_top_players.append(
                {
                    "username": Silian_row.username,
                    "score": Silian_score_value,
                    "solves": int(Silian_row.solves or 0),
                    "has_profile": True,
                }
            )

        if not Silian_top_players:
            Silian_placeholder_primary = SiteSetting.get_value(
                "home.leaderboard.placeholder_primary",
                "等待登场",
            )
            Silian_placeholder_secondary = SiteSetting.get_value(
                "home.leaderboard.placeholder_secondary",
                "期待你的加入",
            )
            Silian_top_players = [
                {"username": Silian_placeholder_primary, "score": 0, "solves": 0, "has_profile": False},
                {"username": Silian_placeholder_secondary, "score": 0, "solves": 0, "has_profile": False},
            ]

        Silian_categories = (
            ChallengeCategory.query.filter_by(is_active=True)
            .order_by(ChallengeCategory.display_order.desc(), ChallengeCategory.id.asc())
            .all()
        )

        Silian_category_counts = {
            Silian_row.category: Silian_row.count
            for Silian_row in (
                db.session.query(
                    Challenge.category.label("category"),
                    func.count(Challenge.id).label("count"),
                )
                .filter(Challenge.is_visible.is_(True))
                .group_by(Challenge.category)
                .all()
            )
        }

        Silian_featured_categories = []
        for Silian_category in Silian_categories:
            Silian_featured_categories.append(
                {
                    "category": Silian_category.label,
                    "value": Silian_category.value,
                    "count": Silian_category_counts.get(Silian_category.value, 0),
                    "description": Silian_category.description,
                }
            )
            if len(Silian_featured_categories) == 4:
                break

        Silian_event_overview = SiteEvent.query.order_by(SiteEvent.id.asc()).first()
        if Silian_event_overview is None:
            Silian_event_overview = SiteEvent(
                title=DEFAULT_EVENT_OVERVIEW["title"],
                date_range=DEFAULT_EVENT_OVERVIEW["date_range"],
                location=DEFAULT_EVENT_OVERVIEW["location"],
                cta_label=DEFAULT_EVENT_OVERVIEW["cta_label"],
                cta_link=DEFAULT_EVENT_OVERVIEW["cta_link"],
                cta_note=DEFAULT_EVENT_OVERVIEW.get("cta_note"),
            )

        Silian_news_items = (
            SiteAnnouncement.query.filter_by(is_visible=True)
            .order_by(SiteAnnouncement.display_order.desc(), SiteAnnouncement.id.desc())
            .all()
        )

        Silian_news_payload = [
            {
                "title": Silian_item.title,
                "category": Silian_item.category,
                "description": Silian_item.description,
                "date": Silian_item.display_date,
            }
            for Silian_item in Silian_news_items
        ]

        Silian_leaderboard_tagline = SiteSetting.get_value(
            "home.leaderboard.tagline",
            "想要上榜？完成任意题目即可累计积分，登录后台查看详细成绩。",
        )
        Silian_contact_email = SiteSetting.get_value("home.contact.cta_email", "hi@nekoctf.com")

        return render_template(
            "index.html",
            event_name=current_app.config["EVENT_NAME"],
            highlight_stats=Silian_highlight_stats,
            top_players=Silian_top_players,
            featured_categories=Silian_featured_categories,
            event_overview=Silian_event_overview,
            news_items=Silian_news_payload,
            leaderboard_tagline=Silian_leaderboard_tagline,
            contact_email=Silian_contact_email,
        )

    @app.route("/about", endpoint="public.about")
    def about():
        return render_template(
            "about.html",
            event_name=current_app.config["EVENT_NAME"],
        )

    @app.route("/leaderboard", endpoint="public.leaderboard")
    @cache.cached(timeout=LEADERBOARD_CACHE_TIMEOUT, key_prefix=LEADERBOARD_CACHE_KEY)
    def leaderboard():
        Silian_awarded_sum = func.coalesce(
            func.sum(
                case(
                    (Submission.is_correct.is_(True), func.coalesce(Submission.awarded_points, 0)),
                    else_=0,
                )
            ),
            0,
        )
        Silian_score_expr = Silian_awarded_sum + func.coalesce(User.bonus_points, 0)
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

        Silian_rows = (
            db.session.query(
                User.username.label("team"),
                Silian_score_expr.label("score"),
                Silian_last_submit_expr.label("last_submit"),
                Silian_solves_expr.label("solves"),
            )
            .outerjoin(Submission, Submission.user_id == User.id)
            .group_by(User.id)
            .order_by(Silian_score_expr.desc(), nulls_last(Silian_last_submit_expr.asc()), User.username.asc())
        )

        Silian_leaderboard_data = []
        for Silian_row in Silian_rows:
            Silian_score_value = int(Silian_row.score or 0)
            Silian_leaderboard_data.append(
                {
                    "team": Silian_row.team,
                    "score": Silian_score_value,
                    "solves": int(Silian_row.solves or 0),
                    "last_submit": Silian_row.last_submit.strftime("%Y-%m-%d %H:%M") if Silian_row.last_submit else "--",
                }
            )

        return render_template(
            "leaderboard.html",
            event_name=current_app.config["EVENT_NAME"],
            leaderboard=Silian_leaderboard_data,
        )

    @app.route("/challenges", endpoint="public.challenges")
    def challenges():
        Silian_visible_challenges = Challenge.query.filter_by(is_visible=True).order_by(Challenge.id.asc()).all()
        Silian_user_progress: dict[int, dict[str, object]] = {}
        if current_user.is_authenticated:
            Silian_solved_submissions = Submission.query.filter_by(user_id=current_user.id, is_correct=True).all()
            for Silian_submission in Silian_solved_submissions:
                Silian_entry = Silian_user_progress.setdefault(
                    Silian_submission.challenge_id,
                    {"stage_ids": set(), "legacy": False},
                )
                if Silian_submission.challenge_flag_id:
                    Silian_entry["stage_ids"].add(Silian_submission.challenge_flag_id)
                else:
                    Silian_entry["legacy"] = True

            for Silian_entry in Silian_user_progress.values():
                Silian_stage_ids = Silian_entry.get("stage_ids", set())
                if isinstance(Silian_stage_ids, set):
                    Silian_solved_count = len(Silian_stage_ids)
                    Silian_entry["stage_ids"] = list(Silian_stage_ids)
                else:
                    Silian_solved_count = len(Silian_stage_ids or [])
                Silian_entry["solved_count"] = Silian_solved_count

        return render_template(
            "challenges.html",
            event_name=current_app.config["EVENT_NAME"],
            challenges=Silian_visible_challenges,
            user_progress=Silian_user_progress,
        )

    @app.route("/submit", methods=["GET", "POST"], endpoint="public.submit")
    def submit():
        if request.method == "POST":
            Silian_team_name = request.form.get("team_name", "").strip()
            Silian_contact_email = request.form.get("contact_email", "").strip()
            Silian_message = request.form.get("message", "").strip()

            if not Silian_team_name or not Silian_contact_email or not Silian_message:
                flash("请填写完整的提交信息喵～", "error")
                return redirect(url_for("public.submit"))

            Silian_submission_payload = {
                "team_name": Silian_team_name,
                "contact_email": Silian_contact_email,
                "message": Silian_message,
            }

            try:
                send_submission_email(Silian_submission_payload)
                flash("我们已经收到你的题目提交，感谢你的贡献喵！", "success")
            except Exception as exc:  # pragma: no cover - defensive fallback
                Silian_logger.warning("Email sending failed, falling back to manual instructions: %s", exc)
                organizer_email = current_app.config.get("ORGANIZER_EMAIL")
                flash(
                    f"邮件服务暂未配置成功，请直接发送题目到 {organizer_email}，非常感谢喵！",
                    "warning",
                )

            return redirect(url_for("public.submit"))

        organizer_email = current_app.config.get("ORGANIZER_EMAIL")
        Silian_mailto_link = f"mailto:{organizer_email}?subject=NekoCTF%202025%20%E9%A2%98%E7%9B%AE%E6%8F%90%E4%BA%A4"

        return render_template(
            "submit.html",
            event_name=current_app.config["EVENT_NAME"],
            organizer_email=organizer_email,
            mailto_link=Silian_mailto_link,
        )

    @app.route("/challenges/<int:challenge_id>", methods=["GET", "POST"], endpoint="public.challenge_detail")
    def challenge_detail(challenge_id: int):
        Silian_challenge_id = challenge_id
        challenge = db.session.get(Challenge, Silian_challenge_id)
        if challenge is None:
            abort(404)

        if not challenge.is_visible and (not current_user.is_authenticated or not current_user.is_admin):
            abort(404)

        Silian_solved_stage_ids: set[int] = set()
        Silian_legacy_solved = False
        if current_user.is_authenticated:
            Silian_solved_rows = (
                Submission.query.filter_by(
                    user_id=current_user.id,
                    challenge_id=challenge.id,
                    is_correct=True,
                )
                .with_entities(Submission.challenge_flag_id)
                .all()
            )
            for Silian_row in Silian_solved_rows:
                if Silian_row.challenge_flag_id is None:
                    Silian_legacy_solved = True
                else:
                    Silian_solved_stage_ids.add(Silian_row.challenge_flag_id)

        Silian_total_stage_count = len(challenge.flags)
        Silian_solved_stage_count = len(Silian_solved_stage_ids)
        Silian_solved = Silian_solved_stage_count == Silian_total_stage_count if Silian_total_stage_count else Silian_legacy_solved

        Silian_stage_progress = {
            "total_count": Silian_total_stage_count,
            "solved_count": Silian_solved_stage_count,
            "has_partial": Silian_total_stage_count > 0 and 0 < Silian_solved_stage_count < Silian_total_stage_count,
        }

        if request.method == "POST":
            if not current_user.is_authenticated:
                flash("请先登录后再提交 flag 喵～", "warning")
                return redirect(
                    url_for(
                        "public.login",
                        next=url_for("public.challenge_detail", challenge_id=challenge.id),
                    )
                )
            
            if not current_user.email_verified and not current_user.is_admin:
                flash("请先验证邮箱后再提交 flag 喵～", "warning")
                return redirect(url_for("public.challenge_detail", challenge_id=challenge.id))

            Silian_flag = request.form.get("flag", "").strip()
            if not Silian_flag:
                flash("请填写 flag 喵～", "error")
                return redirect(url_for("public.challenge_detail", challenge_id=challenge.id))

            matched_stage = challenge.match_flag(Silian_flag)

            if matched_stage is not None:
                Silian_already_stage = Submission.query.filter_by(
                    user_id=current_user.id,
                    challenge_id=challenge.id,
                    challenge_flag_id=matched_stage.id,
                    is_correct=True,
                ).first()

                if Silian_already_stage:
                    flash(f"你已经解锁 {matched_stage.label} 喵，继续探索其它阶段吧！", "info")
                    return redirect(url_for("public.challenge_detail", challenge_id=challenge.id))

                Silian_submission = Submission(
                    user_id=current_user.id,
                    challenge_id=challenge.id,
                    flag_submitted=Silian_flag,
                    is_correct=True,
                    challenge_flag_id=matched_stage.id,
                    awarded_points=matched_stage.points,
                )
                db.session.add(Silian_submission)
                db.session.commit()
                invalidate_public_cache()

                stage_prefix = (
                    f"成功解锁 {matched_stage.label}" if Silian_total_stage_count > 1 else f"成功解决 {challenge.title}"
                )
                flash(
                    f"恭喜喵！{stage_prefix}，获得 {matched_stage.points} 分。",
                    "success",
                )
                return redirect(url_for("public.challenge_detail", challenge_id=challenge.id))

            Silian_is_correct = challenge.verify_flag(Silian_flag)

            if Silian_is_correct and Silian_legacy_solved:
                flash("你已经完成这道题目啦，继续挑战其它题目喵～", "info")
                return redirect(url_for("public.challenge_detail", challenge_id=challenge.id))

            Silian_submission = Submission(
                user_id=current_user.id,
                challenge_id=challenge.id,
                flag_submitted=Silian_flag,
                is_correct=Silian_is_correct,
                awarded_points=challenge.points if Silian_is_correct else None,
            )
            db.session.add(Silian_submission)
            db.session.commit()

            if Silian_is_correct:
                invalidate_public_cache()
                flash(f"恭喜喵！成功解决 {challenge.title}，获得 {challenge.points} 分。", "success")
            else:
                flash("flag 不正确，再试一次喵～", "error")

            return redirect(url_for("public.challenge_detail", challenge_id=challenge.id))

        Silian_hints = (
            ChallengeHint.query.filter_by(challenge_id=challenge.id)
            .order_by(ChallengeHint.order.asc(), ChallengeHint.id.asc())
            .all()
        )

        return render_template(
            "challenge_detail.html",
            event_name=current_app.config["EVENT_NAME"],
            challenge=challenge,
            solved=Silian_solved,
            solved_stage_ids=Silian_solved_stage_ids,
            flags=challenge.flags,
            stage_progress=Silian_stage_progress,
            legacy_solved=Silian_legacy_solved,
            hints=Silian_hints,
        )

    def _render_error_page(
        status_code: int,
        *,
        title: str,
        message: str,
        detail: str | None = None,
        suggestions: list[str] | None = None,
        extra_links: list[dict[str, str]] | None = None,
    ):
        Silian_status_code = status_code
        Silian_title = title
        Silian_message = message
        Silian_detail = detail
        Silian_suggestions = suggestions
        Silian_extra_links = extra_links
        Silian_support_email = (
            current_app.config.get("SUPPORT_EMAIL")
            or current_app.config.get("ORGANIZER_EMAIL")
            or current_app.config.get("ADMIN_EMAIL")
        )

        return (
            render_template(
                "errors/error.html",
                event_name=current_app.config["EVENT_NAME"],
                status_code=Silian_status_code,
                title=Silian_title,
                message=Silian_message,
                detail=Silian_detail,
                suggestions=list(Silian_suggestions or ()),
                extra_links=list(Silian_extra_links or ()),
                support_email=Silian_support_email,
                request_path=request.path,
            ),
            Silian_status_code,
        )
    
    @app.errorhandler(404)
    def handle_not_found(Silian_error):
        Silian_description = getattr(Silian_error, "description", None)
        return _render_error_page(
            404,
            title="页面走丢了喵～",
            message="我们在二次元和三次元之间找了好几圈，还是没发现这个地址。",
            detail=Silian_description,
            suggestions=[
                "检查一下链接是否有小爪子打错了",
                "回到主页重新选择入口",
                "前往题目列表继续练级",
            ],
            extra_links=[
                {"href": url_for("public.home"), "label": "返回喵城主页"},
                {"href": url_for("public.challenges"), "label": "探索题目列表"},
                {"href": url_for("public.leaderboard"), "label": "看看排行榜"},
            ],
        )

    @app.errorhandler(500)
    def handle_internal_error(Silian_error):  # pragma: no cover - exercised during tests
        Silian_description = getattr(Silian_error, "description", None)
        return _render_error_page(
            500,
            title="服务器有点晕喵…",
            message="后台小喵正努力修复，请稍候再试。",
            detail=Silian_description,
            suggestions=[
                "稍等片刻再刷新一次",
                "把遇到的问题告诉组织者",
            ],
            extra_links=[
                {"href": url_for("public.home"), "label": "返回主页"},
                {"href": url_for("public.about"), "label": "了解赛事详情"},
            ],
        )

    @app.errorhandler(403)
    def handle_forbidden(Silian_error):
        Silian_description = getattr(Silian_error, "description", None)
        return _render_error_page(
            403,
            title="这里需要管理喵牌",
            message="你似乎还没有访问这个页面的权限。",
            detail=Silian_description,
            suggestions=[
                "确认账号是否已登录",
                "如需管理权限请联系组织者",
            ],
            extra_links=[
                {"href": url_for("public.login"), "label": "前往登录"},
                {"href": url_for("public.register"), "label": "注册参赛帐号"},
            ],
        )


__all__ = ["register_public_routes"]
