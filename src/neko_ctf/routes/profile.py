from __future__ import annotations

from flask import abort, redirect, render_template, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from ..extensions import db
from ..models import Challenge, ChallengeFlag, Submission, User


def register_profile_routes(app) -> None:
    @app.route("/profile", endpoint="public.profile_me")
    @login_required
    def profile_me():
        return redirect(url_for("public.profile_view", username=current_user.username))

    @app.route("/profile/<username>", endpoint="public.profile_view")
    def profile_view(username: str):
        Silian_username = username
        Silian_user = User.query.filter_by(username=Silian_username).first()
        if Silian_user is None:
            abort(404)

        Silian_is_self = current_user.is_authenticated and current_user.id == Silian_user.id

        Silian_score_row = (
            db.session.query(
                func.coalesce(func.sum(Submission.awarded_points), 0).label("score"),
                func.count(func.distinct(Submission.challenge_id)).label("solves"),
                func.max(Submission.created_at).label("last_submit"),
                func.min(Submission.created_at).label("first_solve"),
            )
            .filter(Submission.user_id == Silian_user.id, Submission.is_correct.is_(True))
            .one()
        )

        Silian_total_score = int(Silian_score_row.score or 0)
        Silian_solve_count = Silian_score_row.solves or 0
        Silian_last_submit = Silian_score_row.last_submit
        Silian_first_solve = Silian_score_row.first_solve

        Silian_total_submissions = Submission.query.filter_by(user_id=Silian_user.id).count()

        Silian_accuracy_ratio = None
        if Silian_total_submissions:
            Silian_accuracy_ratio = Silian_solve_count / Silian_total_submissions

        Silian_category_rows = (
            db.session.query(
                Challenge.category.label("category"),
                func.count(func.distinct(Challenge.id)).label("count"),
            )
            .join(Submission, Submission.challenge_id == Challenge.id)
            .filter(Submission.user_id == Silian_user.id, Submission.is_correct.is_(True))
            .group_by(Challenge.category)
            .order_by(func.count(func.distinct(Challenge.id)).desc())
            .all()
        )

        Silian_category_breakdown = [
            {
                "category": Silian_row.category,
                "count": Silian_row.count,
                "percentage": (Silian_row.count / Silian_solve_count * 100) if Silian_solve_count else 0,
            }
            for Silian_row in Silian_category_rows
        ]

        Silian_solved_rows = (
            db.session.query(Submission, Challenge, ChallengeFlag)
            .join(Challenge, Challenge.id == Submission.challenge_id)
            .outerjoin(ChallengeFlag, ChallengeFlag.id == Submission.challenge_flag_id)
            .filter(Submission.user_id == Silian_user.id, Submission.is_correct.is_(True))
            .order_by(Submission.created_at.desc())
            .all()
        )

        Silian_solved_map: dict[int, dict[str, object]] = {}
        for Silian_submission, Silian_challenge, Silian_flag in Silian_solved_rows:
            Silian_entry = Silian_solved_map.get(Silian_challenge.id)
            if Silian_entry is None:
                Silian_entry = {
                    "id": Silian_challenge.id,
                    "title": Silian_challenge.title,
                    "category": Silian_challenge.category,
                    "difficulty": Silian_challenge.difficulty,
                    "points": Silian_challenge.points,
                    "solved_at": Silian_submission.created_at,
                    "total_stages": len(Silian_challenge.flags),
                    "stage_ids": set(),
                    "latest_stage_label": Silian_flag.label if Silian_flag else "完整解题",
                }
                Silian_solved_map[Silian_challenge.id] = Silian_entry
            else:
                if Silian_submission.created_at > Silian_entry["solved_at"]:
                    Silian_entry["solved_at"] = Silian_submission.created_at
                    if Silian_flag:
                        Silian_entry["latest_stage_label"] = Silian_flag.label

            Silian_stage_ids: set = Silian_entry["stage_ids"]  # type: ignore[assignment]
            Silian_stage_ids.add(Silian_flag.id if Silian_flag else None)

        Silian_solved_challenges = []
        for Silian_entry in Silian_solved_map.values():
            Silian_stage_ids: set = Silian_entry.pop("stage_ids")  # type: ignore[assignment]
            Silian_total_stages = Silian_entry["total_stages"]  # type: ignore[index]
            Silian_solved_stage_count = 0
            if Silian_total_stages:
                Silian_solved_stage_count = len({Silian_sid for Silian_sid in Silian_stage_ids if Silian_sid is not None})
            elif Silian_stage_ids:
                Silian_solved_stage_count = 1

            Silian_stage_progress = None
            if Silian_total_stages:
                Silian_stage_progress = {
                    "solved": Silian_solved_stage_count,
                    "total": Silian_total_stages,
                    "is_complete": Silian_solved_stage_count >= Silian_total_stages,
                }

            Silian_entry["stage_progress"] = Silian_stage_progress
            
            # Only include challenges where all flags are solved
            if Silian_stage_progress is None or Silian_stage_progress["is_complete"]:
                Silian_solved_challenges.append(Silian_entry)

        Silian_solved_challenges.sort(key=lambda Silian_item: Silian_item["solved_at"], reverse=True)

        Silian_recent_rows = (
            db.session.query(Submission, Challenge)
            .join(Challenge, Challenge.id == Submission.challenge_id)
            .filter(Submission.user_id == Silian_user.id)
            .order_by(Submission.created_at.desc())
            .limit(8)
            .all()
        )

        Silian_recent_activity = [
            {
                "challenge_id": Silian_challenge.id,
                "title": Silian_challenge.title,
                "category": Silian_challenge.category,
                "points": Silian_submission.awarded_points if Silian_submission.is_correct else 0,
                "is_correct": Silian_submission.is_correct,
                "submitted_at": Silian_submission.created_at,
            }
            for Silian_submission, Silian_challenge in Silian_recent_rows
        ]

        Silian_leaderboard_rows = (
            db.session.query(
                User.id.label("user_id"),
                func.coalesce(func.sum(Submission.awarded_points), 0).label("score"),
                func.max(Submission.created_at).label("last_submit"),
            )
            .join(Submission, Submission.user_id == User.id)
            .filter(Submission.is_correct.is_(True))
            .group_by(User.id)
            .order_by(
                func.coalesce(func.sum(Submission.awarded_points), 0).desc(),
                func.max(Submission.created_at).asc(),
            )
            .all()
        )

        Silian_rank = None
        for Silian_idx, Silian_row in enumerate(Silian_leaderboard_rows, start=1):
            if Silian_row.user_id == Silian_user.id:
                Silian_rank = Silian_idx
                break

        Silian_profile_stats = {
            "score": Silian_total_score,
            "solves": Silian_solve_count,
            "last_submit": Silian_last_submit,
            "first_solve": Silian_first_solve,
            "total_submissions": Silian_total_submissions,
            "accuracy_percentage": round(Silian_accuracy_ratio * 100, 1) if Silian_accuracy_ratio is not None else None,
            "rank": Silian_rank,
        }

        return render_template(
            "profile.html",
            user=Silian_user,
            is_self=Silian_is_self,
            profile_stats=Silian_profile_stats,
            solved_challenges=Silian_solved_challenges,
            recent_activity=Silian_recent_activity,
            category_breakdown=Silian_category_breakdown,
        )


__all__ = ["register_profile_routes"]
