from project.request import Request
from project.response import Response
from app.service.auth_service import auth_service
from app.service.test_service import test_service


class TestController:
    @staticmethod
    def _require_auth(request: Request):
        return auth_service.get_user_from_request(request)

    @staticmethod
    def _require_teacher(request: Request):
        user = auth_service.get_user_from_request(request)
        if not user or user.get("role") not in ("teacher", "admin"):
            return None
        return user

    @staticmethod
    async def teacher_stats(request: Request, response: Response):
        user = TestController._require_teacher(request)
        if not user:
            return response.json({"error": "Unauthorized: Teacher access required"}, status=403)

        stats = await test_service.get_teacher_stats(user["id"])
        return response.json({"stats": stats})

    @staticmethod
    async def teacher_tests(request: Request, response: Response):
        user = TestController._require_teacher(request)
        if not user:
            return response.json({"error": "Unauthorized: Teacher access required"}, status=403)

        tests = await test_service.get_teacher_tests(user["id"])
        return response.json({"tests": tests})

    @staticmethod
    async def teacher_get_test(request: Request, response: Response):
        user = TestController._require_teacher(request)
        if not user:
            return response.json({"error": "Unauthorized: Teacher access required"}, status=403)

        test_id = request.params.get("id") or request.query.get("id")
        if not test_id:
            return response.json({"error": "Missing test id"}, status=400)

        test = await test_service.get_test_details(test_id, include_correct=True)
        if not test:
            return response.json({"error": "Test not found"}, status=404)

        return response.json({"test": test})

    @staticmethod
    async def teacher_create_test(request: Request, response: Response):
        user = TestController._require_teacher(request)
        if not user:
            return response.json({"error": "Unauthorized: Teacher access required"}, status=403)

        data = await request.json()
        if not data or not data.get("title"):
            return response.json({"error": "Test title is required"}, status=400)

        test = await test_service.create_test(user["id"], data)
        if not test:
            return response.json({"error": "Failed to create test"}, status=500)

        return response.json({"success": True, "test": test}, status=201)

    @staticmethod
    async def teacher_update_test(request: Request, response: Response):
        user = TestController._require_teacher(request)
        if not user:
            return response.json({"error": "Unauthorized: Teacher access required"}, status=403)

        test_id = request.params.get("id") or request.query.get("id")
        if not test_id:
            return response.json({"error": "Missing test id"}, status=400)

        data = await request.json()
        test = await test_service.update_test(test_id, user["id"], data)
        if not test:
            return response.json({"error": "Failed to update test or test not found"}, status=404)

        return response.json({"success": True, "test": test})

    @staticmethod
    async def teacher_delete_test(request: Request, response: Response):
        user = TestController._require_teacher(request)
        if not user:
            return response.json({"error": "Unauthorized: Teacher access required"}, status=403)

        test_id = request.params.get("id") or request.query.get("id")
        if not test_id:
            return response.json({"error": "Missing test id"}, status=400)

        success = await test_service.delete_test(test_id, user["id"])
        if not success:
            return response.json({"error": "Failed to delete test or test not found"}, status=404)

        return response.json({"success": True, "message": "Test deleted successfully"})

    @staticmethod
    async def teacher_test_submissions(request: Request, response: Response):
        user = TestController._require_teacher(request)
        if not user:
            return response.json({"error": "Unauthorized: Teacher access required"}, status=403)

        test_id = request.params.get("id") or request.query.get("id")
        if not test_id:
            return response.json({"error": "Missing test id"}, status=400)

        submissions = await test_service.get_test_submissions(test_id, user["id"])
        return response.json({"submissions": submissions})

    @staticmethod
    async def teacher_import_questions(request: Request, response: Response):
        user = TestController._require_teacher(request)
        if not user:
            return response.json({"error": "Unauthorized: Teacher access required"}, status=403)

        file_bytes = b""
        filename = ""

        content_type = request.headers.get("content-type", "")
        if "multipart/form-data" in content_type or "application/x-www-form-urlencoded" in content_type:
            try:
                form = await request.raw.form()
                uploaded_file = form.get("file")
                if uploaded_file and hasattr(uploaded_file, "read"):
                    file_bytes = await uploaded_file.read()
                    filename = getattr(uploaded_file, "filename", "questions.csv")
                elif uploaded_file and isinstance(uploaded_file, (bytes, bytearray)):
                    file_bytes = bytes(uploaded_file)
                    filename = "questions.csv"
            except Exception:
                pass

        if not file_bytes:
            try:
                json_data = await request.json()
                if isinstance(json_data, dict):
                    filename = json_data.get("filename", "questions.json")
                    if "content" in json_data:
                        raw_c = json_data["content"]
                        if isinstance(raw_c, str):
                            file_bytes = raw_c.encode("utf-8")
                        elif isinstance(raw_c, (bytes, bytearray)):
                            file_bytes = bytes(raw_c)
                    elif "data" in json_data:
                        import base64
                        file_bytes = base64.b64decode(json_data["data"])
            except Exception:
                pass

        if not file_bytes:
            raw_body = await request.body()
            if raw_body:
                file_bytes = raw_body
                filename = request.query.get("filename", "questions.csv")

        if not file_bytes:
            return response.json({"error": "No file uploaded or file is empty"}, status=400)

        questions = test_service.parse_imported_questions(file_bytes, filename)
        if not questions:
            return response.json({"error": "No questions found in the file or file format is invalid. Please use the sample template."}, status=400)

        return response.json({
            "success": True,
            "questions": questions,
            "count": len(questions),
            "message": f"Successfully imported {len(questions)} questions"
        })

    @staticmethod
    async def download_sample_template(request: Request, response: Response):
        fmt = request.query.get("format", "xlsx").lower().strip()
        if fmt == "json":
            content = test_service.get_sample_json().encode("utf-8")
            return response.file(content, "questions_sample.json", media_type="application/json")
        elif fmt == "csv":
            content = test_service.get_sample_csv().encode("utf-8-sig")
            return response.file(content, "questions_sample.csv", media_type="text/csv; charset=utf-8")
        else:
            content = test_service.get_sample_xlsx()
            return response.file(
                content,
                "questions_sample.xlsx",
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

    @staticmethod
    async def student_stats(request: Request, response: Response):
        user = TestController._require_auth(request)
        if not user:
            return response.json({"error": "Authentication required"}, status=401)

        tests = await test_service.get_student_tests(user["id"])
        submissions = await test_service.get_student_submissions(user["id"])
        return response.json({"total_tests": len(tests), "total_submissions": len(submissions)})

    @staticmethod
    async def student_tests(request: Request, response: Response):
        user = TestController._require_auth(request)
        if not user:
            return response.json({"error": "Authentication required"}, status=401)

        tests = await test_service.get_student_tests(user["id"])
        return response.json({"tests": tests})

    @staticmethod
    async def student_active_tests(request: Request, response: Response):
        user = TestController._require_auth(request)
        if not user:
            return response.json({"error": "Authentication required"}, status=401)

        active = await test_service.get_student_active_tests(user["id"])
        return response.json({"active_tests": active})

    @staticmethod
    async def student_my_submissions(request: Request, response: Response):
        user = TestController._require_auth(request)
        if not user:
            return response.json({"error": "Authentication required"}, status=401)

        submissions = await test_service.get_student_submissions(user["id"])
        return response.json({"submissions": submissions})

    @staticmethod
    async def student_get_test(request: Request, response: Response):
        user = TestController._require_auth(request)
        if not user:
            return response.json({"error": "Authentication required"}, status=401)

        test_id = request.params.get("id") or request.query.get("id")
        if not test_id:
            return response.json({"error": "Missing test id"}, status=400)

        test = await test_service.get_test_details(test_id, include_correct=False)
        if not test:
            return response.json({"error": "Test not found"}, status=404)

        session_info = await test_service.get_or_create_active_test(user["id"], test_id)

        return response.json({"test": test, "session": session_info})

    @staticmethod
    async def student_save_progress(request: Request, response: Response):
        user = TestController._require_auth(request)
        if not user:
            return response.json({"error": "Authentication required"}, status=401)

        test_id = request.params.get("id") or request.query.get("id")
        if not test_id:
            return response.json({"error": "Missing test id"}, status=400)

        data = await request.json()
        answers = data.get("answers", {})

        result = await test_service.save_test_progress(user["id"], test_id, answers)
        return response.json(result)

    @staticmethod
    async def student_submit_test(request: Request, response: Response):
        user = TestController._require_auth(request)
        if not user:
            return response.json({"error": "Authentication required"}, status=401)

        test_id = request.params.get("id") or request.query.get("id")
        if not test_id:
            return response.json({"error": "Missing test id"}, status=400)

        data = await request.json()
        answers = data.get("answers", {})
        time_spent = int(data.get("time_spent", 0))

        result = await test_service.submit_test(test_id, user["id"], answers, time_spent)
        if not result:
            return response.json({"error": "Failed to evaluate and save test submission"}, status=500)

        return response.json({"success": True, "result": result})

    @staticmethod
    async def leaderboard(request: Request, response: Response):
        return response.json({"leaderboard": []})


test_controller = TestController()
