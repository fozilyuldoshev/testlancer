import uuid
import io
import csv
import json as standard_json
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

    @staticmethod
    def _decode_answers(raw_answers: Any) -> dict:
        if isinstance(raw_answers, str):
            answers = json.loads(raw_answers)
            return answers if isinstance(answers, dict) else {}
        return raw_answers if isinstance(raw_answers, dict) else {}

    def _count_correct_answers(self, raw_answers: Any, questions: list) -> int:
        answers = self._decode_answers(raw_answers)
        correct_count = 0
        for question in questions:
            selected = answers.get(str(question["id"]))
            if selected is None:
                selected = answers.get(question.get("uuid"))
            try:
                selected = int(selected) if selected is not None else None
            except (ValueError, TypeError):
                selected = None
            correct_id = next(
                (option.get("id") for option in question.get("options", []) if option.get("is_correct")),
                None,
            )
            if selected is not None and selected == correct_id:
                correct_count += 1
        return correct_count

    def _submission_payload(self, submission: Any, questions: list, passing_score: int) -> dict:
        correct_count = self._count_correct_answers(submission.get("answers"), questions)

        time_spent = int(submission["time_spent"])
        return {
            "submission_id": submission["id"],
            "submission_uuid": submission["uuid"],
            "score": submission["score"],
            "total_points": submission["total_points"],
            "percentage": submission["percentage"],
            "correct_count": correct_count,
            "incorrect_count": len(questions) - correct_count,
            "total_questions": len(questions),
            "time_spent": time_spent,
            "time_spent_str": f"{time_spent // 60:02d}:{time_spent % 60:02d}",
        }

    async def _populate_submission_question_counts(self, submissions: list) -> None:
        tests = {}
        for submission in submissions:
            test_id = submission.get("test_id")
            if test_id not in tests:
                tests[test_id] = await self.get_test_details(test_id, include_correct=True)
            test = tests[test_id]
            questions = test.get("questions", []) if test else []
            submission["correct_count"] = self._count_correct_answers(submission.get("answers"), questions)
            submission["total_questions"] = len(questions)
            submission.pop("answers", None)
            submission.pop("test_id", None)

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

    async def get_teacher_tests(self, teacher_user_id: int) -> list:
        try:
            rows = await db.fetch(
                """
                SELECT 
                    t.id, t.uuid, t.user_id, t.title, t.subject, t.description, 
                    t.duration, t.passing_score, t.status, t.created_at, t.updated_at,
                    COALESCE(q.q_count, 0) AS questions_count,
                    COALESCE(s.s_count, 0) AS submissions_count
                FROM tests t
                LEFT JOIN (
                    SELECT test_id, COUNT(id) AS q_count 
                    FROM questions 
                    GROUP BY test_id
                ) q ON q.test_id = t.id
                LEFT JOIN (
                    SELECT test_id, COUNT(id) AS s_count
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
            test_data["created_at_str"] = test_data["created_at"].strftime("%b %d, %Y") if test_data.get(
                "created_at") else ""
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
                    if isinstance(opt, str):
                        opt_text = opt.strip()
                        opt_correct = (o_idx == 0)
                    else:
                        opt_text = opt.get("text", "").strip()
                        opt_correct = bool(opt.get("is_correct", False))

                    await db.execute(
                        """
                        INSERT INTO options (question_id, text, is_correct, order_num)
                        VALUES ($1, $2, $3, $4)
                        """,
                        q_id, opt_text, opt_correct, o_idx + 1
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
                        if isinstance(opt, str):
                            opt_text = opt.strip()
                            opt_correct = (o_idx == 0)
                        else:
                            opt_text = opt.get("text", "").strip()
                            opt_correct = bool(opt.get("is_correct", False))

                        await db.execute(
                            """
                            INSERT INTO options (question_id, text, is_correct, order_num)
                            VALUES ($1, $2, $3, $4)
                            """,
                            q_id, opt_text, opt_correct, o_idx + 1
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

    async def get_test_submissions(self, identifier: Any, teacher_user_id: int, limit: int = 10,
                                   offset: int = 0) -> list:
        try:
            test = await self.get_test_record(identifier)
            if not test:
                return []
            if test["user_id"] != teacher_user_id:
                return []

            rows = await db.fetch(
                """
                SELECT 
                    s.id, s.uuid, s.test_id, s.score, s.total_points, s.percentage, s.time_spent, s.created_at, s.answers,
                    u.name AS student_name, u.email AS student_email
                FROM submissions s
                JOIN users u ON s.user_id = u.id
                WHERE s.test_id = $1
                ORDER BY s.created_at DESC
                LIMIT $2 OFFSET $3
                """,
                test["id"], limit, offset
            )
            result = []
            for r in rows:
                item = dict(r)
                item["created_at_str"] = item["created_at"].strftime("%b %d, %Y %H:%M") if item.get(
                    "created_at") else ""
                mins = item["time_spent"] // 60
                secs = item["time_spent"] % 60
                item["time_spent_str"] = f"{mins}m {secs}s"
                result.append(item)
            await self._populate_submission_question_counts(result)
            return result
        except Exception:
            log.exception("Error getting test submissions")
            return []

    async def get_test_submissions_count(self, identifier: Any, teacher_user_id: int) -> int:
        try:
            test = await self.get_test_record(identifier)
            if not test or test["user_id"] != teacher_user_id:
                return 0
            count = await db.fetchval("SELECT COUNT(*) FROM submissions WHERE test_id = $1", test["id"])
            return int(count or 0)
        except Exception:
            log.exception("Error counting test submissions")
            return 0

    async def finalize_expired_active_tests(self, student_user_id: Optional[int] = None) -> None:
        try:
            now_ts = int(time.time())
            if student_user_id is None:
                rows = await db.fetch(
                    "SELECT * FROM active_tests WHERE end_time <= $1",
                    now_ts
                )
            else:
                rows = await db.fetch(
                    "SELECT * FROM active_tests WHERE user_id = $1 AND end_time <= $2",
                    student_user_id,
                    now_ts
                )
            for r in rows:
                answers = self._decode_answers(r.get("answers"))
                await self.submit_test(
                    r["test_id"],
                    r["user_id"],
                    answers,
                    int(r["duration"]) * 60,
                    expired_only=True,
                    session_uuid=r["uuid"],
                )
        except Exception:
            log.exception("Error finalizing expired active tests")

    async def _cleanup_expired_active_tests(self, student_user_id: int) -> None:
        await self.finalize_expired_active_tests(student_user_id)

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
                    answers = self._decode_answers(row.get("answers"))
                    sub = await self.submit_test(
                        test_id,
                        student_user_id,
                        answers,
                        row["duration"] * 60,
                        expired_only=True,
                        session_uuid=row["uuid"],
                    )
                    return {
                        "expired": True,
                        "result": sub,
                        "session_uuid": row["uuid"],
                        "remaining_seconds": 0,
                        "answers": answers,
                    }
                else:
                    rem = row["end_time"] - now_ts
                    answers = self._decode_answers(row.get("answers"))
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
                    ON CONFLICT (user_id, test_id) DO UPDATE SET answers = active_tests.answers
                    RETURNING *
                    """,
                    session_uuid, test_id, student_user_id, start_time, end_time, duration, answers_json
                )
                session_uuid = ins_row["uuid"]
                start_time = ins_row["start_time"]
                end_time = ins_row["end_time"]
                duration = ins_row["duration"]
                if now_ts >= end_time:
                    sub = await self.submit_test(
                        test_id,
                        student_user_id,
                        self._decode_answers(ins_row.get("answers")),
                        duration * 60,
                        expired_only=True,
                        session_uuid=session_uuid,
                    )
                    return {
                        "expired": True,
                        "result": sub,
                        "session_uuid": session_uuid,
                        "remaining_seconds": 0,
                        "answers": self._decode_answers(ins_row.get("answers")),
                    }

                answers = self._decode_answers(ins_row.get("answers"))
                await cache.set(f"active_test:{student_user_id}:{test_id}", {
                    "start_time": start_time,
                    "end_time": end_time,
                    "duration": duration,
                    "answers": answers
                }, expire=duration * 60 + 3600)

                return {
                    "expired": False,
                    "session_id": ins_row["id"],
                    "session_uuid": session_uuid,
                    "start_time": start_time,
                    "end_time": end_time,
                    "duration": duration,
                    "remaining_seconds": end_time - now_ts,
                    "answers": answers
                }
        except Exception:
            log.exception(f"Error get_or_create_active_test: {identifier}")
            return {"error": "Failed to initialize test session"}

    async def save_test_progress(
            self,
            student_user_id: int,
            identifier: Any,
            answers: dict,
            session_uuid: Optional[str] = None,
    ) -> dict:
        try:
            test = await self.get_test_record(identifier)
            if not test:
                return {"error": "Test not found"}

            test_id = test["id"]
            now_ts = int(time.time())

            if session_uuid:
                row = await db.fetchrow(
                    "SELECT * FROM active_tests WHERE user_id = $1 AND test_id = $2 AND uuid = $3",
                    student_user_id,
                    test_id,
                    session_uuid,
                )
            else:
                row = await db.fetchrow(
                    "SELECT * FROM active_tests WHERE user_id = $1 AND test_id = $2",
                    student_user_id,
                    test_id,
                )
            if not row:
                return {"error": "Active test session not found"}

            if now_ts >= row["end_time"]:
                sub = await self.submit_test(
                    test_id,
                    student_user_id,
                    self._decode_answers(row.get("answers")),
                    row["duration"] * 60,
                    expired_only=True,
                    session_uuid=row["uuid"],
                )
                return {"expired": True, "result": sub}

            if not isinstance(answers, dict):
                return {"error": "Answers must be an object"}

            answers_json = json.dumps(answers) or "{}"
            await db.execute(
                """
                UPDATE active_tests 
                SET answers = $1::jsonb, updated_at = CURRENT_TIMESTAMP
                WHERE id = $2 AND uuid = $3
                """,
                answers_json, row["id"], row["uuid"]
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
                    s.id, s.uuid, s.test_id, s.answers, s.score, s.total_points, s.percentage, s.time_spent, s.created_at,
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
                item["created_at_str"] = item["created_at"].strftime("%b %d, %Y %H:%M") if item.get(
                    "created_at") else ""
                mins = item["time_spent"] // 60
                secs = item["time_spent"] % 60
                item["time_spent_str"] = f"{mins}m {secs}s"
                result.append(item)
            await self._populate_submission_question_counts(result)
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
                    sub.attempt_count,
                    act.id AS active_session_id,
                    act.uuid AS active_session_uuid,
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
                        COUNT(id) AS attempt_count
                    FROM submissions
                    WHERE user_id = $1
                    GROUP BY test_id
                ) sub ON sub.test_id = t.id
                LEFT JOIN (
                    SELECT id, uuid, test_id, end_time 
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

    async def submit_test(
            self,
            identifier: Any,
            student_user_id: int,
            answers: dict,
            time_spent: int,
            expired_only: bool = False,
            session_uuid: Optional[str] = None,
    ) -> Optional[dict]:
        try:
            test = await self.get_test_details(identifier, include_correct=True)
            if not test:
                return None

            test_id = test["id"]
            questions = test.get("questions", [])
            total_points = 0
            earned_points = 0
            if not isinstance(answers, dict):
                answers = {}

            if not db.db:
                return None

            async with db.db.acquire() as connection:
                async with connection.transaction():
                    if session_uuid:
                        session = await connection.fetchrow(
                            "SELECT * FROM active_tests WHERE user_id = $1 AND test_id = $2 AND uuid = $3 FOR UPDATE",
                            student_user_id,
                            test_id,
                            session_uuid,
                        )
                    else:
                        session = await connection.fetchrow(
                            "SELECT * FROM active_tests WHERE user_id = $1 AND test_id = $2 FOR UPDATE",
                            student_user_id,
                            test_id,
                        )
                    if not session:
                        if not session_uuid:
                            return None
                        existing = await connection.fetchrow(
                            """
                            SELECT id, uuid, score, total_points, percentage, time_spent, answers, passed
                            FROM submissions
                            WHERE active_session_uuid = $1 AND user_id = $2 AND test_id = $3
                            """,
                            session_uuid,
                            student_user_id,
                            test_id,
                        )
                        return self._submission_payload(existing, questions,
                                                        test["passing_score"]) if existing else None

                    now_ts = int(time.time())
                    is_expired = now_ts >= session["end_time"]
                    if expired_only and not is_expired:
                        return None

                    saved_answers = self._decode_answers(session.get("answers"))
                    if is_expired:
                        answers = saved_answers
                        time_spent = int(session["duration"]) * 60
                    else:
                        answers = answers or saved_answers
                        duration_seconds = int(session["duration"]) * 60
                        time_spent = duration_seconds - max(0, session["end_time"] - now_ts)
                        time_spent = max(0, min(time_spent, duration_seconds))

                    for question in questions:
                        question_id = question["id"]
                        points = question.get("points", 1)
                        total_points += points

                        selected = answers.get(str(question_id))
                        if selected is None:
                            selected = answers.get(question.get("uuid"))
                        if selected is None:
                            selected = answers.get(question_id)
                        try:
                            selected = int(selected) if selected is not None else None
                        except (ValueError, TypeError):
                            selected = None

                        correct_option_id = next(
                            (option.get("id") for option in question.get("options", []) if option.get("is_correct")),
                            None,
                        )
                        if selected is not None and selected == correct_option_id:
                            earned_points += points

                    percentage = round((earned_points / total_points * 100), 1) if total_points > 0 else 0.0
                    passed = percentage >= test["passing_score"]
                    sub_uuid = uuid.uuid4().hex
                    answers_json = json.dumps(answers) or "{}"
                    sub_row = await connection.fetchrow(
                        """
                        INSERT INTO submissions (uuid, test_id, user_id, score, total_points, percentage, time_spent, answers, passed, active_session_uuid)
                        VALUES ($1, $2, $3, $4, $5, $6, $7, $8::jsonb, $9, $10)
                        RETURNING id
                        """,
                        sub_uuid,
                        test_id,
                        student_user_id,
                        earned_points,
                        total_points,
                        percentage,
                        time_spent,
                        answers_json,
                        passed,
                        session["uuid"],
                    )
                    await connection.execute("DELETE FROM active_tests WHERE id = $1", session["id"])

            await cache.delete(f"active_test:{student_user_id}:{test_id}")
            return self._submission_payload(
                {
                    "id": sub_row["id"] if sub_row else None,
                    "uuid": sub_uuid,
                    "score": earned_points,
                    "total_points": total_points,
                    "percentage": percentage,
                    "passed": passed,
                    "time_spent": time_spent,
                    "answers": answers_json,
                },
                questions,
                test["passing_score"],
            )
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

        if filename_lower.endswith(".json") or file_bytes.strip().startswith(b"[") or file_bytes.strip().startswith(
                b"{"):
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
        return standard_json.dumps(sample, indent=2)

    def get_sample_csv(self) -> str:
        rows = [
            ["Question", "Option A", "Option B", "Option C", "Option D", "Correct Option", "Points"],
            ["Which programming language is known as the backbone of modern web front-end development?", "JavaScript",
             "Python", "C++", "Java", "A", "1"],
            ["What does HTTP stand for in computer networking?", "HyperText Transfer Protocol",
             "High Transmission Text Process", "Hyperlink Traffic Test Program", "Host Token Tracking Protocol", "A",
             "1"],
            ["Which SQL keyword is used to retrieve data from a database?", "SELECT", "EXTRACT", "FETCH", "GET", "A",
             "1"],
            ["How many bits are in one standard byte?", "8 bits", "4 bits", "16 bits", "32 bits", "A", "1"],
            ["What is the primary function of a DNS server on the Internet?",
             "Resolves human-friendly domain names to IP addresses",
             "Encodes database storage files into compressed archives",
             "Executes backend Python and PHP scripts on the cloud",
             "Provides real-time virus protection for client web browsers", "A", "2"]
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
                ["Which programming language is known as the backbone of modern web front-end development?",
                 "JavaScript", "Python", "C++", "Java", "A", 1],
                ["What does HTTP stand for in computer networking?", "HyperText Transfer Protocol",
                 "High Transmission Text Process", "Hyperlink Traffic Test Program", "Host Token Tracking Protocol",
                 "A", 1],
                ["Which SQL keyword is used to retrieve data from a database?", "SELECT", "EXTRACT", "FETCH", "GET",
                 "A", 1],
                ["How many bits are in one standard byte?", "8 bits", "4 bits", "16 bits", "32 bits", "A", 1],
                ["What is the primary function of a DNS server on the Internet?",
                 "Resolves human-friendly domain names to IP addresses",
                 "Encodes database storage files into compressed archives",
                 "Executes backend Python and PHP scripts on the cloud",
                 "Provides real-time virus protection for client web browsers", "A", 2]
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
