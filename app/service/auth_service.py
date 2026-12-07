import time
import uuid
import httpx
from typing import Optional, Any
from project.config import config
from project.db import db
from project.json import json
from project.log import log
from project.request import Request
from project.secret import secret


class AuthService:
    SESSION_COOKIE_NAME = "auth_session"
    SESSION_MAX_AGE = 60 * 60 * 24 * 7

    @staticmethod
    def get_google_auth_url(state: str) -> str:
        base_url = "https://accounts.google.com/o/oauth2/v2/auth"
        params = {
            "client_id": config.google_client_id,
            "redirect_uri": config.google_redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "access_type": "offline",
            "prompt": "select_account",
            "state": state
        }
        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        return f"{base_url}?{query_string}"

    @staticmethod
    async def exchange_google_code(code: str) -> Optional[dict]:
        token_url = "https://oauth2.googleapis.com/token"
        userinfo_url = "https://www.googleapis.com/oauth2/v2/userinfo"

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                token_res = await client.post(
                    token_url,
                    data={
                        "code": code,
                        "client_id": config.google_client_id,
                        "client_secret": config.google_client_secret,
                        "redirect_uri": config.google_redirect_uri,
                        "grant_type": "authorization_code",
                    }
                )
                if token_res.status_code != 200:
                    log.error(f"Google token exchange failed: {token_res.text}")
                    return None

                token_data = token_res.json()
                access_token = token_data.get("access_token")
                if not access_token:
                    return None

                user_res = await client.get(
                    userinfo_url,
                    headers={"Authorization": f"Bearer {access_token}"}
                )
                if user_res.status_code != 200:
                    log.error(f"Google userinfo request failed: {user_res.text}")
                    return None

                return user_res.json()
        except Exception:
            log.exception("Error during Google OAuth exchange")
            return None

    @staticmethod
    def determine_role(email: str, existing_role: Optional[str] = None) -> str:
        clean_email = email.strip().lower() if email else ""
        if config.is_admin_email(clean_email):
            return "admin"
        if existing_role in ("admin", "teacher"):
            return existing_role
        return "student"

    async def find_or_create_user(self, email: str, name: Optional[str] = None, avatar: Optional[str] = None) -> Optional[dict]:
        email = email.strip().lower()
        display_name = name.strip() if name and name.strip() else email.split("@")[0].title()
        avatar_url = avatar or f"https://ui-avatars.com/api/?name={display_name}&background=6366f1&color=fff&bold=true"

        for attempt in range(2):
            try:
                existing = await db.fetchrow("SELECT * FROM users WHERE LOWER(email) = $1", email)
                if existing:
                    existing_role = existing["role"] if "role" in existing else "student"
                    role = self.determine_role(email, existing_role)
                    
                    row = await db.fetchrow(
                        """
                        UPDATE users 
                        SET name = $1, avatar = COALESCE($2, avatar), role = $3, updated_at = CURRENT_TIMESTAMP 
                        WHERE id = $4 
                        RETURNING *
                        """,
                        display_name,
                        avatar_url,
                        role,
                        existing["id"]
                    )
                    return dict(row) if row else dict(existing)
                else:
                    role = self.determine_role(email, None)
                    user_uuid = uuid.uuid4().hex
                    row = await db.fetchrow(
                        """
                        INSERT INTO users (uuid, email, name, avatar, role) 
                        VALUES ($1, $2, $3, $4, $5) 
                        RETURNING *
                        """,
                        user_uuid,
                        email,
                        display_name,
                        avatar_url,
                        role
                    )
                    return dict(row) if row else None
            except Exception as e:
                err_msg = str(e).lower()
                if "role" in err_msg or "column" in err_msg:
                    try:
                        await db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS role VARCHAR(32) NOT NULL DEFAULT 'student'")
                    except Exception:
                        pass
                else:
                    log.exception("Error in find_or_create_user")
                    return None
        return None

    @staticmethod
    def create_session_token(user: dict) -> Optional[str]:
        if not user or not user.get("id"):
            return None

        payload = {
            "id": user.get("id"),
            "uuid": user.get("uuid"),
            "email": user.get("email"),
            "name": user.get("name"),
            "avatar": user.get("avatar"),
            "role": user.get("role", "student"),
            "issued_at": int(time.time()),
        }
        json_str = json.dumps(payload)
        if not json_str:
            return None
        return secret.encrypt(json_str)

    @staticmethod
    def get_user_from_request(request: Request) -> Optional[dict]:
        token = request.cookies.get(AuthService.SESSION_COOKIE_NAME)
        if not token:
            auth_header = request.headers.get("authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header[7:].strip()

        if not token:
            return None

        decrypted = secret.decrypt(token)
        if not decrypted:
            return None

        user_data = json.loads(decrypted)
        if not isinstance(user_data, dict):
            return None

        email = user_data.get("email", "")
        if email and config.is_admin_email(email):
            user_data["role"] = "admin"

        return user_data

    async def get_admin_stats(self) -> dict:
        try:
            total_users = await db.fetchval("SELECT COUNT(*) FROM users") or 0
            total_teachers = await db.fetchval("SELECT COUNT(*) FROM users WHERE role = 'teacher'") or 0
            total_students = await db.fetchval("SELECT COUNT(*) FROM users WHERE role = 'student'") or 0
            total_tests = await db.fetchval("SELECT COUNT(*) FROM tests") or 0
            active_tests = await db.fetchval("SELECT COUNT(*) FROM tests WHERE status = 'Active'") or 0
            total_submissions = await db.fetchval("SELECT COUNT(*) FROM submissions") or 0

            return {
                "total_users": int(total_users),
                "total_teachers": int(total_teachers),
                "total_students": int(total_students),
                "total_tests": int(total_tests),
                "active_tests": int(active_tests),
                "total_submissions": int(total_submissions),
            }
        except Exception:
            log.exception("Error getting admin stats")
            return {
                "total_users": 0, "total_teachers": 0, "total_students": 0,
                "total_tests": 0, "active_tests": 0, "total_submissions": 0
            }

    async def get_teachers(self) -> list:
        try:
            rows = await db.fetch(
                """
                SELECT 
                    u.id, u.uuid, u.email, u.name, u.avatar, u.role, u.created_at, u.updated_at,
                    COALESCE(t_data.tests_count, 0) AS tests_count,
                    COALESCE(t_data.submissions_count, 0) AS submissions_count
                FROM users u
                LEFT JOIN (
                    SELECT 
                        t.user_id,
                        COUNT(DISTINCT t.id) AS tests_count,
                        COUNT(s.id) AS submissions_count
                    FROM tests t
                    LEFT JOIN submissions s ON s.test_id = t.id
                    GROUP BY t.user_id
                ) t_data ON t_data.user_id = u.id
                WHERE u.role = 'teacher'
                ORDER BY u.created_at DESC
                """
            )
            result = []
            for r in rows:
                item = dict(r)
                item["created_at_str"] = item["created_at"].strftime("%b %d, %Y") if item.get("created_at") else ""
                result.append(item)
            return result
        except Exception:
            log.exception("Error getting teachers list")
            return []

    async def add_teacher(self, email: str, name: Optional[str] = None) -> Optional[dict]:
        email = email.strip().lower()
        if not email or "@" not in email:
            return None

        display_name = name.strip() if name and name.strip() else email.split("@")[0].title()
        avatar_url = f"https://ui-avatars.com/api/?name={display_name}&background=6366f1&color=fff&bold=true"

        try:
            existing = await db.fetchrow("SELECT * FROM users WHERE LOWER(email) = $1", email)
            if existing:
                row = await db.fetchrow(
                    """
                    UPDATE users 
                    SET role = 'teacher', name = COALESCE(NULLIF($1, ''), name), updated_at = CURRENT_TIMESTAMP
                    WHERE id = $2
                    RETURNING *
                    """,
                    display_name,
                    existing["id"]
                )
                return dict(row) if row else dict(existing)
            else:
                user_uuid = uuid.uuid4().hex
                row = await db.fetchrow(
                    """
                    INSERT INTO users (uuid, email, name, avatar, role)
                    VALUES ($1, $2, $3, $4, 'teacher')
                    RETURNING *
                    """,
                    user_uuid,
                    email,
                    display_name,
                    avatar_url
                )
                return dict(row) if row else None
        except Exception:
            log.exception(f"Error adding teacher {email}")
            return None

    async def remove_teacher(self, user_id: int) -> bool:
        try:
            await db.execute(
                "UPDATE users SET role = 'student', updated_at = CURRENT_TIMESTAMP WHERE id = $1",
                int(user_id)
            )
            return True
        except Exception:
            log.exception(f"Error removing teacher {user_id}")
            return False

    async def get_all_tests_admin(self) -> list:
        try:
            rows = await db.fetch(
                """
                SELECT 
                    t.id, t.uuid, t.user_id, t.title, t.subject, t.description, 
                    t.duration, t.passing_score, t.status, t.created_at, t.updated_at,
                    u.name AS teacher_name, u.email AS teacher_email, u.avatar AS teacher_avatar,
                    COALESCE(q.q_count, 0) AS questions_count,
                    COALESCE(s.s_count, 0) AS submissions_count,
                    ROUND(COALESCE(s.avg_percentage, 0)::numeric, 1) AS avg_score
                FROM tests t
                JOIN users u ON u.id = t.user_id
                LEFT JOIN (
                    SELECT test_id, COUNT(id) AS q_count 
                    FROM questions 
                    GROUP BY test_id
                ) q ON q.test_id = t.id
                LEFT JOIN (
                    SELECT test_id, COUNT(id) AS s_count, AVG(percentage) AS avg_percentage 
                    FROM submissions 
                    GROUP BY test_id
                ) s ON s.test_id = t.id
                ORDER BY t.created_at DESC
                """
            )
            result = []
            for r in rows:
                item = dict(r)
                item["created_at_str"] = item["created_at"].strftime("%b %d, %Y") if item.get("created_at") else ""
                result.append(item)
            return result
        except Exception:
            log.exception("Error getting all tests for admin")
            return []

    async def delete_test_admin(self, test_id: int) -> bool:
        try:
            await db.execute("DELETE FROM active_tests WHERE test_id = $1", int(test_id))
            await db.execute("DELETE FROM submissions WHERE test_id = $1", int(test_id))
            await db.execute(
                "DELETE FROM options WHERE question_id IN (SELECT id FROM questions WHERE test_id = $1)",
                int(test_id)
            )
            await db.execute("DELETE FROM questions WHERE test_id = $1", int(test_id))
            await db.execute("DELETE FROM tests WHERE id = $1", int(test_id))
            return True
        except Exception:
            log.exception(f"Error deleting test {test_id} as admin")
            return False

    async def get_all_students_admin(self) -> list:
        try:
            rows = await db.fetch(
                """
                SELECT 
                    u.id, u.uuid, u.email, u.name, u.avatar, u.role, u.created_at, u.updated_at,
                    COALESCE(s_data.tests_taken, 0) AS tests_taken,
                    COALESCE(s_data.total_score, 0) AS total_score,
                    ROUND(COALESCE(s_data.avg_percentage, 0)::numeric, 1) AS avg_score
                FROM users u
                LEFT JOIN (
                    SELECT 
                        user_id, 
                        COUNT(id) AS tests_taken, 
                        SUM(score) AS total_score, 
                        AVG(percentage) AS avg_percentage 
                    FROM submissions 
                    GROUP BY user_id
                ) s_data ON s_data.user_id = u.id
                WHERE u.role = 'student'
                ORDER BY u.created_at DESC
                """
            )
            result = []
            for r in rows:
                item = dict(r)
                item["created_at_str"] = item["created_at"].strftime("%b %d, %Y") if item.get("created_at") else ""
                result.append(item)
            return result
        except Exception:
            log.exception("Error getting students list for admin")
            return []

    async def get_all_submissions_admin(self, limit: int = 100) -> list:
        try:
            rows = await db.fetch(
                """
                SELECT 
                    s.id, s.uuid, s.test_id, s.user_id, s.score, s.total_points, 
                    s.percentage, s.passed, s.time_spent, s.created_at,
                    u.name AS student_name, u.email AS student_email, u.avatar AS student_avatar,
                    t.title AS test_title, t.subject AS test_subject,
                    t_author.name AS teacher_name
                FROM submissions s
                JOIN users u ON u.id = s.user_id
                JOIN tests t ON t.id = s.test_id
                JOIN users t_author ON t_author.id = t.user_id
                ORDER BY s.created_at DESC
                LIMIT $1
                """,
                limit
            )
            result = []
            for r in rows:
                item = dict(r)
                item["created_at_str"] = item["created_at"].strftime("%b %d, %Y %H:%M") if item.get("created_at") else ""
                result.append(item)
            return result
        except Exception:
            log.exception("Error getting submissions for admin")
            return []


auth_service = AuthService()
