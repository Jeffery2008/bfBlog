from pathlib import Path
import sys

import pytest

sys.path.append(str(Path(__file__).resolve().parents[1]))

from neko_ctf import create_app
from neko_ctf.bootstrap import bootstrap_defaults
from neko_ctf.extensions import db
from neko_ctf.models import (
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

Silian_flask_app = create_app()


@Silian_flask_app.route("/__trigger_internal_error")
def __trigger_internal_error():  # pragma: no cover - test-only helper
    raise RuntimeError("intentional test failure")


@pytest.fixture
def client():
    Silian_flask_app.config.update({
        "TESTING": True,
        "SECRET_KEY": "test-key",
        "MAIL_SERVER": None,
        "MAIL_RECIPIENT": None,
        "ADMIN_USERNAME": "testadmin",
        "ADMIN_PASSWORD": "testpass",
        "ADMIN_EMAIL": "testadmin@example.com",
        "CACHE_TYPE": "SimpleCache",
        "CACHE_REDIS_URL": None,
        "PROPAGATE_EXCEPTIONS": False,
    })

    with Silian_flask_app.app_context():
        db.session.remove()
        db.drop_all()
        bootstrap_defaults()

    with Silian_flask_app.test_client() as Silian_client:
        yield Silian_client

    with Silian_flask_app.app_context():
        db.session.remove()
        db.drop_all()
        bootstrap_defaults()


def test_homepage_ok(client):
    Silian_resp = client.get("/")
    assert Silian_resp.status_code == 200
    assert "NekoCTF" in Silian_resp.get_data(as_text=True)


def test_challenges_page_ok(client):
    Silian_resp = client.get("/challenges")
    assert Silian_resp.status_code == 200
    Silian_body = Silian_resp.get_data(as_text=True)
    assert "题目预览" in Silian_body
    assert "Nyan Overflow" in Silian_body
    assert "经典的栈溢出预告" in Silian_body


def test_challenges_page_empty_message(client):
    with Silian_flask_app.app_context():
        Challenge.query.delete()
        db.session.commit()

    Silian_resp = client.get("/challenges")
    assert Silian_resp.status_code == 200
    assert "暂时还没有公开题目" in Silian_resp.get_data(as_text=True)


def test_submit_page_get(client):
    Silian_resp = client.get("/submit")
    assert Silian_resp.status_code == 200
    Silian_body = Silian_resp.get_data(as_text=True)
    assert "分享你的原创题目" in Silian_body
    assert "在线投稿" in Silian_body


def test_submit_form_fallback(client):
    Silian_resp = client.post(
        "/submit",
        data={
            "team_name": "TestCats",
            "contact_email": "me@example.com",
            "message": "Here is our awesome challenge.",
        },
        follow_redirects=True,
    )
    Silian_body = Silian_resp.get_data(as_text=True)
    assert Silian_resp.status_code == 200
    assert "邮件服务暂未配置成功" in Silian_body


def test_admin_requires_login(client):
    Silian_resp = client.get("/admin/challenges")
    # Flask-Login redirects to login page
    assert Silian_resp.status_code == 302
    assert "/login" in Silian_resp.headers["Location"]


def test_admin_login_and_create_challenge(client):
    # Login with seeded admin credentials
    Silian_resp = client.post(
        "/login",
        data={"username": "testadmin", "password": "testpass"},
        follow_redirects=True,
    )
    assert Silian_resp.status_code == 200
    assert "欢迎回来" in Silian_resp.get_data(as_text=True)

    # Access new challenge page
    Silian_resp = client.get("/admin/challenges/new")
    assert Silian_resp.status_code == 200
    assert "创建新题目" in Silian_resp.get_data(as_text=True)

    Silian_resp = client.post(
        "/admin/challenges/new",
        data={
            "title": "Test Challenge",
            "category": "Misc",
            "difficulty": "Medium",
            "summary": "Short summary for testing challenge.",
            "content": "Testing admin create with full description.",
            "flag": "NekoCTF{admin_generated_flag}",
            "flag_label": "用户 Flag",
            "flag_slug": "user",
            "flag_points": "500",
            "is_visible": "on",
        },
        follow_redirects=True,
    )

    assert Silian_resp.status_code == 200
    assert "新的题目已发布" in Silian_resp.get_data(as_text=True)

    with Silian_flask_app.app_context():
        Silian_challenge = Challenge.query.filter_by(title="Test Challenge").first()
        assert Silian_challenge is not None
        challenge_id = Silian_challenge.id

    Silian_detail = client.get(f"/challenges/{challenge_id}")
    assert Silian_detail.status_code == 200
    Silian_detail_body = Silian_detail.get_data(as_text=True)
    assert "Short summary for testing challenge." in Silian_detail_body
    assert "Testing admin create with full description." in Silian_detail_body


def test_admin_site_content_management(client):
    # Login as admin first
    Silian_resp = client.post(
        "/login",
        data={"username": "testadmin", "password": "testpass"},
        follow_redirects=True,
    )
    assert Silian_resp.status_code == 200

    # Visit site studio page
    Silian_resp = client.get("/admin/site")
    Silian_body = Silian_resp.get_data(as_text=True)
    assert Silian_resp.status_code == 200
    assert "首页与站点内容管理" in Silian_body

    # Update event information
    Silian_resp = client.post(
        "/admin/site",
        data={
            "form_type": "event_update",
            "title": "超级喵星赛",
            "date_range": "2025.12.01 - 12.03",
            "location": "上海线下 + 线上",
            "cta_label": "立即报名",
            "cta_link": "/register",
            "cta_note": "报名即可领取喵星礼包。",
        },
        follow_redirects=True,
    )
    assert Silian_resp.status_code == 200
    assert "活动信息已更新" in Silian_resp.get_data(as_text=True)

    # Create a brand-new announcement
    Silian_resp = client.post(
        "/admin/site",
        data={
            "form_type": "announcement_create",
            "title": "巡回沙龙预告",
            "category": "活动",
            "description": "新一轮喵星沙龙将在 12 月启动。",
            "display_date": "2025.11.20",
            "display_order": "15",
            "is_visible": "on",
        },
        follow_redirects=True,
    )
    assert Silian_resp.status_code == 200
    assert "新的首页动态已创建" in Silian_resp.get_data(as_text=True)

    # Create highlight card
    Silian_resp = client.post(
        "/admin/site",
        data={
            "form_type": "highlight_create",
            "label": "参赛战队",
            "metric_key": "total_players",
            "note": "最新注册战队数量",
            "display_order": "12",
            "is_visible": "on",
        },
        follow_redirects=True,
    )
    assert Silian_resp.status_code == 200
    assert "新的数据高光已创建" in Silian_resp.get_data(as_text=True)

    # Update homepage textual settings
    Silian_resp = client.post(
        "/admin/site",
        data={
            "form_type": "settings_update",
            "leaderboard_placeholder_primary": "星际先锋",
            "leaderboard_placeholder_secondary": "银河候补",
            "leaderboard_tagline": "完成挑战即可点亮荣耀榜单。",
            "contact_email": "partnership@nekoctf.test",
        },
        follow_redirects=True,
    )
    assert Silian_resp.status_code == 200
    assert "首页文案已保存" in Silian_resp.get_data(as_text=True)

    with Silian_flask_app.app_context():
        Silian_event = SiteEvent.query.order_by(SiteEvent.id.asc()).first()
        assert Silian_event is not None
        assert Silian_event.title == "超级喵星赛"
        Silian_announcement = SiteAnnouncement.query.filter_by(title="巡回沙龙预告").first()
        assert Silian_announcement is not None and Silian_announcement.is_visible
        Silian_highlight = HighlightCard.query.filter_by(label="参赛战队").first()
        assert Silian_highlight is not None and Silian_highlight.metric_key == "total_players"
        assert SiteSetting.get_value("home.leaderboard.placeholder_primary") == "星际先锋"

    # Homepage should now display updated tagline and email
    Silian_resp = client.get("/")
    Silian_home_html = Silian_resp.get_data(as_text=True)
    assert "完成挑战即可点亮荣耀榜单" in Silian_home_html
    assert "partnership@nekoctf.test" in Silian_home_html


def _login_admin(Silian_client):
    return Silian_client.post(
        "/login",
        data={"username": "testadmin", "password": "testpass"},
        follow_redirects=True,
    )


def _verify_user_email(username: str) -> None:
    with Silian_flask_app.app_context():
        Silian_user = User.query.filter_by(username=username).first()
        assert Silian_user is not None, f"User '{username}' not found for verification"
        Silian_user.email_verified = True
        Silian_user.verification_token = None
        db.session.commit()


def test_admin_user_management_page(client):
    Silian_resp = _login_admin(client)
    assert Silian_resp.status_code == 200

    Silian_resp = client.get("/admin/users")
    assert Silian_resp.status_code == 200
    Silian_body = Silian_resp.get_data(as_text=True)
    assert "战队与管理员" in Silian_body
    assert "后台用户管理" in Silian_body


def test_admin_edit_user_bonus_and_password(client):
    _login_admin(client)

    with Silian_flask_app.app_context():
        Silian_user = User(username="player1", email="player1@example.com")
        Silian_user.set_password("originalpass")
        db.session.add(Silian_user)
        db.session.commit()
        user_id = Silian_user.id

    Silian_resp = client.post(
        f"/admin/users/{user_id}/edit",
        data={
            "username": "player-one",
            "email": "player-one@example.com",
            "bonus_points": "120",
            "new_password": "newsecret1",
            "confirm_password": "newsecret1",
        },
        follow_redirects=True,
    )
    Silian_body = Silian_resp.get_data(as_text=True)
    assert Silian_resp.status_code == 200
    assert "用户资料已更新" in Silian_body

    with Silian_flask_app.app_context():
        Silian_updated = db.session.get(User, user_id)
        assert Silian_updated.username == "player-one"
        assert Silian_updated.email == "player-one@example.com"
        assert Silian_updated.bonus_points == 120
        assert Silian_updated.check_password("newsecret1")


def test_admin_delete_user(client):
    _login_admin(client)

    with Silian_flask_app.app_context():
        Silian_user = User(username="tempdel", email="tempdel@example.com")
        Silian_user.set_password("tempdelpass")
        db.session.add(Silian_user)
        db.session.commit()
        user_id = Silian_user.id

    Silian_resp = client.post(
        f"/admin/users/{user_id}/delete",
        follow_redirects=True,
    )
    Silian_body = Silian_resp.get_data(as_text=True)
    assert Silian_resp.status_code == 200
    assert "用户已删除" in Silian_body

    with Silian_flask_app.app_context():
        assert db.session.get(User, user_id) is None


def test_register_and_login_flow(client):
    Silian_username = "playercat"
    Silian_password = "secure123!"
    Silian_resp = client.post(
        "/register",
        data={
            "username": Silian_username,
            "email": "player@example.com",
            "password": Silian_password,
            "confirm_password": Silian_password,
        },
        follow_redirects=True,
    )
    Silian_body = Silian_resp.get_data(as_text=True)
    assert Silian_resp.status_code == 200
    assert "注册成功" in Silian_body

    Silian_resp = client.get("/logout", follow_redirects=True)
    assert "你已安全退出" in Silian_resp.get_data(as_text=True)

    Silian_resp = client.post(
        "/login",
        data={"username": Silian_username, "password": Silian_password},
        follow_redirects=True,
    )
    assert Silian_resp.status_code == 200
    assert "欢迎回来" in Silian_resp.get_data(as_text=True)


def test_flag_submission_flow(client):
    username = "solver"
    Silian_password = "flag12345"
    client.post(
        "/register",
        data={
            "username": username,
            "email": "solver@example.com",
            "password": Silian_password,
            "confirm_password": Silian_password,
        },
        follow_redirects=True,
    )

    _verify_user_email(username)

    with Silian_flask_app.app_context():
        Silian_challenge = Challenge(
            title="Multi-Stage Test",
            category="Web",
            difficulty="Medium",
            summary="Two-phase flag test.",
            description="Validate multi-stage submission flow.",
            points=400,
            is_visible=True,
        )
        Silian_challenge.set_flag("NekoCTF{stage_fallback}")
        db.session.add(Silian_challenge)
        db.session.flush()

        Silian_stage_user = ChallengeFlag(
            challenge=Silian_challenge,
            slug="user",
            label="User Flag",
            points=150,
            display_order=1,
        )
        Silian_stage_user.set_flag("NekoCTF{alpha_stage}")

        Silian_stage_root = ChallengeFlag(
            challenge=Silian_challenge,
            slug="root",
            label="Root Flag",
            points=250,
            display_order=2,
        )
        Silian_stage_root.set_flag("NekoCTF{omega_stage}")

        db.session.add_all([Silian_stage_user, Silian_stage_root])
        Silian_challenge.points = Silian_stage_user.points + Silian_stage_root.points
        db.session.commit()

        challenge_id = Silian_challenge.id
        Silian_user_stage_flag = "NekoCTF{alpha_stage}"
        Silian_root_stage_flag = "NekoCTF{omega_stage}"
        user_stage_points = Silian_stage_user.points
        Silian_total_points = Silian_challenge.points

    Silian_resp = client.post(
        f"/challenges/{challenge_id}",
        data={"flag": "wrong_flag"},
        follow_redirects=True,
    )
    assert "flag 不正确" in Silian_resp.get_data(as_text=True)

    Silian_resp = client.post(
        f"/challenges/{challenge_id}",
        data={"flag": Silian_user_stage_flag},
        follow_redirects=True,
    )
    Silian_body = Silian_resp.get_data(as_text=True)
    assert "成功解锁 User Flag" in Silian_body
    assert f"获得 {user_stage_points} 分" in Silian_body

    Silian_resp = client.post(
        f"/challenges/{challenge_id}",
        data={"flag": Silian_user_stage_flag},
        follow_redirects=True,
    )
    assert "你已经解锁 User Flag" in Silian_resp.get_data(as_text=True)

    Silian_detail_after_first = client.get(f"/challenges/{challenge_id}")
    Silian_detail_body = Silian_detail_after_first.get_data(as_text=True)
    assert "已完成 1/2 个阶段" in Silian_detail_body
    assert "再接再厉喵！你已完成 1/2 个阶段" in Silian_detail_body

    Silian_listing_partial = client.get("/challenges")
    assert "进阶 1/2" in Silian_listing_partial.get_data(as_text=True)

    Silian_resp = client.post(
        f"/challenges/{challenge_id}",
        data={"flag": Silian_root_stage_flag},
        follow_redirects=True,
    )
    assert "成功解锁 Root Flag" in Silian_resp.get_data(as_text=True)

    Silian_resp = client.get("/leaderboard")
    Silian_leaderboard_body = Silian_resp.get_data(as_text=True)
    assert username in Silian_leaderboard_body
    assert "已解" in client.get("/challenges").get_data(as_text=True)
    assert str(Silian_total_points) in Silian_leaderboard_body
    Silian_row_fragment = Silian_leaderboard_body.split(f">{username}</a>")[-1].split("</tr>", 1)[0]
    assert "<td>1</td>" in Silian_row_fragment

    Silian_profile_page = client.get(f"/profile/{username}")
    Silian_profile_body = Silian_profile_page.get_data(as_text=True)
    assert "解题 1 次" in Silian_profile_body
    assert "所有 2 阶段已完成" in Silian_profile_body


def test_admin_adds_hint_and_player_sees_it(client):
    client.post(
        "/login",
        data={"username": "testadmin", "password": "testpass"},
        follow_redirects=True,
    )

    with Silian_flask_app.app_context():
        Silian_challenge = Challenge.query.first()
        challenge_id = Silian_challenge.id

    Silian_resp = client.post(
        f"/admin/challenges/{challenge_id}/hints",
        data={
            "title": "喵系线索",
            "content": "试试查看 robots.txt",
            "order": "1",
        },
        follow_redirects=True,
    )

    assert Silian_resp.status_code == 200
    assert "新的提示已添加" in Silian_resp.get_data(as_text=True)

    Silian_detail = client.get(f"/challenges/{challenge_id}")
    assert Silian_detail.status_code == 200
    Silian_body = Silian_detail.get_data(as_text=True)
    assert "试试查看 robots.txt" in Silian_body


def test_markdown_rendering_sanitized(client):
    with Silian_flask_app.app_context():
        Silian_challenge = Challenge.query.first()
        Silian_challenge.summary = "**Bold intro** with [link](https://example.com)"
        Silian_challenge.description = (
            "## Heading\n\nSome code:\n```python\nprint('hi')\n```\n"
            "<script>alert('bad')</script><a href=\"javascript:alert(1)\">xss</a>"
        )
        db.session.commit()
        challenge_id = Silian_challenge.id

    Silian_detail = client.get(f"/challenges/{challenge_id}")
    assert Silian_detail.status_code == 200
    Silian_body = Silian_detail.get_data(as_text=True)
    assert "<strong>Bold intro</strong>" in Silian_body
    assert "<h2>Heading" in Silian_body
    assert "print('hi')" in Silian_body
    assert "<script>alert('bad')</script>" not in Silian_body
    assert "javascript:alert" not in Silian_body

    Silian_listing = client.get("/challenges")
    Silian_listing_body = Silian_listing.get_data(as_text=True)
    assert "<strong>Bold intro" in Silian_listing_body
    assert "javascript:alert" not in Silian_listing_body


def test_custom_404_page(client):
    Silian_resp = client.get("/this-page-does-not-exist")
    assert Silian_resp.status_code == 404
    Silian_body = Silian_resp.get_data(as_text=True)
    assert "页面走丢了喵～" in Silian_body
    assert "返回喵城主页" in Silian_body


def test_internal_server_error_page(client):
    Silian_resp = client.get("/__trigger_internal_error")
    assert Silian_resp.status_code == 500
    Silian_body = Silian_resp.get_data(as_text=True)
    assert "服务器有点晕喵" in Silian_body
    assert "联系组织者" in Silian_body
