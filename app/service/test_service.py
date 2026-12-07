import uuid
import io
import csv
import time
import zipfile
import xml.etree.ElementTree as ET
from typing import Optional, Any
from project.db import db
from project.cache import cache
from project.json import json
from project.log import log


class TestService:
    @staticmethod
    def _is_int(val: Any) -> bool:
        try:
            int(val)
            return True
        except (ValueError, TypeError):
            return False

    async def get_test_record(self, identifier: Any) -> Optional[dict]:
        try:
            if self._is_int(identifier):
                row = await db.fetchrow("SELECT * FROM tests WHERE id = $1", int(identifier))
            else:
                row = await db.fetchrow("SELECT * FROM tests WHERE uuid = $1", str(identifier))
            return dict(row) if row else None
        except Exception:
            log.exception(f"Error getting test record: {identifier}")
            return None

    async def get_teacher_stats(self, teacher_user_id: int) -> dict:
        try:
            total_tests = await db.fetchval(
                "SELECT COUNT(*) FROM tests WHERE user_id = $1", teacher_user_id
            ) or 0
            
            total_submissions = await db.fetchval(
                """
                SELECT COUNT(s.id) 
                FROM submissions s 
                JOIN tests t ON s.test_id = t.id 
                WHERE t.user_id = $1
                """,
                teacher_user_id
            ) or 0
            
            active_tests = await db.fetchval(
                "SELECT COUNT(*) FROM tests WHERE user_id = $1 AND status = 'Active'", teacher_user_id
            ) or 0

            return {
                "total_tests": int(total_tests),
                "total_submissions": int(total_submissions),
                "active_tests": int(active_tests)
            }
        except Exception:
            log.exception("Error getting teacher stats")
            return {"total_tests": 0, "total_submissions": 0, "active_tests": 0}

    async def get_teacher_tests(self, teacher_user_id: int) -> list:
        try:
            rows = await db.fetch(
                """
                SELECT 
                    t.id, t.uuid, t.user_id, t.title, t.subject, t.description, 
                    t.duration, t.passing_score, t.status, t.created_at, t.updated_at,
                    COALESCE(q.q_count, 0) AS questions_count,
                    COALESCE(s.s_count, 0) AS submissions_count,
                    ROUND(COALESCE(s.avg_percentage, 0)::numeric, 1) AS avg_score
                FROM tests t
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
                WHERE t.user_id = $1
                ORDER BY t.created_at DESC
                """,
                teacher_user_id
            )
            result = []
            for r in rows:
                item = dict(r)
                item["created_at_str"] = item["created_at"].strftime("%b %d, %Y") if item.get("created_at") else ""
                result.append(item)
            return result
        except Exception:
            log.exception("Error getting teacher tests")
            return []

    async def get_test_details(self, identifier: Any, include_correct: bool = True) -> Optional[dict]:
        try:
            test = await self.get_test_record(identifier)
            if not test:
                return None

            test_id = test["id"]
            question_rows = await db.fetch(
                "SELECT * FROM questions WHERE test_id = $1 ORDER BY order_num ASC, id ASC",
                test_id
            )

            questions = []
            for q in question_rows:
                q_dict = dict(q)
                opt_rows = await db.fetch(
                    "SELECT * FROM options WHERE question_id = $1 ORDER BY order_num ASC, id ASC",
                    q["id"]
                )
                options = []
                for o in opt_rows:
                    o_dict = {
                        "id": o["id"],
                        "uuid": o.get("uuid"),
                        "text": o["text"],
                        "order_num": o.get("order_num", 1)
                    }
                    if include_correct:
                        o_dict["is_correct"] = o["is_correct"]
                    options.append(o_dict)

                q_dict["options"] = options
                questions.append(q_dict)

            test_data = dict(test)
            test_data["questions"] = questions
            test_data["questions_count"] = len(questions)
            test_data["created_at_str"] = test_data["created_at"].strftime("%b %d, %Y") if test_data.get("created_at") else ""
            return test_data
        except Exception:
            log.exception(f"Error getting test details: {identifier}")
            return None

    async def create_test(self, teacher_user_id: int, data: dict) -> Optional[dict]:
        try:
            test_uuid = uuid.uuid4().hex
            title = data.get("title", "").strip()
            subject = data.get("subject", "General").strip()
            description = data.get("description", "").strip()
            duration = int(data.get("duration", 30))
            passing_score = int(data.get("passing_score", 70))
            status = data.get("status", "Active").strip()

            test_row = await db.fetchrow(
                """
                INSERT INTO tests (uuid, user_id, title, subject, description, duration, passing_score, status)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                RETURNING *
                """,
                test_uuid, teacher_user_id, title, subject, description, duration, passing_score, status
            )

            if not test_row:
                return None

            test_id = test_row["id"]
            questions = data.get("questions", [])

            for q_idx, q in enumerate(questions):
                q_uuid = uuid.uuid4().hex
                q_text = q.get("text", f"Question {q_idx + 1}").strip()
                q_points = int(q.get("points", 1))
                q_order = q_idx + 1

                q_row = await db.fetchrow(
                    """
                    INSERT INTO questions (uuid, test_id, text, points, order_num)
                    VALUES ($1, $2, $3, $4, $5)
                    RETURNING id
                    """,
                    q_uuid, test_id, q_text, q_points, q_order
                )
                if not q_row:
                    continue

                q_id = q_row["id"]
                options = q.get("options", [])
                for o_idx, opt in enumerate(options):
                    opt_uuid = uuid.uuid4().hex
                    if isinstance(opt, str):
                        opt_text = opt.strip()
                        opt_correct = (o_idx == 0)
                    else:
                        opt_text = opt.get("text", "").strip()
                        opt_correct = bool(opt.get("is_correct", False))

                    await db.execute(
                        """
                        INSERT INTO options (uuid, question_id, text, is_correct, order_num)
                        VALUES ($1, $2, $3, $4, $5)
                        """,
                        opt_uuid, q_id, opt_text, opt_correct, o_idx + 1
                    )

            return await self.get_test_details(test_id, include_correct=True)
        except Exception:
            log.exception("Error creating test")
            return None

    async def update_test(self, identifier: Any, teacher_user_id: int, data: dict) -> Optional[dict]:
        try:
            test = await self.get_test_record(identifier)
            if not test:
                return None
            if test["user_id"] != teacher_user_id:
                return None

            test_id = test["id"]
            title = data.get("title", test["title"]).strip()
            subject = data.get("subject", test["subject"]).strip()
            description = data.get("description", test["description"] or "").strip()
            duration = int(data.get("duration", test["duration"]))
            passing_score = int(data.get("passing_score", test["passing_score"]))
            status = data.get("status", test["status"]).strip()

            await db.execute(
                """
                UPDATE tests 
                SET title = $1, subject = $2, description = $3, duration = $4, 
                    passing_score = $5, status = $6, updated_at = CURRENT_TIMESTAMP
                WHERE id = $7
                """,
                title, subject, description, duration, passing_score, status, test_id
            )

            questions = data.get("questions")
            if questions is not None:
                await db.execute(
                    "DELETE FROM options WHERE question_id IN (SELECT id FROM questions WHERE test_id = $1)",
                    test_id
                )
                await db.execute("DELETE FROM questions WHERE test_id = $1", test_id)

                for q_idx, q in enumerate(questions):
                    q_uuid = uuid.uuid4().hex
                    q_text = q.get("text", f"Question {q_idx + 1}").strip()
                    q_points = int(q.get("points", 1))
                    q_order = q_idx + 1

                    q_row = await db.fetchrow(
                        """
                        INSERT INTO questions (uuid, test_id, text, points, order_num)
                        VALUES ($1, $2, $3, $4, $5)
                        RETURNING id
                        """,
                        q_uuid, test_id, q_text, q_points, q_order
                    )
                    if not q_row:
                        continue

                    q_id = q_row["id"]
                    options = q.get("options", [])
                    for o_idx, opt in enumerate(options):
                        opt_uuid = uuid.uuid4().hex
                        if isinstance(opt, str):
                            opt_text = opt.strip()
                            opt_correct = (o_idx == 0)
                        else:
                            opt_text = opt.get("text", "").strip()
                            opt_correct = bool(opt.get("is_correct", False))

                        await db.execute(
                            """
                            INSERT INTO options (uuid, question_id, text, is_correct, order_num)
                            VALUES ($1, $2, $3, $4, $5)
                            """,
                            opt_uuid, q_id, opt_text, opt_correct, o_idx + 1
                        )

            return await self.get_test_details(test_id, include_correct=True)
        except Exception:
            log.exception(f"Error updating test: {identifier}")
            return None

    async def delete_test(self, identifier: Any, teacher_user_id: int) -> bool:
        try:
            test = await self.get_test_record(identifier)
            if not test:
                return False
            if test["user_id"] != teacher_user_id:
                return False

            test_id = test["id"]
            await db.execute("DELETE FROM active_tests WHERE test_id = $1", test_id)
            await db.execute("DELETE FROM submissions WHERE test_id = $1", test_id)
            await db.execute(
                "DELETE FROM options WHERE question_id IN (SELECT id FROM questions WHERE test_id = $1)",
                test_id
            )
            await db.execute("DELETE FROM questions WHERE test_id = $1", test_id)
            await db.execute("DELETE FROM tests WHERE id = $1", test_id)
            return True
        except Exception:
            log.exception(f"Error deleting test: {identifier}")
            return False

    async def get_test_submissions(self, identifier: Any, teacher_user_id: int) -> list:
        try:
            test = await self.get_test_record(identifier)
            if not test:
                return []
            if test["user_id"] != teacher_user_id:
                return []

            rows = await db.fetch(
                """
                SELECT 
                    s.id, s.uuid, s.score, s.total_points, s.percentage, s.time_spent, s.passed, s.created_at,
                    u.name AS student_name, u.email AS student_email, u.avatar AS student_avatar
                FROM submissions s
                JOIN users u ON s.user_id = u.id
                WHERE s.test_id = $1
                ORDER BY s.created_at DESC
                """,
                test["id"]
            )
            result = []
            for r in rows:
                item = dict(r)
                item["created_at_str"] = item["created_at"].strftime("%b %d, %Y %H:%M") if item.get("created_at") else ""
                mins = item["time_spent"] // 60
                secs = item["time_spent"] % 60
                item["time_spent_str"] = f"{mins}m {secs}s"
                result.append(item)
            return result
        except Exception:
            log.exception("Error getting test submissions")
            return []

    async def _cleanup_expired_active_tests(self, student_user_id: int) -> None:
        try:
            now_ts = int(time.time())
            rows = await db.fetch(
                "SELECT * FROM active_tests WHERE user_id = $1",
                student_user_id
            )
            for r in rows:
                if now_ts >= r["end_time"]:
                    raw_answers = r.get("answers")
                    if isinstance(raw_answers, str):
                        answers = json.loads(raw_answers) or {}
                    elif isinstance(raw_answers, dict):
                        answers = raw_answers
                    else:
                        answers = {}
                    duration_secs = int(r["duration"]) * 60
                    await self.submit_test(r["test_id"], student_user_id, answers, duration_secs)
                    await db.execute("DELETE FROM active_tests WHERE id = $1", r["id"])
                    await cache.delete(f"active_test:{student_user_id}:{r['test_id']}")
        except Exception:
            log.exception("Error cleaning up expired active tests")

    async def get_student_active_tests(self, student_user_id: int) -> list:
        try:
            await self._cleanup_expired_active_tests(student_user_id)
            now_ts = int(time.time())
            rows = await db.fetch(
                """
                SELECT 
                    a.id AS session_id, a.uuid AS session_uuid, a.test_id, a.start_time, a.end_time, a.duration, a.answers,
                    t.uuid AS test_uuid, t.title, t.subject, t.description,
                    COALESCE(q.q_count, 0) AS questions_count
                FROM active_tests a
                JOIN tests t ON a.test_id = t.id
                LEFT JOIN (
                    SELECT test_id, COUNT(id) AS q_count 
                    FROM questions 
                    GROUP BY test_id
                ) q ON q.test_id = t.id
                WHERE a.user_id = $1 AND a.end_time > $2
                ORDER BY a.created_at DESC
                """,
                student_user_id, now_ts
            )
            result = []
            for r in rows:
                item = dict(r)
                rem = max(0, item["end_time"] - now_ts)
                item["remaining_seconds"] = rem
                mins = rem // 60
                secs = rem % 60
                item["remaining_str"] = f"{mins}m {secs}s"
                if isinstance(item.get("answers"), str):
                    item["answers"] = json.loads(item["answers"]) or {}
                result.append(item)
            return result
        except Exception:
            log.exception("Error getting student active tests")
            return []

    async def get_or_create_active_test(self, student_user_id: int, identifier: Any) -> dict:
        try:
            test = await self.get_test_record(identifier)
            if not test:
                return {"error": "Test not found"}

            test_id = test["id"]
            now_ts = int(time.time())

            row = await db.fetchrow(
                "SELECT * FROM active_tests WHERE user_id = $1 AND test_id = $2",
                student_user_id, test_id
            )

            if row:
                if now_ts >= row["end_time"]:
                    raw_answers = row.get("answers")
                    if isinstance(raw_answers, str):
                        answers = json.loads(raw_answers) or {}
                    elif isinstance(raw_answers, dict):
                        answers = raw_answers
                    else:
                        answers = {}
                    sub = await self.submit_test(test_id, student_user_id, answers, row["duration"] * 60)
                    await db.execute("DELETE FROM active_tests WHERE id = $1", row["id"])
                    await cache.delete(f"active_test:{student_user_id}:{test_id}")
                    return {"expired": True, "result": sub}
                else:
                    rem = row["end_time"] - now_ts
                    raw_answers = row.get("answers")
                    if isinstance(raw_answers, str):
                        answers = json.loads(raw_answers) or {}
                    elif isinstance(raw_answers, dict):
                        answers = raw_answers
                    else:
                        answers = {}
                    return {
                        "expired": False,
                        "session_id": row["id"],
                        "session_uuid": row["uuid"],
                        "start_time": row["start_time"],
                        "end_time": row["end_time"],
                        "duration": row["duration"],
                        "remaining_seconds": rem,
                        "answers": answers
                    }
            else:
                duration = int(test.get("duration", 30))
                start_time = now_ts
                end_time = now_ts + duration * 60
                session_uuid = uuid.uuid4().hex
                answers = {}
                answers_json = json.dumps(answers) or "{}"

                ins_row = await db.fetchrow(
                    """
                    INSERT INTO active_tests (uuid, test_id, user_id, start_time, end_time, duration, answers)
                    VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb)
                    RETURNING *
                    """,
                    session_uuid, test_id, student_user_id, start_time, end_time, duration, answers_json
                )
                await cache.set(f"active_test:{student_user_id}:{test_id}", {
                    "start_time": start_time,
                    "end_time": end_time,
                    "duration": duration,
                    "answers": answers
                }, expire=duration * 60 + 3600)

                return {
                    "expired": False,
                    "session_id": ins_row["id"] if ins_row else None,
                    "session_uuid": session_uuid,
                    "start_time": start_time,
                    "end_time": end_time,
                    "duration": duration,
                    "remaining_seconds": duration * 60,
                    "answers": answers
                }
        except Exception:
            log.exception(f"Error get_or_create_active_test: {identifier}")
            return {"error": "Failed to initialize test session"}

    async def save_test_progress(self, student_user_id: int, identifier: Any, answers: dict) -> dict:
        try:
            test = await self.get_test_record(identifier)
            if not test:
                return {"error": "Test not found"}

            test_id = test["id"]
            now_ts = int(time.time())

            row = await db.fetchrow(
                "SELECT * FROM active_tests WHERE user_id = $1 AND test_id = $2",
                student_user_id, test_id
            )
            if not row:
                return {"error": "Active test session not found"}

            if now_ts >= row["end_time"]:
                sub = await self.submit_test(test_id, student_user_id, answers, row["duration"] * 60)
                await db.execute("DELETE FROM active_tests WHERE id = $1", row["id"])
                await cache.delete(f"active_test:{student_user_id}:{test_id}")
                return {"expired": True, "result": sub}

            answers_json = json.dumps(answers) or "{}"
            await db.execute(
                """
                UPDATE active_tests 
                SET answers = $1::jsonb, updated_at = CURRENT_TIMESTAMP
                WHERE id = $2
                """,
                answers_json, row["id"]
            )
            await cache.set(f"active_test:{student_user_id}:{test_id}", {
                "start_time": row["start_time"],
                "end_time": row["end_time"],
                "duration": row["duration"],
                "answers": answers
            }, expire=max(60, row["end_time"] - now_ts + 3600))

            return {"success": True, "remaining_seconds": row["end_time"] - now_ts}
        except Exception:
            log.exception("Error saving test progress")
            return {"error": "Failed to save test progress"}

    async def get_student_submissions(self, student_user_id: int) -> list:
        try:
            await self._cleanup_expired_active_tests(student_user_id)
            rows = await db.fetch(
                """
                SELECT 
                    s.id, s.uuid, s.score, s.total_points, s.percentage, s.time_spent, s.passed, s.created_at,
                    t.title AS test_title, t.subject AS test_subject, t.duration AS test_duration,
                    u.name AS teacher_name
                FROM submissions s
                JOIN tests t ON s.test_id = t.id
                JOIN users u ON t.user_id = u.id
                WHERE s.user_id = $1
                ORDER BY s.created_at DESC
                """,
                student_user_id
            )
            result = []
            for r in rows:
                item = dict(r)
                item["created_at_str"] = item["created_at"].strftime("%b %d, %Y %H:%M") if item.get("created_at") else ""
                mins = item["time_spent"] // 60
                secs = item["time_spent"] % 60
                item["time_spent_str"] = f"{mins}m {secs}s"
                result.append(item)
            return result
        except Exception:
            log.exception("Error getting student submissions")
            return []

    async def get_student_tests(self, student_user_id: int) -> list:
        try:
            await self._cleanup_expired_active_tests(student_user_id)
            now_ts = int(time.time())
            rows = await db.fetch(
                """
                SELECT 
                    t.id, t.uuid, t.title, t.subject, t.description, t.duration, t.passing_score, t.status, t.created_at,
                    u.name AS teacher_name,
                    COALESCE(q.q_count, 0) AS questions_count,
                    sub.latest_score,
                    sub.latest_percentage,
                    sub.latest_passed,
                    sub.attempt_count,
                    act.id AS active_session_id,
                    act.end_time AS active_end_time
                FROM tests t
                JOIN users u ON t.user_id = u.id
                LEFT JOIN (
                    SELECT test_id, COUNT(id) AS q_count 
                    FROM questions 
                    GROUP BY test_id
                ) q ON q.test_id = t.id
                LEFT JOIN (
                    SELECT 
                        test_id,
                        COUNT(id) AS attempt_count,
                        (ARRAY_AGG(score ORDER BY created_at DESC))[1] AS latest_score,
                        ROUND((ARRAY_AGG(percentage ORDER BY created_at DESC))[1]::numeric, 1) AS latest_percentage,
                        (ARRAY_AGG(passed ORDER BY created_at DESC))[1] AS latest_passed
                    FROM submissions
                    WHERE user_id = $1
                    GROUP BY test_id
                ) sub ON sub.test_id = t.id
                LEFT JOIN (
                    SELECT id, test_id, end_time 
                    FROM active_tests 
                    WHERE user_id = $1 AND end_time > $2
                ) act ON act.test_id = t.id
                WHERE t.status = 'Active'
                ORDER BY t.created_at DESC
                """,
                student_user_id, now_ts
            )
            result = []
            for r in rows:
                item = dict(r)
                item["created_at_str"] = item["created_at"].strftime("%b %d, %Y") if item.get("created_at") else ""
                item["has_taken"] = item["attempt_count"] is not None and item["attempt_count"] > 0
                item["is_in_progress"] = item["active_session_id"] is not None and item["active_end_time"] > now_ts
                if item["is_in_progress"]:
                    item["remaining_seconds"] = max(0, item["active_end_time"] - now_ts)
                result.append(item)
            return result
        except Exception:
            log.exception("Error getting student tests")
            return []

    async def submit_test(self, identifier: Any, student_user_id: int, answers: dict, time_spent: int) -> Optional[dict]:
        try:
            test = await self.get_test_details(identifier, include_correct=True)
            if not test:
                return None

            test_id = test["id"]
            questions = test.get("questions", [])

            total_points = 0
            earned_points = 0
            correct_count = 0
            incorrect_count = 0

            for q in questions:
                q_id = q["id"]
                q_uuid = q["uuid"]
                q_pts = q.get("points", 1)
                total_points += q_pts

                user_selected = answers.get(str(q_id))
                if user_selected is None:
                    user_selected = answers.get(q_uuid)
                if user_selected is None:
                    user_selected = answers.get(q_id)

                if user_selected is not None:
                    try:
                        user_selected = int(user_selected)
                    except (ValueError, TypeError):
                        user_selected = str(user_selected)

                correct_option_id = None
                for opt in q.get("options", []):
                    if opt.get("is_correct"):
                        correct_option_id = opt.get("id")
                        break

                if correct_option_id is not None and user_selected == correct_option_id:
                    earned_points += q_pts
                    correct_count += 1
                else:
                    incorrect_count += 1

            total_questions = len(questions)
            percentage = round((earned_points / total_points * 100), 1) if total_points > 0 else 0.0
            passed = percentage >= test["passing_score"]

            sub_uuid = uuid.uuid4().hex
            answers_json = json.dumps(answers) or "{}"

            sub_row = await db.fetchrow(
                """
                INSERT INTO submissions (uuid, test_id, user_id, score, total_points, percentage, time_spent, answers, passed)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8::jsonb, $9)
                RETURNING *
                """,
                sub_uuid, test_id, student_user_id, earned_points, total_points, percentage, time_spent, answers_json, passed
            )

            await db.execute(
                "DELETE FROM active_tests WHERE user_id = $1 AND test_id = $2",
                student_user_id, test_id
            )
            await cache.delete(f"active_test:{student_user_id}:{test_id}")

            mins = time_spent // 60
            secs = time_spent % 60
            time_spent_str = f"{mins:02d}:{secs:02d}"

            return {
                "submission_id": sub_row["id"] if sub_row else None,
                "submission_uuid": sub_uuid,
                "score": earned_points,
                "total_points": total_points,
                "percentage": percentage,
                "passing_score": test["passing_score"],
                "passed": passed,
                "correct_count": correct_count,
                "incorrect_count": incorrect_count,
                "total_questions": total_questions,
                "time_spent": time_spent,
                "time_spent_str": time_spent_str
            }
        except Exception:
            log.exception(f"Error submitting test: {identifier}")
            return None

    def _parse_tabular_rows(self, rows: list) -> list:
        if not rows:
            return []

        start_idx = 0
        if rows and any(h in str(rows[0][0]).lower() for h in ("question", "savol", "title", "matn", "№")):
            start_idx = 1

        questions = []
        for r in rows[start_idx:]:
            clean_row = [str(cell).strip() for cell in r if str(cell).strip()]
            if len(clean_row) < 3:
                continue

            q_text = clean_row[0]
            rem = clean_row[1:]

            points = 1
            if len(rem) >= 3 and rem[-1].isdigit() and int(rem[-1]) <= 100:
                points = max(1, int(rem[-1]))
                rem = rem[:-1]

            correct_indicator = "A"
            if len(rem) >= 3:
                last = rem[-1].strip()
                if last.upper() in ("A", "B", "C", "D", "E", "F", "1", "2", "3", "4", "5", "6"):
                    correct_indicator = last
                    option_texts = rem[:-1]
                elif any(last.lower() == o.lower() for o in rem[:-1]):
                    correct_indicator = last
                    option_texts = rem[:-1]
                else:
                    option_texts = rem
            else:
                option_texts = rem

            if len(option_texts) < 2:
                continue

            if correct_indicator.upper() in ("A", "B", "C", "D", "E", "F"):
                correct_idx = ord(correct_indicator.upper()) - ord("A")
            elif correct_indicator.isdigit():
                correct_idx = max(0, int(correct_indicator) - 1)
            else:
                correct_idx = 0
                for idx, opt_txt in enumerate(option_texts):
                    if opt_txt.lower() == correct_indicator.lower():
                        correct_idx = idx
                        break

            if correct_idx >= len(option_texts):
                correct_idx = 0

            options = []
            for idx, opt_txt in enumerate(option_texts):
                options.append({
                    "text": opt_txt,
                    "is_correct": (idx == correct_idx)
                })

            questions.append({
                "text": q_text,
                "points": points,
                "options": options
            })
        return questions

    def parse_imported_questions(self, file_bytes: bytes, filename: str) -> list:
        filename_lower = filename.lower().strip() if filename else ""

        if filename_lower.endswith(".json") or file_bytes.strip().startswith(b"[") or file_bytes.strip().startswith(b"{"):
            try:
                text = file_bytes.decode("utf-8-sig", errors="replace")
                data = json.loads(text)
                if isinstance(data, dict) and "questions" in data:
                    data = data["questions"]

                if not isinstance(data, list):
                    return []

                parsed_questions = []
                for q in data:
                    if not isinstance(q, dict):
                        continue
                    q_text = str(q.get("text", "")).strip()
                    if not q_text:
                        continue
                    points = int(q.get("points", 1))
                    raw_opts = q.get("options", [])
                    options = []
                    has_correct = False
                    for idx, opt in enumerate(raw_opts):
                        if isinstance(opt, str):
                            opt_text = opt.strip()
                            is_corr = (idx == 0)
                        elif isinstance(opt, dict):
                            opt_text = str(opt.get("text", "")).strip()
                            is_corr = bool(opt.get("is_correct", False))
                        else:
                            continue

                        if opt_text:
                            if is_corr:
                                has_correct = True
                            options.append({"text": opt_text, "is_correct": is_corr})

                    if len(options) >= 2:
                        if not has_correct:
                            options[0]["is_correct"] = True
                        parsed_questions.append({
                            "text": q_text,
                            "points": max(1, points),
                            "options": options
                        })
                return parsed_questions
            except Exception:
                log.exception("Error parsing JSON questions")
                return []

        if filename_lower.endswith(".xlsx") or filename_lower.endswith(".xls") or file_bytes.startswith(b"PK\x03\x04"):
            try:
                import openpyxl
                wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
                sheet = wb.active
                rows = []
                for r in sheet.iter_rows(values_only=True):
                    if r and any(cell is not None and str(cell).strip() != "" for cell in r):
                        rows.append([str(c).strip() if c is not None else "" for c in r])
                return self._parse_tabular_rows(rows)
            except Exception:
                pass

            try:
                z = zipfile.ZipFile(io.BytesIO(file_bytes))
                ns = {'main': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
                shared_strings = []
                if "xl/sharedStrings.xml" in z.namelist():
                    ss_xml = z.read("xl/sharedStrings.xml")
                    ss_tree = ET.fromstring(ss_xml)
                    for si in ss_tree.findall('main:si', ns):
                        t_node = si.find('main:t', ns)
                        if t_node is not None and t_node.text:
                            shared_strings.append(t_node.text)
                        else:
                            text_parts = [elem.text for elem in si.findall('.//main:t', ns) if elem.text]
                            shared_strings.append("".join(text_parts))

                sheet_files = [f for f in z.namelist() if f.startswith("xl/worksheets/sheet") and f.endswith(".xml")]
                if sheet_files:
                    sheet_xml = z.read(sheet_files[0])
                    sheet_tree = ET.fromstring(sheet_xml)
                    rows = []
                    sheet_data = sheet_tree.find('main:sheetData', ns)
                    if sheet_data is not None:
                        for row_elem in sheet_data.findall('main:row', ns):
                            row_cells = []
                            for c in row_elem.findall('main:c', ns):
                                cell_type = c.get('t', '')
                                val_elem = c.find('main:v', ns)
                                cell_val = ""
                                if val_elem is not None and val_elem.text is not None:
                                    if cell_type == 's':
                                        s_idx = int(val_elem.text)
                                        if 0 <= s_idx < len(shared_strings):
                                            cell_val = shared_strings[s_idx]
                                    else:
                                        cell_val = val_elem.text
                                row_cells.append(cell_val)
                            if any(cell_val.strip() for cell_val in row_cells):
                                rows.append(row_cells)
                    return self._parse_tabular_rows(rows)
            except Exception:
                log.exception("Error parsing XLSX questions")
                return []

        try:
            text = file_bytes.decode("utf-8-sig", errors="replace")
            delimiter = ","
            first_line = text.split("\n")[0] if "\n" in text else text
            if "\t" in first_line:
                delimiter = "\t"
            elif ";" in first_line:
                delimiter = ";"

            reader = csv.reader(io.StringIO(text), delimiter=delimiter)
            rows = list(reader)
            return self._parse_tabular_rows(rows)
        except Exception:
            log.exception("Error parsing CSV questions")
            return []

    def get_sample_json(self) -> str:
        sample = [
            {
                "text": "Which programming language is known as the backbone of modern web front-end development?",
                "points": 1,
                "options": [
                    {"text": "JavaScript", "is_correct": True},
                    {"text": "Python", "is_correct": False},
                    {"text": "C++", "is_correct": False},
                    {"text": "Java", "is_correct": False}
                ]
            },
            {
                "text": "What does HTTP stand for in computer networking?",
                "points": 1,
                "options": [
                    {"text": "HyperText Transfer Protocol", "is_correct": True},
                    {"text": "High Transmission Text Process", "is_correct": False},
                    {"text": "Hyperlink Traffic Test Program", "is_correct": False},
                    {"text": "Host Token Tracking Protocol", "is_correct": False}
                ]
            },
            {
                "text": "Which SQL keyword is used to retrieve data from a database?",
                "points": 1,
                "options": [
                    {"text": "SELECT", "is_correct": True},
                    {"text": "EXTRACT", "is_correct": False},
                    {"text": "FETCH", "is_correct": False},
                    {"text": "GET", "is_correct": False}
                ]
            },
            {
                "text": "How many bits are in one standard byte?",
                "points": 1,
                "options": [
                    {"text": "8 bits", "is_correct": True},
                    {"text": "4 bits", "is_correct": False},
                    {"text": "16 bits", "is_correct": False},
                    {"text": "32 bits", "is_correct": False}
                ]
            },
            {
                "text": "What is the primary function of a DNS server on the Internet?",
                "points": 2,
                "options": [
                    {"text": "Resolves human-friendly domain names to IP addresses", "is_correct": True},
                    {"text": "Encodes database storage files into compressed archives", "is_correct": False},
                    {"text": "Executes backend Python and PHP scripts on the cloud", "is_correct": False},
                    {"text": "Provides real-time virus protection for client web browsers", "is_correct": False}
                ]
            }
        ]
        return json.dumps(sample)

    def get_sample_csv(self) -> str:
        rows = [
            ["Question", "Option A", "Option B", "Option C", "Option D", "Correct Option", "Points"],
            ["Which programming language is known as the backbone of modern web front-end development?", "JavaScript", "Python", "C++", "Java", "A", "1"],
            ["What does HTTP stand for in computer networking?", "HyperText Transfer Protocol", "High Transmission Text Process", "Hyperlink Traffic Test Program", "Host Token Tracking Protocol", "A", "1"],
            ["Which SQL keyword is used to retrieve data from a database?", "SELECT", "EXTRACT", "FETCH", "GET", "A", "1"],
            ["How many bits are in one standard byte?", "8 bits", "4 bits", "16 bits", "32 bits", "A", "1"],
            ["What is the primary function of a DNS server on the Internet?", "Resolves human-friendly domain names to IP addresses", "Encodes database storage files into compressed archives", "Executes backend Python and PHP scripts on the cloud", "Provides real-time virus protection for client web browsers", "A", "2"]
        ]
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerows(rows)
        return output.getvalue()

    def get_sample_xlsx(self) -> bytes:
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Questions"

            rows = [
                ["Question", "Option A", "Option B", "Option C", "Option D", "Correct Option", "Points"],
                ["Which programming language is known as the backbone of modern web front-end development?", "JavaScript", "Python", "C++", "Java", "A", 1],
                ["What does HTTP stand for in computer networking?", "HyperText Transfer Protocol", "High Transmission Text Process", "Hyperlink Traffic Test Program", "Host Token Tracking Protocol", "A", 1],
                ["Which SQL keyword is used to retrieve data from a database?", "SELECT", "EXTRACT", "FETCH", "GET", "A", 1],
                ["How many bits are in one standard byte?", "8 bits", "4 bits", "16 bits", "32 bits", "A", 1],
                ["What is the primary function of a DNS server on the Internet?", "Resolves human-friendly domain names to IP addresses", "Encodes database storage files into compressed archives", "Executes backend Python and PHP scripts on the cloud", "Provides real-time virus protection for client web browsers", "A", 2]
            ]
            for r in rows:
                ws.append(r)

            header_fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")
            header_font = Font(color="FFFFFF", bold=True, name="Calibri", size=11)
            thin_border = Border(
                left=Side(style='thin', color='CBD5E1'),
                right=Side(style='thin', color='CBD5E1'),
                top=Side(style='thin', color='CBD5E1'),
                bottom=Side(style='thin', color='CBD5E1')
            )

            for col_idx, cell in enumerate(ws[1], 1):
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center")

            for row in ws.iter_rows(min_row=2, max_row=len(rows), min_col=1, max_col=7):
                for cell in row:
                    cell.border = thin_border
                    cell.alignment = Alignment(vertical="center")

            for col in ws.columns:
                max_len = max(len(str(cell.value or '')) for cell in col)
                col_letter = openpyxl.utils.get_column_letter(col[0].column)
                ws.column_dimensions[col_letter].width = max(max_len + 5, 14)

            buf = io.BytesIO()
            wb.save(buf)
            return buf.getvalue()
        except Exception:
            log.exception("Error generating XLSX template via openpyxl")
            return b""


test_service = TestService()
