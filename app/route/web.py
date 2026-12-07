from app.controller.main_controller import main_controller
from app.controller.auth_controller import auth_controller
from app.controller.test_controller import test_controller
from app.controller.admin_controller import admin_controller
from project.route import Route

route = Route()

route.get("/", main_controller.home)
route.get("/login", main_controller.login)
route.get("/admin", main_controller.admin)
route.get("/teacher", main_controller.teacher)
route.get("/student", main_controller.student)
route.get("/create-test", main_controller.create_test)
route.get("/take-test", main_controller.take_test)

route.get("/auth/google", auth_controller.google_login)
route.get("/auth/google/callback", auth_controller.google_callback)
route.get("/logout", auth_controller.logout)
route.post("/logout", auth_controller.logout)
route.get("/api/me", auth_controller.me)

route.get("/api/admin/teachers", admin_controller.list_teachers)
route.post("/api/admin/teachers", admin_controller.add_teacher)
route.delete("/api/admin/teachers/{id}", admin_controller.remove_teacher)
route.post("/api/admin/teachers/{id}/delete", admin_controller.remove_teacher)
route.get("/api/admin/stats", admin_controller.stats)
route.get("/api/admin/tests", admin_controller.tests)
route.delete("/api/admin/tests/{id}", admin_controller.delete_test)
route.post("/api/admin/tests/{id}/delete", admin_controller.delete_test)
route.get("/api/admin/students", admin_controller.students)
route.get("/api/admin/submissions", admin_controller.submissions)

route.get("/api/teacher/stats", test_controller.teacher_stats)
route.get("/api/teacher/tests", test_controller.teacher_tests)
route.get("/api/teacher/tests/{id}", test_controller.teacher_get_test)
route.post("/api/teacher/tests", test_controller.teacher_create_test)
route.put("/api/teacher/tests/{id}", test_controller.teacher_update_test)
route.post("/api/teacher/tests/{id}/update", test_controller.teacher_update_test)
route.delete("/api/teacher/tests/{id}", test_controller.teacher_delete_test)
route.post("/api/teacher/tests/{id}/delete", test_controller.teacher_delete_test)
route.get("/api/teacher/tests/{id}/submissions", test_controller.teacher_test_submissions)
route.post("/api/teacher/import-questions", test_controller.teacher_import_questions)
route.get("/api/sample-template", test_controller.download_sample_template)

route.get("/api/student/stats", test_controller.student_stats)
route.get("/api/student/tests", test_controller.student_tests)
route.get("/api/student/active-tests", test_controller.student_active_tests)
route.get("/api/student/my-submissions", test_controller.student_my_submissions)
route.get("/api/student/tests/{id}", test_controller.student_get_test)
route.post("/api/student/tests/{id}/progress", test_controller.student_save_progress)
route.post("/api/student/tests/{id}/save-progress", test_controller.student_save_progress)
route.post("/api/student/tests/{id}/submit", test_controller.student_submit_test)
route.get("/api/leaderboard", test_controller.leaderboard)
