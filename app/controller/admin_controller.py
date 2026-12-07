from project.request import Request
from project.response import Response
from app.service.auth_service import auth_service


class AdminController:
    @staticmethod
    def _require_admin(request: Request):
        user = auth_service.get_user_from_request(request)
        if not user or user.get("role") != "admin":
            return None
        return user

    @staticmethod
    async def stats(request: Request, response: Response):
        user = AdminController._require_admin(request)
        if not user:
            return response.json({"error": "Unauthorized: Admin access required"}, status=403)

        stats = await auth_service.get_admin_stats()
        return response.json({"stats": stats})

    @staticmethod
    async def teachers(request: Request, response: Response):
        user = AdminController._require_admin(request)
        if not user:
            return response.json({"error": "Unauthorized: Admin access required"}, status=403)

        teachers = await auth_service.get_teachers()
        return response.json({"teachers": teachers})

    list_teachers = teachers

    @staticmethod
    async def add_teacher(request: Request, response: Response):
        user = AdminController._require_admin(request)
        if not user:
            return response.json({"error": "Unauthorized: Admin access required"}, status=403)

        data = await request.json()
        email = (data.get("email") or "").strip().lower()
        name = (data.get("name") or "").strip()

        if not email or "@" not in email:
            return response.json({"error": "Valid email address is required"}, status=400)

        teacher = await auth_service.add_teacher(email=email, name=name)
        if not teacher:
            return response.json({"error": "Failed to add teacher"}, status=500)

        return response.json({"success": True, "teacher": teacher}, status=201)

    @staticmethod
    async def remove_teacher(request: Request, response: Response):
        user = AdminController._require_admin(request)
        if not user:
            return response.json({"error": "Unauthorized: Admin access required"}, status=403)

        teacher_id = request.params.get("id") or request.query.get("id")
        if not teacher_id:
            return response.json({"error": "Missing teacher id"}, status=400)

        success = await auth_service.remove_teacher(int(teacher_id))
        if not success:
            return response.json({"error": "Failed to remove teacher"}, status=500)

        return response.json({"success": True, "message": "Teacher removed successfully"})

    @staticmethod
    async def tests(request: Request, response: Response):
        user = AdminController._require_admin(request)
        if not user:
            return response.json({"error": "Unauthorized: Admin access required"}, status=403)

        tests = await auth_service.get_all_tests_admin()
        return response.json({"tests": tests})

    @staticmethod
    async def delete_test(request: Request, response: Response):
        user = AdminController._require_admin(request)
        if not user:
            return response.json({"error": "Unauthorized: Admin access required"}, status=403)

        test_id = request.params.get("id") or request.query.get("id")
        if not test_id:
            return response.json({"error": "Missing test id"}, status=400)

        success = await auth_service.delete_test_admin(int(test_id))
        if not success:
            return response.json({"error": "Failed to delete test"}, status=500)

        return response.json({"success": True, "message": "Test deleted successfully"})

    @staticmethod
    async def students(request: Request, response: Response):
        user = AdminController._require_admin(request)
        if not user:
            return response.json({"error": "Unauthorized: Admin access required"}, status=403)

        students = await auth_service.get_all_students_admin()
        return response.json({"students": students})

    @staticmethod
    async def submissions(request: Request, response: Response):
        user = AdminController._require_admin(request)
        if not user:
            return response.json({"error": "Unauthorized: Admin access required"}, status=403)

        limit = int(request.query.get("limit", 100))
        submissions = await auth_service.get_all_submissions_admin(limit=limit)
        return response.json({"submissions": submissions})


admin_controller = AdminController()
