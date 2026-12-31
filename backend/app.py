import os
from flask import Flask, g, jsonify, send_from_directory, request
from flask_cors import CORS
from dotenv import load_dotenv
from utils.errors import configure_logging, register_error_handlers
from pathlib import Path

# ==== LOAD ENV ====
# Read backend/.env from this file's own folder. utf-8-sig also accepts a file
# saved by Windows Notepad with a hidden byte-order mark.
ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_PATH, encoding="utf-8-sig")

# ==== CORE ====
from utils.auth import Login, Logout, db, bcrypt
from utils.auth_middleware import login_required
from utils.tenant_routing import TenantRoutingMiddleware, bind_request_tenant
from utils.production import init_production, tenant_cors_origins
from utils.assignments import ASSIGNMENT_BASE, UPLOAD_BASE, TeacherSubjectAssignmentsAPI
from utils.mail_admin import (
    BroadcastAPI,
    BroadcastDetailAPI,
    PlatformMailAPI,
    PlatformMailTestAPI,
    SchoolMailAPI,
    SchoolMailTestAPI,
)
from utils.preferences import DeveloperPreferencesAPI, MyPreferencesAPI
from utils.photos import MyPhotoAPI, ProfilePhotoAPI
from utils.password_reset import ForgotPasswordAPI, ResetPasswordAPI
from utils.library_membership import StudentLibraryMembershipAPI
from utils.platform import SchoolPlanAPI  # noqa: E402
from utils.db_connection_admin import register_database_routes  # noqa: E402
from utils.user_totp import UserTwoFactorAPI  # noqa: E402
from utils.activity_audit import register_activity_audit  # noqa: E402
from utils.fee_reports import register_fee_report_routes  # noqa: E402
from utils.session_policy import register_session_routes  # noqa: E402
from utils.platform import DeveloperSessionAPI  # noqa: E402
from utils.developer_admin import register_developer_admin_routes  # noqa: E402
from utils.school_admins import register_school_admin_routes  # noqa: E402
from utils.school_delete import register_school_delete_routes  # noqa: E402
from utils.school_export import register_school_export_routes  # noqa: E402
from utils.people_profile import register_people_profile_routes  # noqa: E402
from utils.rolePermissionManagement import RBACRoleSessionTimeoutAPI  # noqa: E402
from utils.settings_admin import ServiceReloadAPI, SettingsAPI, SettingsApplyAPI
from utils.profile import (
    DeveloperPasswordAPI,
    DeveloperProfileAPI,
    MyPasswordAPI,
    MyProfileAPI,
)
from utils.login_branding import (
    PublicBrandingAPI,
    PublicBrandingAssetAPI,
    SchoolBrandingAPI,
    SchoolBrandingAssetAPI,
)
from utils.platform import (
    DeveloperLoginTwoFactorAPI,
    DeveloperTwoFactorAPI,
    PlatformInfoAPI,
    SchoolActivityAPI,
    SchoolDatabaseAPI,
    SchoolDomainDetailAPI,
    SchoolDomainsAPI,
    SchoolDomainVerifyAPI,
    TenantCheckAPI,
    ExtendTrialAPI,
    ResetAdminPasswordAPI,
    DeveloperAuditAPI,
    DeveloperLogin,
    DeveloperLogout,
    PlatformStatsAPI,
    SchoolDetailAPI,
    SchoolListCreateAPI,
    SchoolStatusAPI,
)

# ==== STUDENT / TEACHER ====
from utils.studentDetails import (
    StudentDetails,
    UpdateStudentProfile,
    ChangePassword,
    AdminStudentsListAPI,
)

from utils.teacherDetails import (
    TeacherDetails,
    UpdateTeacherProfile,
    ChangeTeacherPassword,
)

from utils.adminsDetails import (
    AdminDetails,
    UpdateAdminProfile,
    ChangeAdminPassword,
    AdminListAPI,
    CreateAdminAPI,
)

# ==== STAFF DIRECTORY (Accounts Admin's combined Staff section) ====
from utils.staffDirectory import AdminStaffListAPI

# ==== ACCOUNTS (fees, payroll, general ledger) ====
from utils.accounts import (
    StudentFeeOverviewAPI,
    FeeInstallmentListAPI,
    FeeInstallmentDetailAPI,
    FeePaymentListAPI,
    FeePaymentDetailAPI,
    FeeDashboardSummaryAPI,
    StaffSalaryOverviewAPI,
    SalaryStructureAPI,
    PayslipListAPI,
    PayslipDetailAPI,
    PayrollSummaryAPI,
    AccountsTransactionListAPI,
    AccountsTransactionDetailAPI,
    FeeStructureListAPI,
    FeeStructureDetailAPI,
    FeeStructureApplyAPI,
    FeeStructurePreviewAPI,
    FeeTargetsAPI,
    FeeTargetStudentsAPI,
    StudentSchoolFeesAPI,
    PendingFeesListAPI,
    AccountsBatchOptionsAPI,
    FeeReportsAPI,
    ExpenseCategoryListAPI,
    ExpenseCategoryDetailAPI,
    PayrollStaffListAPI,
    PayslipsAllListAPI,
    RunPayrollAPI,
    BankAccountListAPI,
    BankAccountDetailAPI,
    FinancialOverviewAPI,
    ProfitLossAPI,
    SendFeeRemindersAPI,
    AccountsActivityLogsAPI,
)
from utils.assets import (
    CreateAssetAPI,
    GetAssetsAPI,
    AssetDetailsAPI,
    UpdateAssetAPI,
    DeleteAssetAPI,
    RestoreAssetAPI,
    GetDeletedAssetsAPI,
)

# ====  ASSIGNMENTS ====
from utils.assignments import (
    SubmitAssignmentAPI,
    GetStudentAssignmentsAPI,
    CreateAssignmentAPI,
    TeacherAssignmentsAPI,
    AssignmentSubmissionListAPI,
    GradeAssignmentAPI,
    UpdateAssignmentAPI,
    DeleteAssignmentAPI,
    ForceResubmitAPI,
)

# ==== NOTIFICATIONS ====
from utils.Notifications import (
    NotificationsAPI,
    MarkNotificationReadAPI,
    MarkAllNotificationsReadAPI,
    DeleteNotificationAPI,
    UnreadNotificationCountAPI,
    LibraryNotificationsAPI,
    LibraryNotificationRetryAPI,
    LibraryNotificationDetailsAPI,
    ActivityLogsAPI,
)

# ==== LEAVES ====
from utils.leaves import (
    TeacherLeaveCancelAPI,
    ApplyLeave,
    TeacherLeaveHistory,
    TeacherLeaveBalanceAPI,
    UpdateLeaveStatus,
    AllStudentLeaves,
    ApplyStudentLeave,
    StudentLeaveHistory,
    UpdateStudentLeaveStatus,
    DeleteStudentLeave,
    AllTeacherLeaves,
    AdminLeaveDashboard,
)

# ==== ACADEMICS ====
from utils.attendance import (
    StudentAttendanceAPI,
    DownloadAttendancePDF,
    TeacherAssignedClassesAPI,
    StudentsByClassAPI,
    AttendanceMarkAPI,
    GetAttendanceByDateAPI,
    DownloadTeacherAttendanceReportAPI,
    AttendanceFilterOptionsAPI,
    AdminAttendanceStatsAPI,
    AdminAttendanceListAPI,
    UpdateAttendanceStatusAPI,
    MarkAllAttendanceAPI,
)

from utils.timetable import (
    StudentTimetableAPI,
    TeacherTimetableAPI,
    DownloadTeacherTimetablePDFAPI,
    TimetableLectureAPI,
    AdminTimetableAPI,
    TimetableOptionsAPI,
    TimetablePeriodsAPI,
    AdminTimetablePDFAPI,
)

from utils.academic import (
    StudentExamResultsAPI,
    PerformanceAPI,
    UpcomingExamsAPI,
    DownloadResultPDF,
    ExamFilterOptionsAPI,
    TeacherSubjectsAPI,
    TeacherClassesAPI,
    TeacherStudentsAPI,
    TeacherStudentMarksAPI,
    SaveTeacherMarksAPI,
    TeacherReportCardAPI,
    TeacherAnalyticsAPI,
    TeacherAnalyticsPDFAPI,
    AdminExamOptionsAPI,
    AdminExamTermAPI,
    AdminExamDashboardAPI,
    AdminExamClassDetailsAPI,
    AdminExamVerifyAPI,
    AdminExamPublishAPI,
    AdminExamSchedulePublishAPI,
    AdminExamBulkEditAPI,
    AdminExamResultsAPI,
    AdminExamReportsPDFAPI,
    AdminExamReportCardsPDFAPI,
    TeacherExamsAPI,
    AdminExamMarksEntryPermissionAPI,
    AdminBatchesAPI,
    AdminBatchDetailAPI,
    AdminBatchSetCurrentAPI,
    AdminBatchOverviewAPI,
    AdminBatchRolloverAPI,
    AdminDivisionsAPI,
    AdminDivisionDetailAPI,
    AdminSectionsAPI,
    AdminSectionDetailAPI,
    AdminAcademicClassesAPI,
    AdminAcademicClassDetailAPI,
    AdminAcademicSetupOptionsAPI,
)

# ==== OTHER ====
from utils.hostel import (
    StudentHostelDetails,
    CreateHostelComplaint,
    StudentHostelFeesAPI,
    StudentHostelLeaveRequestAPI,
    StudentHostelLeaveRequestCancelAPI,
    StudentHostelVisitorAPI,
    StudentHostelMessMenuAPI,
    StudentHostelAttendanceAPI,
    HostelListAPI,
    HostelDetailAPI,
    HostelBlockListAPI,
    HostelBlockDetailAPI,
    HostelFloorListAPI,
    HostelFloorDetailAPI,
    HostelRoomListAPI,
    HostelRoomDetailAPI,
    HostelBedListAPI,
    HostelBedDetailAPI,
    HostelBedAllocateAPI,
    HostelBedVacateAPI,
    HostelStructureOverviewAPI,
    HostelUnallocatedStudentsAPI,
    HostelStudentSearchAPI,
    HostelAllocationListAPI,
    HostelAllocationCheckoutAPI,
    HostelAllocationTransferAPI,
    HostelStaffListAPI,
    HostelStaffDetailAPI,
    HostelVisitorListAPI,
    HostelVisitorDetailAPI,
    HostelVisitorApproveAPI,
    HostelVisitorRejectAPI,
    HostelVisitorCheckoutAPI,
    HostelAttendanceListAPI,
    HostelAttendanceMarkAPI,
    HostelMovementListAPI,
    HostelMovementCheckInAPI,
    HostelLeaveRequestListAPI,
    HostelLeaveRequestDetailAPI,
    HostelLeaveRequestApproveAPI,
    HostelLeaveRequestRejectAPI,
    HostelLeaveRequestReturnAPI,
    HostelMessMenuListAPI,
    HostelMessMenuDetailAPI,
    HostelMealAttendanceListAPI,
    HostelMealAttendanceMarkAPI,
    HostelMealAttendanceBulkMarkAPI,
    HostelComplaintListAPI,
    HostelComplaintUpdateAPI,
    HostelMaintenanceListAPI,
    HostelMaintenanceDetailAPI,
    HostelFeeStructureListAPI,
    HostelFeeStructureDetailAPI,
    HostelFeeGenerateAPI,
    HostelFeeListAPI,
    HostelFeeDetailAPI,
    HostelFeePaymentListAPI,
    HostelActivityLogListAPI,
    HostelReportsAPI,
)

from utils.school_overview import ParentsAPI, EventsAPI, EventDetailAPI
from utils.school_dashboard import SchoolOverviewAPI
from utils.global_search import GlobalSearchAPI
from utils.school_branding import SchoolLogoAPI, SchoolLogoServeAPI, SchoolMeAPI
from utils.announcement import (
    CreateNoticeAPI,
    StudentNoticeAPI,
    TeacherNoticeAPI,
    AdminNoticeAPI,
    AdminNoticeManageAPI,
    DeleteNoticeAPI,
    MarkNoticeReadAPI,
)

from utils.library import (
    StudentLibraryAPI,
    StudentLibraryDashboardAPI,
    StudentLibraryCatalogAPI,
    LibraryCategoryListAPI,
    LibraryCategoryDetailAPI,
    LibraryCategoryStatusAPI,
    LibraryCategoryOptionsAPI,
    LibraryAuthorListAPI,
    LibraryAuthorDetailAPI,
    LibraryAuthorStatusAPI,
    LibraryAuthorOptionsAPI,
    LibraryBookListAPI,
    LibraryBookOptionsAPI,
    LibraryBookDetailAPI,
    LibraryBookStatusAPI,
    LibraryStudentsAPI,
    LibraryStudentFinePaymentAPI,
    LibraryTeachersAPI,
    LibraryTeacherDetailsAPI,
    LibraryTeacherFinePaymentAPI,
    LibraryMembersAPI,
    LibraryMemberDetailsAPI,
    LibraryCirculationOptionsAPI,
    LibraryCirculationAPI,
    LibraryCirculationReturnAPI,
    LibraryReturnOptionsAPI,
    LibraryReturnBookAPI,
    LibraryReturnedBooksAPI,
    LibraryFinesAPI,
    LibraryFineActionAPI,
    LibraryFineDetailsAPI,
    LibraryTransactionsAPI,
    LibraryReportsAPI,
    LibraryDashboardAPI,
)

from utils.teacherMyClasses import TeacherMyClasses, MyClasses
from utils.studentEnrollment import (
    EnrollStudentAPI,
    StudentPromotionAPI,
    StudentEnrollmentPreviewAPI,
    StudentEnrollmentOptionsAPI,
)

from utils.TeacherManagement import (
    AdminTeachersAPI,
    AdminTeacherDetailAPI,
    AdminTeacherOptionsAPI,
    AdminTeacherAssignmentsAPI,
    AdminTeacherPasswordAPI,
    AdminTeacherStatusAPI,
)

from utils.subjects import AdminSubjectsAPI, AdminSubjectDetailAPI

from utils.rolePermissionManagement import MyRBACAccessAPI, RBACBootstrapAPI, RBACRoleDetailAPI, RBACRoleListAPI, RBACRolePermissionAPI, RBACUserAccessAPI, RBACUserListAPI, RBACUserOverrideAPI, RBACUserRoleAPI, MyDashboardAccessAPI, MyRBACAccessAPI


# CREATE APP
def create_app():
    configure_logging()
    from utils.database import prepare_metadata
    prepare_metadata()
    app = Flask(__name__)
    # Strip /y22-style version prefixes and record the host's tenant before routing.
    app.wsgi_app = TenantRoutingMiddleware(app.wsgi_app)

    # ==== CONFIG ====
    is_production = os.getenv("FLASK_ENV", "development") == "production"

    from utils.database import platform_url
    try:
        platform_uri, platform_args = platform_url()
    except RuntimeError as exc:
        raise RuntimeError(
            f"{exc} The app reads backend/.env ({ENV_PATH}, "
            f"{'found' if ENV_PATH.exists() else 'NOT FOUND'})."
        ) from exc
    app.config["SQLALCHEMY_DATABASE_URI"] = platform_uri
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
 	   "connect_args": platform_args,
	    "pool_pre_ping": True,
	    "pool_recycle": 1800,
	}
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    secret_key = os.getenv("APP_SECRET_KEY") or os.getenv("JWT_SECRET")
    if is_production and not secret_key:
        raise RuntimeError(
            "APP_SECRET_KEY is not set. Refusing to start in production "
            "without one — set it in your environment (see .env.example)."
        )
    app.config["SECRET_KEY"] = secret_key or "dev-only-insecure-secret"
    # Largest request body accepted (uploads). Stops oversized uploads exhausting the server.
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

    # ==== INIT ====
    db.init_app(app)
    bcrypt.init_app(app)

    # ==== CORS ====
    cors_origins_env = os.getenv("CORS_ORIGINS", "http://localhost:5173")
    cors_origins = [o.strip() for o in cors_origins_env.split(",") if o.strip()]
    # Every school's own addresses (<tenant>.login.<base>, <tenant>.api.<base>),
    # built from TENANT_BASE_DOMAIN with strict end anchors.
    cors_origins += tenant_cors_origins()

    CORS(
        app,
        supports_credentials=True,
        origins=cors_origins,
        # Headers the browser may send. The two CSRF headers are required for every change
        # made with the session cookie (see utils/session.py).
        allow_headers=[
            "Content-Type",
            "Authorization",
            "X-CSRF-Token",
            "X-Dev-CSRF-Token",
            "X-Token-Transport",
        ],
        expose_headers=["Retry-After", "X-Request-ID"],
        methods=[
            "GET",
            "POST",
            "PUT",
            "PATCH",
            "DELETE",
            "OPTIONS",
        ],
    )

    @app.before_request
    def handle_options():
        if request.method == "OPTIONS":
            return jsonify({"message": "OK"}), 200

    @app.before_request
    def pick_school_database():
        # Each school's data lives in its own database; select it from the host.
        return bind_request_tenant()

    # Proxy headers, security headers, /healthz and /readyz, production checks.
    init_production(app, db, is_production)

    # HEALTH
    @app.route("/")
    def health():
        return {"status": "API Running"}, 200

    # AUTH
    app.add_url_rule("/api/login", view_func=Login.as_view("login"), methods=["POST"])


    app.add_url_rule(
        "/api/logout",
        view_func=login_required(Logout.as_view("logout")),
        methods=["POST"],
    )

    # ================= PLATFORM / DEVELOPER (multi-school) =================
    app.add_url_rule(
        "/api/developer/login",
        view_func=DeveloperLogin.as_view("developer_login"),
        methods=["POST"],
    )
    app.add_url_rule(
        "/api/developer/logout",
        view_func=DeveloperLogout.as_view("developer_logout"),
        methods=["POST"],
    )
    app.add_url_rule(
        "/api/developer/schools",
        view_func=SchoolListCreateAPI.as_view("developer_schools"),
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/developer/schools/<int:school_id>",
        view_func=SchoolDetailAPI.as_view("developer_school_detail"),
        methods=["GET", "PUT"],
    )
    app.add_url_rule(
        "/api/developer/schools/<int:school_id>/status",
        view_func=SchoolStatusAPI.as_view("developer_school_status"),
        methods=["POST"],
    )
    app.add_url_rule(
        "/api/developer/tenants/check",
        view_func=TenantCheckAPI.as_view("developer_tenant_check"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/developer/schools/<int:school_id>/domains",
        view_func=SchoolDomainsAPI.as_view("developer_school_domains"),
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/developer/schools/<int:school_id>/domains/<int:domain_id>",
        view_func=SchoolDomainDetailAPI.as_view("developer_school_domain_detail"),
        methods=["DELETE"],
    )
    app.add_url_rule(
        "/api/developer/schools/<int:school_id>/domains/<int:domain_id>/verify",
        view_func=SchoolDomainVerifyAPI.as_view("developer_school_domain_verify"),
        methods=["POST"],
    )
    app.add_url_rule(
        "/api/developer/schools/<int:school_id>/database",
        view_func=SchoolDatabaseAPI.as_view("developer_school_database"),
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/developer/schools/<int:school_id>/branding",
        view_func=SchoolBrandingAPI.as_view("developer_school_branding"),
        methods=["GET", "PUT"],
    )
    app.add_url_rule(
        "/api/developer/schools/<int:school_id>/branding/<kind>",
        view_func=SchoolBrandingAssetAPI.as_view("developer_school_branding_asset"),
        methods=["POST", "DELETE"],
    )
    app.add_url_rule(
        "/api/public/branding",
        view_func=PublicBrandingAPI.as_view("public_branding"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/public/branding/asset/<kind>",
        view_func=PublicBrandingAssetAPI.as_view("public_branding_asset"),
        methods=["GET"],
    )
    app.add_url_rule("/api/developer/mail/platform", view_func=PlatformMailAPI.as_view("developer_platform_mail"), methods=["GET", "PUT"])
    app.add_url_rule("/api/developer/mail/platform/test", view_func=PlatformMailTestAPI.as_view("developer_platform_mail_test"), methods=["POST"])
    app.add_url_rule("/api/developer/schools/<int:school_id>/mail", view_func=SchoolMailAPI.as_view("developer_school_mail"), methods=["GET", "PUT", "DELETE"])
    app.add_url_rule("/api/developer/schools/<int:school_id>/mail/test", view_func=SchoolMailTestAPI.as_view("developer_school_mail_test"), methods=["POST"])
    register_database_routes(app)
    register_activity_audit(app)
    register_fee_report_routes(app)
    register_session_routes(app)
    register_people_profile_routes(app)
    app.add_url_rule(
        "/api/developer/session",
        view_func=DeveloperSessionAPI.as_view("developer_session"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/rbac/roles/<int:role_id>/session-timeouts",
        view_func=RBACRoleSessionTimeoutAPI.as_view("rbac_role_session_timeouts"),
        methods=["PUT"],
    )
    app.add_url_rule(
        "/api/me/2fa",
        view_func=UserTwoFactorAPI.as_view("me_two_factor"),
        methods=["GET", "POST", "PUT", "DELETE"],
    )
    app.add_url_rule("/api/developer/broadcasts", view_func=BroadcastAPI.as_view("developer_broadcasts"), methods=["GET", "POST"])
    app.add_url_rule("/api/developer/broadcasts/<int:broadcast_id>", view_func=BroadcastDetailAPI.as_view("developer_broadcast_detail"), methods=["GET"])
    app.add_url_rule("/api/developer/settings", view_func=SettingsAPI.as_view("developer_settings"), methods=["GET", "PUT"])
    app.add_url_rule("/api/developer/settings/apply", view_func=SettingsApplyAPI.as_view("developer_settings_apply"), methods=["POST"])
    app.add_url_rule("/api/developer/service/reload", view_func=ServiceReloadAPI.as_view("developer_service_reload"), methods=["POST"])
    app.add_url_rule(
        "/api/admin/students/<int:student_id>/library-membership",
        view_func=StudentLibraryMembershipAPI.as_view("student_library_membership"),
        methods=["PUT"],
    )
    app.add_url_rule("/api/password/forgot", view_func=ForgotPasswordAPI.as_view("password_forgot"), methods=["POST"])
    app.add_url_rule("/api/password/reset", view_func=ResetPasswordAPI.as_view("password_reset"), methods=["POST"])
    app.add_url_rule("/api/me/photo", view_func=MyPhotoAPI.as_view("my_photo"), methods=["POST", "DELETE"])
    app.add_url_rule("/api/profile-photo/<filename>", view_func=ProfilePhotoAPI.as_view("profile_photo"), methods=["GET"])
    app.add_url_rule("/api/me/profile", view_func=MyProfileAPI.as_view("my_profile"), methods=["GET", "PUT"])
    app.add_url_rule("/api/me/preferences", view_func=MyPreferencesAPI.as_view("my_preferences"), methods=["GET", "PUT"])
    app.add_url_rule("/api/developer/me/preferences", view_func=DeveloperPreferencesAPI.as_view("developer_preferences"), methods=["GET", "PUT"])
    app.add_url_rule("/api/me/password", view_func=MyPasswordAPI.as_view("my_password"), methods=["POST"])
    app.add_url_rule("/api/developer/me/profile", view_func=DeveloperProfileAPI.as_view("developer_profile"), methods=["GET", "PUT"])
    app.add_url_rule("/api/developer/me/password", view_func=DeveloperPasswordAPI.as_view("developer_password"), methods=["POST"])
    register_developer_admin_routes(app)
    register_school_admin_routes(app)
    register_school_delete_routes(app)
    register_school_export_routes(app)
    app.add_url_rule(
        "/api/developer/login/2fa",
        view_func=DeveloperLoginTwoFactorAPI.as_view("developer_login_2fa"),
        methods=["POST"],
    )
    app.add_url_rule(
        "/api/developer/2fa",
        view_func=DeveloperTwoFactorAPI.as_view("developer_2fa"),
        methods=["GET", "POST", "PUT", "DELETE"],
    )
    app.add_url_rule(
        "/api/developer/schools/<int:school_id>/plan",
        view_func=SchoolPlanAPI.as_view("developer_school_plan"),
        methods=["PUT"],
    )
    app.add_url_rule(
        "/api/developer/stats",
        view_func=PlatformStatsAPI.as_view("developer_stats"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/developer/platform",
        view_func=PlatformInfoAPI.as_view("developer_platform"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/developer/audit",
        view_func=DeveloperAuditAPI.as_view("developer_audit"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/developer/schools/<int:school_id>/activity",
        view_func=SchoolActivityAPI.as_view("developer_school_activity"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/developer/schools/<int:school_id>/extend-trial",
        view_func=ExtendTrialAPI.as_view("developer_extend_trial"),
        methods=["POST"],
    )
    app.add_url_rule(
        "/api/developer/schools/<int:school_id>/reset-admin-password",
        view_func=ResetAdminPasswordAPI.as_view("developer_reset_admin_password"),
        methods=["POST"],
    )

    # RBAC ROUTES
    app.add_url_rule(
        "/api/rbac/bootstrap",
        view_func=RBACBootstrapAPI.as_view("rbac_bootstrap_api"),
        methods=["GET", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/rbac/roles",
        view_func=RBACRoleListAPI.as_view("rbac_role_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/rbac/roles/<int:role_id>",
        view_func=RBACRoleDetailAPI.as_view("rbac_role_detail_api"),
        methods=["GET", "PUT", "DELETE", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/rbac/roles/<int:role_id>/permissions",
        view_func=RBACRolePermissionAPI.as_view("rbac_role_permission_api"),
        methods=["PUT", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/rbac/users",
        view_func=RBACUserListAPI.as_view("rbac_user_list_api"),
        methods=["GET", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/rbac/users/<string:user_type>/<int:user_id>/access",
        view_func=RBACUserAccessAPI.as_view("rbac_user_access_api"),
        methods=["GET", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/rbac/users/<string:user_type>/<int:user_id>/role",
        view_func=RBACUserRoleAPI.as_view("rbac_user_role_api"),
        methods=["PUT", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/rbac/users/<string:user_type>/<int:user_id>/overrides",
        view_func=RBACUserOverrideAPI.as_view("rbac_user_override_api"),
        methods=["PUT", "DELETE", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/rbac/my-access",
        view_func=MyRBACAccessAPI.as_view("my_rbac_access_api"),
        methods=["GET", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/rbac/my-dashboards",
        view_func=MyDashboardAccessAPI.as_view("my_dashboard_access"),
    )

    # STUDENT
    app.add_url_rule(
        "/api/student/<int:id>",
        view_func=StudentDetails.as_view("student_details"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/student/update/<int:id>",
        view_func=UpdateStudentProfile.as_view("update_student"),
        methods=["PUT"],
    )

    app.add_url_rule(
        "/api/student/change-password/<int:id>",
        view_func=ChangePassword.as_view("change_student_password"),
        methods=["PUT"],
    )

    # TEACHER
    app.add_url_rule(
        "/api/<int:id>/teacher",
        view_func=TeacherDetails.as_view("teacher_details"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/<int:id>/teacher/update",
        view_func=UpdateTeacherProfile.as_view("update_teacher"),
        methods=["PUT"],
    )

    app.add_url_rule(
        "/api/teacher/<int:id>/change-password",
        view_func=ChangeTeacherPassword.as_view("change_teacher_password"),
        methods=["PUT"],
    )

    # ADMIN
    app.add_url_rule(
        "/api/<int:id>/admin",
        view_func=AdminDetails.as_view("admin_details"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/<int:id>/admin/update",
        view_func=UpdateAdminProfile.as_view("update_admin"),
        methods=["PUT"],
    )

    app.add_url_rule(
        "/api/admin/<int:id>/change-password",
        view_func=ChangeAdminPassword.as_view("change_admin_password"),
        methods=["PUT"],
    )

    app.add_url_rule(
        "/api/admin/list",
        view_func=AdminListAPI.as_view("admin_list"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/create",
        view_func=CreateAdminAPI.as_view("create_admin"),
        methods=["POST"],
    )

    # ASSETS MANAGEMENT
    app.add_url_rule(
        "/api/assets",
        view_func=GetAssetsAPI.as_view("get_assets"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/assets/create",
        view_func=CreateAssetAPI.as_view("create_asset"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/assets/<int:id>",
        view_func=AssetDetailsAPI.as_view("asset_details"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/assets/<int:id>",
        view_func=UpdateAssetAPI.as_view("update_asset"),
        methods=["PUT"],
    )

    app.add_url_rule(
        "/api/assets/<int:id>",
        view_func=DeleteAssetAPI.as_view("delete_asset"),
        methods=["DELETE"],
    )
    app.add_url_rule(
        "/api/assets/restore/<int:id>",
        view_func=RestoreAssetAPI.as_view("restore_asset"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/assets/deleted",
        view_func=GetDeletedAssetsAPI.as_view("deleted_assets"),
        methods=["GET"],
    )

    # TEACHER ASSIGNMENTS (NEW)
    app.add_url_rule(
        "/api/teacher/<int:teacher_id>/assigned-classes",
        view_func=TeacherSubjectAssignmentsAPI.as_view("teacher_assigned_classes"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/teacher/<int:teacher_id>/assignments",
        view_func=TeacherAssignmentsAPI.as_view("teacher_assignments"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/teacher/<int:teacher_id>/assignments/create",
        view_func=CreateAssignmentAPI.as_view("create_assignment"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/assignments/<int:assignment_id>/submissions",
        view_func=AssignmentSubmissionListAPI.as_view("assignment_submissions"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/submissions/<int:submission_id>/grade",
        view_func=GradeAssignmentAPI.as_view("grade_submission"),
        methods=["PUT"],
    )

    app.add_url_rule(
        "/api/teacher/<int:teacher_id>/assignments/<int:assignment_id>",
        view_func=UpdateAssignmentAPI.as_view("update_assignment"),
    )

    app.add_url_rule(
        "/api/teacher/<int:teacher_id>/assignments/<int:assignment_id>",
        view_func=DeleteAssignmentAPI.as_view("delete_assignment"),
    )

    app.add_url_rule(
        "/api/assignments/recheck/<int:submission_id>",
        view_func=ForceResubmitAPI.as_view("force_resubmit"),
        methods=["POST"],
    )

    # STUDENT ASSIGNMENTS
    app.add_url_rule(
        "/api/assignments/<int:student_id>",
        view_func=GetStudentAssignmentsAPI.as_view("student_assignments"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/assignments/submit/<int:student_id>/<int:assignment_id>",
        view_func=SubmitAssignmentAPI.as_view("submit_assignment"),
        methods=["POST"],
    )

    # ANNOUNCEMENTS
    app.add_url_rule(
        "/api/announcements",
        view_func=CreateNoticeAPI.as_view("create_notice"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/announcements/student/<int:student_id>",
        view_func=StudentNoticeAPI.as_view("student_notices"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/announcements/teacher/<int:teacher_id>",
        view_func=TeacherNoticeAPI.as_view("teacher_notices"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/announcements/admin/<int:admin_id>",
        view_func=AdminNoticeAPI.as_view("admin_notices"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/announcements/read/<int:notice_id>/<int:user_id>",
        view_func=MarkNoticeReadAPI.as_view("mark_notice_read"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/announcements/manage",
        view_func=AdminNoticeManageAPI.as_view("admin_notice_manage"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/announcements/<int:notice_id>",
        view_func=DeleteNoticeAPI.as_view("delete_notice"),
        methods=["DELETE"],
    )

    # ================= PARENTS & EVENTS (Super Admin sections) =================
    app.add_url_rule(
        "/api/developer/schools/<int:school_id>/logo",
        view_func=SchoolLogoAPI.as_view("developer_school_logo"),
        methods=["POST", "DELETE"],
    )
    app.add_url_rule(
        "/api/school-logo/<int:school_id>",
        view_func=SchoolLogoServeAPI.as_view("school_logo"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/school/me",
        view_func=SchoolMeAPI.as_view("school_me"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/search",
        view_func=GlobalSearchAPI.as_view("global_search"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/admin/school-overview",
        view_func=SchoolOverviewAPI.as_view("admin_school_overview"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/admin/parents",
        view_func=ParentsAPI.as_view("admin_parents"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/admin/events",
        view_func=EventsAPI.as_view("admin_events"),
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/admin/events/<int:event_id>",
        view_func=EventDetailAPI.as_view("admin_event_detail"),
        methods=["DELETE"],
    )

    # NOTIFICATIONS
    app.add_url_rule(
        "/api/notifications",
        view_func=NotificationsAPI.as_view("notifications"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/notifications/read/<int:notification_id>",
        view_func=MarkNotificationReadAPI.as_view("mark_notification_read"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/notifications/read-all",
        view_func=MarkAllNotificationsReadAPI.as_view("read_all_notifications"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/notifications/<int:id>",
        view_func=DeleteNotificationAPI.as_view("delete_notification"),
        methods=["DELETE"],
    )

    app.add_url_rule(
        "/api/notifications/unread-count",
        view_func=UnreadNotificationCountAPI.as_view("unread_count"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/library/notifications",
        view_func=LibraryNotificationsAPI.as_view("library_notifications_api"),
        methods=["GET", "POST"],
    )

    app.add_url_rule(
        "/api/admin/library/notifications/<int:notification_id>",
        view_func=LibraryNotificationDetailsAPI.as_view(
            "library_notification_details_api"
        ),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/library/notifications/<int:notification_id>/retry",
        view_func=LibraryNotificationRetryAPI.as_view("library_notification_retry_api"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/admin/activity-logs",
        view_func=ActivityLogsAPI.as_view("activity_logs"),
        methods=["GET"],
    )

    # LEAVES
    app.add_url_rule(
        "/api/admin/teacher/leaves",
        view_func=AllTeacherLeaves.as_view("all_teacher_leaves"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/leaves/dashboard",
        view_func=AdminLeaveDashboard.as_view("admin_leave_dashboard"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/teacher/leave/apply",
        view_func=ApplyLeave.as_view("apply_teacher_leave"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/teacher/leave/history",
        view_func=TeacherLeaveHistory.as_view("teacher_leave_history"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/teacher/leave/balance",
        view_func=TeacherLeaveBalanceAPI.as_view("teacher_leave_balance"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/teacher/leave/update/<int:leave_id>",
        view_func=UpdateLeaveStatus.as_view("update_teacher_leave"),
        methods=["POST"],
    )
    app.add_url_rule(
        "/api/teacher/leave/<int:leave_id>",
        view_func=TeacherLeaveCancelAPI.as_view("teacher_leave_cancel"),
        methods=["DELETE"],
    )

    app.add_url_rule(
        "/api/student/leave",
        view_func=ApplyStudentLeave.as_view("student_leave_apply"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/student/leave/history",
        view_func=StudentLeaveHistory.as_view("student_leave_history"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/student/leave/<int:leave_id>",
        view_func=DeleteStudentLeave.as_view("delete_student_leave"),
        methods=["DELETE"],
    )

    app.add_url_rule(
        "/api/admin/student/leaves",
        view_func=AllStudentLeaves.as_view("all_student_leaves"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/student/leave/<int:leave_id>",
        view_func=UpdateStudentLeaveStatus.as_view("update_student_leave"),
        methods=["POST"],
    )

    # ==== STUDENT ATTENDANCE ====
    app.add_url_rule(
        "/api/student/attendance/<int:student_id>",
        view_func=StudentAttendanceAPI.as_view("student_attendance"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/student/attendance/download/<int:student_id>",
        view_func=DownloadAttendancePDF.as_view("download_attendance_pdf"),
        methods=["GET"],
    )

    # ==== TEACHER ATTENDANCE ====
    app.add_url_rule(
        "/api/teacher/classes/<int:teacher_id>",
        view_func=TeacherAssignedClassesAPI.as_view("teacher_classes"),
        methods=["GET"],
    )

    # 2️⃣ Get students by class
    app.add_url_rule(
        "/api/students/by-class/<int:academic_class_id>",
        view_func=StudentsByClassAPI.as_view("students_by_class"),
        methods=["GET"],
    )

    # 3️⃣ Mark attendance (CREATE + UPDATE)
    app.add_url_rule(
        "/api/attendance/mark",
        view_func=AttendanceMarkAPI.as_view("mark_attendance"),
        methods=["POST"],
    )

    # 4️⃣ Get attendance by date
    app.add_url_rule(
        "/api/attendance",
        view_func=GetAttendanceByDateAPI.as_view("get_attendance_by_date"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/teacher/attendance/report",
        view_func=DownloadTeacherAttendanceReportAPI.as_view(
            "download_teacher_attendance_report"
        ),
    )

    # ADMIN ATTENDANCE
    app.add_url_rule(
        "/api/admin/attendance/filters",
        view_func=AttendanceFilterOptionsAPI.as_view("attendance_filters"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/attendance/stats",
        view_func=AdminAttendanceStatsAPI.as_view("admin_attendance_stats"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/attendance/list",
        view_func=AdminAttendanceListAPI.as_view("admin_attendance_list"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/attendance/update",
        view_func=UpdateAttendanceStatusAPI.as_view("admin_attendance_update"),
        methods=["PUT"],
    )

    app.add_url_rule(
        "/api/admin/attendance/mark-all",
        view_func=MarkAllAttendanceAPI.as_view("admin_attendance_mark_all"),
        methods=["POST"],
    )

    # ACADEMICS
    app.add_url_rule(
        "/api/timetable/<int:student_id>",
        view_func=StudentTimetableAPI.as_view("timetable"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/teachers/<int:teacher_id>/timetable",
        view_func=TeacherTimetableAPI.as_view("teacher_timetable_api"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/teacher/timetable/pdf/<int:teacher_id>",
        view_func=DownloadTeacherTimetablePDFAPI.as_view(
            "download_teacher_timetable_pdf"
        ),
        methods=["GET"],
    )

    # ADMIN TIMETABLE MANAGEMENT
    app.add_url_rule(
        "/api/admin/timetable/options",
        view_func=TimetableOptionsAPI.as_view("timetable_options"),
        methods=["GET"],
    )
    # PERIOD TIMES (defined per school)
    app.add_url_rule(
        "/api/admin/timetable/periods",
        view_func=TimetablePeriodsAPI.as_view("admin_timetable_periods"),
        methods=["GET", "PUT"],
    )
    # CREATE LECTURE
    app.add_url_rule(
        "/api/admin/timetable",
        view_func=TimetableLectureAPI.as_view("create_timetable_lecture"),
        methods=["POST"],
    )

    # LOAD TIMETABLE
    app.add_url_rule(
        "/api/admin/timetable",
        view_func=AdminTimetableAPI.as_view("admin_timetable"),
        methods=["GET"],
    )

    # UPDATE LECTURE
    app.add_url_rule(
        "/api/admin/timetable/<int:lecture_id>",
        view_func=TimetableLectureAPI.as_view("update_timetable_lecture"),
        methods=["PUT"],
    )

    # DELETE LECTURE
    app.add_url_rule(
        "/api/admin/timetable/<int:lecture_id>",
        view_func=TimetableLectureAPI.as_view("delete_timetable_lecture"),
        methods=["DELETE"],
    )
    app.add_url_rule(
        "/api/performance/<int:student_id>",
        view_func=PerformanceAPI.as_view("performance"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/timetable/pdf",
        view_func=AdminTimetablePDFAPI.as_view("admin_timetable_pdf"),
        methods=["GET"],
    )
    # ==== TEACHER EXAM RESULT ====
    app.add_url_rule(
        "/api/teacher/students",
        view_func=TeacherStudentsAPI.as_view("teacher_exam_students"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/teacher/subjects",
        view_func=TeacherSubjectsAPI.as_view("teacher_exam_subjects"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/teacher/classes",
        view_func=TeacherClassesAPI.as_view("teacher_exam_classes"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/teacher/marks/<int:student_id>",
        view_func=TeacherStudentMarksAPI.as_view("teacher_exam_student_marks"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/teacher/marks",
        view_func=SaveTeacherMarksAPI.as_view("teacher_exam_save_marks"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/teacher/report-card/<int:student_id>",
        view_func=TeacherReportCardAPI.as_view("teacher_exam_report_card"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/teacher/analytics",
        view_func=TeacherAnalyticsAPI.as_view("teacher_analytics"),
    )

    app.add_url_rule(
        "/api/teacher/analytics/pdf",
        view_func=TeacherAnalyticsPDFAPI.as_view("teacher_analytics_pdf"),
    )
    # ===== Student Exam and Result ==
    app.add_url_rule(
        "/api/results/<int:student_id>",
        view_func=StudentExamResultsAPI.as_view("results"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/results/pdf/<int:student_id>",
        view_func=DownloadResultPDF.as_view("result_pdf"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/results/filters/<int:student_id>",
        view_func=ExamFilterOptionsAPI.as_view("result_filters"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/teacher/exams",
        view_func=TeacherExamsAPI.as_view("teacher_exams_api"),
    )

    app.add_url_rule(
        "/api/upcoming-exams/<int:student_id>",
        view_func=UpcomingExamsAPI.as_view("upcoming_exams"),
        methods=["GET"],
    )

    # ==== ADMIN EXAM & RESULT CONTROL CENTER ====
    app.add_url_rule(
        "/api/admin/exams/<int:exam_id>/marks-entry-permission",
        view_func=AdminExamMarksEntryPermissionAPI.as_view(
            "admin_exam_marks_entry_permission"
        ),
        methods=["PUT"],
    )
    app.add_url_rule(
        "/api/admin/exams/options",
        view_func=AdminExamOptionsAPI.as_view("admin_exam_options"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/exams",
        view_func=AdminExamTermAPI.as_view("admin_exam_terms"),
        methods=["GET", "POST"],
    )

    app.add_url_rule(
        "/api/admin/exams/dashboard",
        view_func=AdminExamDashboardAPI.as_view("admin_exam_dashboard"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/exams/<int:exam_id>/details",
        view_func=AdminExamClassDetailsAPI.as_view("admin_exam_class_details"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/exams/<int:exam_id>/verify",
        view_func=AdminExamVerifyAPI.as_view("admin_exam_verify"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/admin/exams/<int:exam_id>/publish",
        view_func=AdminExamPublishAPI.as_view("admin_exam_publish"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/admin/exams/<int:exam_id>/schedule-publish",
        view_func=AdminExamSchedulePublishAPI.as_view("admin_exam_schedule_publish"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/admin/exams/results",
        view_func=AdminExamResultsAPI.as_view("admin_exam_results"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/exams/results/bulk-edit",
        view_func=AdminExamBulkEditAPI.as_view("admin_exam_bulk_edit"),
        methods=["PUT"],
    )

    app.add_url_rule(
        "/api/admin/exams/reports/pdf",
        view_func=AdminExamReportsPDFAPI.as_view("admin_exam_reports_pdf"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/exams/report-cards/pdf",
        view_func=AdminExamReportCardsPDFAPI.as_view("admin_exam_report_cards_pdf"),
        methods=["GET"],
    )
    # ACADEMIC SETUP - BATCHES
    app.add_url_rule(
        "/api/admin/academic/batches",
        view_func=AdminBatchesAPI.as_view("admin_academic_batches"),
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/admin/academic/batches/<int:batch_id>",
        view_func=AdminBatchDetailAPI.as_view("admin_academic_batch_detail"),
        methods=["PUT", "DELETE"],
    )
    app.add_url_rule(
        "/api/admin/academic/batches/<int:batch_id>/set-current",
        view_func=AdminBatchSetCurrentAPI.as_view("admin_academic_batch_set_current"),
        methods=["PUT"],
    )
    app.add_url_rule(
        "/api/admin/academic/batches/<int:batch_id>/overview",
        view_func=AdminBatchOverviewAPI.as_view("admin_academic_batch_overview"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/admin/academic/batches/<int:batch_id>/rollover",
        view_func=AdminBatchRolloverAPI.as_view("admin_academic_batch_rollover"),
        methods=["POST"],
    )

    # ACADEMIC SETUP - DIVISIONS
    app.add_url_rule(
        "/api/admin/academic/divisions",
        view_func=AdminDivisionsAPI.as_view("admin_academic_divisions"),
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/admin/academic/divisions/<int:division_id>",
        view_func=AdminDivisionDetailAPI.as_view("admin_academic_division_detail"),
        methods=["PUT", "DELETE"],
    )

    # ACADEMIC SETUP - SECTIONS
    app.add_url_rule(
        "/api/admin/academic/sections",
        view_func=AdminSectionsAPI.as_view("admin_academic_sections"),
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/admin/academic/sections/<int:section_id>",
        view_func=AdminSectionDetailAPI.as_view("admin_academic_section_detail"),
        methods=["PUT", "DELETE"],
    )

    # ACADEMIC SETUP - CLASSES (batch + division + section combination)
    app.add_url_rule(
        "/api/admin/academic/classes",
        view_func=AdminAcademicClassesAPI.as_view("admin_academic_classes"),
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/admin/academic/classes/<int:class_id>",
        view_func=AdminAcademicClassDetailAPI.as_view("admin_academic_class_detail"),
        methods=["GET", "PUT", "DELETE"],
    )

    # ACADEMIC SETUP - combined dropdown options
    app.add_url_rule(
        "/api/admin/academic/setup-options",
        view_func=AdminAcademicSetupOptionsAPI.as_view("admin_academic_setup_options"),
        methods=["GET"],
    )

    # LIBRARY CATEGORY MANAGEMENT

    app.add_url_rule(
        "/api/admin/library/categories",
        view_func=LibraryCategoryListAPI.as_view("library_category_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/library/categories/<int:category_id>",
        view_func=LibraryCategoryDetailAPI.as_view("library_category_detail_api"),
        methods=["GET", "PUT", "DELETE", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/library/categories/<int:category_id>/status",
        view_func=LibraryCategoryStatusAPI.as_view("library_category_status_api"),
        methods=["PATCH", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/library/category-options",
        view_func=LibraryCategoryOptionsAPI.as_view("library_category_options_api"),
        methods=["GET", "OPTIONS"],
    )

    # LIBRARY AUTHOR MANAGEMENT
    app.add_url_rule(
        "/api/admin/library/authors",
        view_func=LibraryAuthorListAPI.as_view("library_author_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/library/authors/<int:author_id>",
        view_func=LibraryAuthorDetailAPI.as_view("library_author_detail_api"),
        methods=["GET", "PUT", "DELETE", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/library/authors/<int:author_id>/status",
        view_func=LibraryAuthorStatusAPI.as_view("library_author_status_api"),
        methods=["PATCH", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/library/authors/options",
        view_func=LibraryAuthorOptionsAPI.as_view("library_author_options_api"),
        methods=["GET", "OPTIONS"],
    )

    # LIBRARY BOOK MANAGEMENT
    app.add_url_rule(
        "/api/admin/library/books",
        view_func=LibraryBookListAPI.as_view("library_book_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/library/books/options",
        view_func=LibraryBookOptionsAPI.as_view("library_book_options_api"),
        methods=["GET", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/library/books/<int:book_id>",
        view_func=LibraryBookDetailAPI.as_view("library_book_detail_api"),
        methods=["GET", "PUT", "DELETE", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/library/books/<int:book_id>/status",
        view_func=LibraryBookStatusAPI.as_view("library_book_status_api"),
        methods=["PATCH", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/library/students",
        view_func=LibraryStudentsAPI.as_view("library_students_api"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/library/students/<int:student_id>",
        view_func=StudentLibraryAPI.as_view("library_student_details_api"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/student/library/dashboard",
        view_func=StudentLibraryDashboardAPI.as_view("student_library_dashboard_api"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/student/library/catalog",
        view_func=StudentLibraryCatalogAPI.as_view("student_library_catalog_api"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/library/students/<int:student_id>/fine-payments",
        view_func=LibraryStudentFinePaymentAPI.as_view(
            "library_student_fine_payment_api"
        ),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/admin/library/teachers",
        view_func=LibraryTeachersAPI.as_view("library_teachers_api"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/library/teachers/<int:teacher_id>",
        view_func=LibraryTeacherDetailsAPI.as_view("library_teacher_details_api"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/library/teachers/<int:teacher_id>/fine-payments",
        view_func=LibraryTeacherFinePaymentAPI.as_view("library_teacher_fine_api"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/admin/library/members",
        view_func=LibraryMembersAPI.as_view("library_members_api"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/library/members/<string:member_type>/<int:member_id>",
        view_func=LibraryMemberDetailsAPI.as_view("library_member_details_api"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/library/circulation/options",
        view_func=LibraryCirculationOptionsAPI.as_view(
            "library_circulation_options_api"
        ),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/library/circulation",
        view_func=LibraryCirculationAPI.as_view("library_circulation_api"),
        methods=["GET", "POST"],
    )

    app.add_url_rule(
        "/api/admin/library/circulation/<string:member_type>/<int:issue_id>/return",
        view_func=LibraryCirculationReturnAPI.as_view("library_circulation_return_api"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/admin/library/returns/options",
        view_func=LibraryReturnOptionsAPI.as_view("library_return_options_api"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/library/returns/<string:member_type>/<int:issue_id>",
        view_func=LibraryReturnBookAPI.as_view("library_return_book_api"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/admin/library/returns",
        view_func=LibraryReturnedBooksAPI.as_view("library_returned_books_api"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/library/fines",
        view_func=LibraryFinesAPI.as_view("library_fines_api"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/library/fines/<string:member_type>/<int:issue_id>/action",
        view_func=LibraryFineActionAPI.as_view("library_fine_action_api"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/admin/library/transactions",
        view_func=LibraryTransactionsAPI.as_view("library_transactions_api"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/library/fines/<string:member_type>/<int:issue_id>",
        view_func=LibraryFineDetailsAPI.as_view("library_fine_details_api"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/library/reports",
        view_func=LibraryReportsAPI.as_view("library_reports_api"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/library/dashboard",
        view_func=LibraryDashboardAPI.as_view("library_dashboard_api"),
        methods=["GET"],
    )

    # Hostels
    app.add_url_rule(
        "/api/student/<int:student_id>/hostel",
        view_func=StudentHostelDetails.as_view("student_hostel_details"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/student/<int:student_id>/hostel/complaint",
        view_func=CreateHostelComplaint.as_view("student_hostel_complaint"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/student/<int:student_id>/hostel/fees",
        view_func=StudentHostelFeesAPI.as_view("student_hostel_fees"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/student/<int:student_id>/hostel/leave-requests",
        view_func=StudentHostelLeaveRequestAPI.as_view("student_hostel_leave_requests"),
        methods=["GET", "POST"],
    )

    app.add_url_rule(
        "/api/student/<int:student_id>/hostel/leave-requests/<int:leave_id>",
        view_func=StudentHostelLeaveRequestCancelAPI.as_view(
            "student_hostel_leave_request_cancel"
        ),
        methods=["DELETE"],
    )

    app.add_url_rule(
        "/api/student/<int:student_id>/hostel/visitors",
        view_func=StudentHostelVisitorAPI.as_view("student_hostel_visitors"),
        methods=["GET", "POST"],
    )

    app.add_url_rule(
        "/api/student/<int:student_id>/hostel/mess-menu",
        view_func=StudentHostelMessMenuAPI.as_view("student_hostel_mess_menu"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/student/<int:student_id>/hostel/attendance",
        view_func=StudentHostelAttendanceAPI.as_view("student_hostel_attendance"),
        methods=["GET"],
    )

    # ---- Hostel Admin: Hostels ----
    app.add_url_rule(
        "/api/admin/hostel/hostels",
        view_func=HostelListAPI.as_view("hostel_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/hostels/<int:hostel_id>",
        view_func=HostelDetailAPI.as_view("hostel_detail_api"),
        methods=["GET", "PUT", "DELETE", "OPTIONS"],
    )

    # ---- Hostel Admin: Blocks ----
    app.add_url_rule(
        "/api/admin/hostel/blocks",
        view_func=HostelBlockListAPI.as_view("hostel_block_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/blocks/<int:block_id>",
        view_func=HostelBlockDetailAPI.as_view("hostel_block_detail_api"),
        methods=["GET", "PUT", "DELETE", "OPTIONS"],
    )

    # ---- Hostel Admin: Floors ----
    app.add_url_rule(
        "/api/admin/hostel/floors",
        view_func=HostelFloorListAPI.as_view("hostel_floor_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/floors/<int:floor_id>",
        view_func=HostelFloorDetailAPI.as_view("hostel_floor_detail_api"),
        methods=["GET", "PUT", "DELETE", "OPTIONS"],
    )

    # ---- Hostel Admin: Rooms ----
    app.add_url_rule(
        "/api/admin/hostel/rooms",
        view_func=HostelRoomListAPI.as_view("hostel_room_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/rooms/<int:room_id>",
        view_func=HostelRoomDetailAPI.as_view("hostel_room_detail_api"),
        methods=["GET", "PUT", "DELETE", "OPTIONS"],
    )

    # ---- Hostel Admin: Beds ----
    app.add_url_rule(
        "/api/admin/hostel/beds",
        view_func=HostelBedListAPI.as_view("hostel_bed_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/beds/<int:bed_id>",
        view_func=HostelBedDetailAPI.as_view("hostel_bed_detail_api"),
        methods=["GET", "PUT", "DELETE", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/beds/<int:bed_id>/allocate",
        view_func=HostelBedAllocateAPI.as_view("hostel_bed_allocate_api"),
        methods=["POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/beds/<int:bed_id>/vacate",
        view_func=HostelBedVacateAPI.as_view("hostel_bed_vacate_api"),
        methods=["POST", "OPTIONS"],
    )

    # ---- Hostel Admin: Structure overview + allocation helper ----
    app.add_url_rule(
        "/api/admin/hostel/structure",
        view_func=HostelStructureOverviewAPI.as_view("hostel_structure_overview_api"),
        methods=["GET", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/students/unallocated",
        view_func=HostelUnallocatedStudentsAPI.as_view(
            "hostel_unallocated_students_api"
        ),
        methods=["GET", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/students/search",
        view_func=HostelStudentSearchAPI.as_view("hostel_student_search_api"),
        methods=["GET", "OPTIONS"],
    )

    # ---- Hostel Admin: Allocations (Students / Room Allotment sections) ----
    app.add_url_rule(
        "/api/admin/hostel/allocations",
        view_func=HostelAllocationListAPI.as_view("hostel_allocation_list_api"),
        methods=["GET", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/allocations/<int:allocation_id>/checkout",
        view_func=HostelAllocationCheckoutAPI.as_view("hostel_allocation_checkout_api"),
        methods=["POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/allocations/<int:allocation_id>/transfer",
        view_func=HostelAllocationTransferAPI.as_view("hostel_allocation_transfer_api"),
        methods=["POST", "OPTIONS"],
    )

    # ---- Hostel Admin: Staff ----
    app.add_url_rule(
        "/api/admin/hostel/staff",
        view_func=HostelStaffListAPI.as_view("hostel_staff_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/staff/<int:staff_id>",
        view_func=HostelStaffDetailAPI.as_view("hostel_staff_detail_api"),
        methods=["GET", "PUT", "DELETE", "OPTIONS"],
    )

    # ---- Hostel Admin: Visitors ----
    app.add_url_rule(
        "/api/admin/hostel/visitors",
        view_func=HostelVisitorListAPI.as_view("hostel_visitor_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/visitors/<int:visitor_id>",
        view_func=HostelVisitorDetailAPI.as_view("hostel_visitor_detail_api"),
        methods=["GET", "DELETE", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/visitors/<int:visitor_id>/approve",
        view_func=HostelVisitorApproveAPI.as_view("hostel_visitor_approve_api"),
        methods=["POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/visitors/<int:visitor_id>/reject",
        view_func=HostelVisitorRejectAPI.as_view("hostel_visitor_reject_api"),
        methods=["POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/visitors/<int:visitor_id>/checkout",
        view_func=HostelVisitorCheckoutAPI.as_view("hostel_visitor_checkout_api"),
        methods=["POST", "OPTIONS"],
    )

    # ---- Hostel Admin: Attendance ----
    app.add_url_rule(
        "/api/admin/hostel/attendance",
        view_func=HostelAttendanceListAPI.as_view("hostel_attendance_list_api"),
        methods=["GET", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/attendance/mark",
        view_func=HostelAttendanceMarkAPI.as_view("hostel_attendance_mark_api"),
        methods=["POST", "OPTIONS"],
    )

    # ---- Hostel Admin: Check-In / Check-Out (Movements) ----
    app.add_url_rule(
        "/api/admin/hostel/movements",
        view_func=HostelMovementListAPI.as_view("hostel_movement_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/movements/<int:movement_id>/checkin",
        view_func=HostelMovementCheckInAPI.as_view("hostel_movement_checkin_api"),
        methods=["POST", "OPTIONS"],
    )

    # ---- Hostel Admin: Leave Requests ----
    app.add_url_rule(
        "/api/admin/hostel/leave-requests",
        view_func=HostelLeaveRequestListAPI.as_view("hostel_leave_request_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/leave-requests/<int:leave_id>",
        view_func=HostelLeaveRequestDetailAPI.as_view(
            "hostel_leave_request_detail_api"
        ),
        methods=["DELETE", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/leave-requests/<int:leave_id>/approve",
        view_func=HostelLeaveRequestApproveAPI.as_view(
            "hostel_leave_request_approve_api"
        ),
        methods=["POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/leave-requests/<int:leave_id>/reject",
        view_func=HostelLeaveRequestRejectAPI.as_view(
            "hostel_leave_request_reject_api"
        ),
        methods=["POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/leave-requests/<int:leave_id>/return",
        view_func=HostelLeaveRequestReturnAPI.as_view(
            "hostel_leave_request_return_api"
        ),
        methods=["POST", "OPTIONS"],
    )

    # ---- Hostel Admin: Mess Menu ----
    app.add_url_rule(
        "/api/admin/hostel/mess-menu",
        view_func=HostelMessMenuListAPI.as_view("hostel_mess_menu_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/mess-menu/<int:entry_id>",
        view_func=HostelMessMenuDetailAPI.as_view("hostel_mess_menu_detail_api"),
        methods=["DELETE", "OPTIONS"],
    )

    # ---- Hostel Admin: Meal Attendance ----
    app.add_url_rule(
        "/api/admin/hostel/meal-attendance",
        view_func=HostelMealAttendanceListAPI.as_view(
            "hostel_meal_attendance_list_api"
        ),
        methods=["GET", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/meal-attendance/mark",
        view_func=HostelMealAttendanceMarkAPI.as_view(
            "hostel_meal_attendance_mark_api"
        ),
        methods=["POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/meal-attendance/bulk-mark",
        view_func=HostelMealAttendanceBulkMarkAPI.as_view(
            "hostel_meal_attendance_bulk_mark_api"
        ),
        methods=["POST", "OPTIONS"],
    )

    # ---- Hostel Admin: Complaints ----
    app.add_url_rule(
        "/api/admin/hostel/complaints",
        view_func=HostelComplaintListAPI.as_view("hostel_complaint_list_api"),
        methods=["GET", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/complaints/<int:complaint_id>",
        view_func=HostelComplaintUpdateAPI.as_view("hostel_complaint_update_api"),
        methods=["PUT", "DELETE", "OPTIONS"],
    )

    # ---- Hostel Admin: Maintenance ----
    app.add_url_rule(
        "/api/admin/hostel/maintenance",
        view_func=HostelMaintenanceListAPI.as_view("hostel_maintenance_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/maintenance/<int:request_id>",
        view_func=HostelMaintenanceDetailAPI.as_view("hostel_maintenance_detail_api"),
        methods=["PUT", "DELETE", "OPTIONS"],
    )

    # ---- Hostel Admin: Fee Structures (Fee Management) ----
    app.add_url_rule(
        "/api/admin/hostel/fee-structures",
        view_func=HostelFeeStructureListAPI.as_view("hostel_fee_structure_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/fee-structures/<int:structure_id>",
        view_func=HostelFeeStructureDetailAPI.as_view(
            "hostel_fee_structure_detail_api"
        ),
        methods=["PUT", "DELETE", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/fee-structures/generate",
        view_func=HostelFeeGenerateAPI.as_view("hostel_fee_generate_api"),
        methods=["POST", "OPTIONS"],
    )

    # ---- Hostel Admin: Fee Invoices (Fee Management overview / Pending Dues) ----
    app.add_url_rule(
        "/api/admin/hostel/fees",
        view_func=HostelFeeListAPI.as_view("hostel_fee_list_api"),
        methods=["GET", "OPTIONS"],
    )

    app.add_url_rule(
        "/api/admin/hostel/fees/<int:fee_id>",
        view_func=HostelFeeDetailAPI.as_view("hostel_fee_detail_api"),
        methods=["GET", "DELETE", "OPTIONS"],
    )

    # ---- Hostel Admin: Payments ----
    app.add_url_rule(
        "/api/admin/hostel/payments",
        view_func=HostelFeePaymentListAPI.as_view("hostel_fee_payment_list_api"),
        methods=["GET", "POST", "OPTIONS"],
    )

    # ---- Hostel Admin: Activity Logs ----
    app.add_url_rule(
        "/api/admin/hostel/activity-logs",
        view_func=HostelActivityLogListAPI.as_view("hostel_activity_log_list_api"),
        methods=["GET", "OPTIONS"],
    )

    # ---- Hostel Admin: Reports & Analytics ----
    app.add_url_rule(
        "/api/admin/hostel/reports",
        view_func=HostelReportsAPI.as_view("hostel_reports_api"),
        methods=["GET", "OPTIONS"],
    )

    # MY CLASSES
    app.add_url_rule(
        "/api/my-classes/<role>/<int:user_id>",
        view_func=MyClasses.as_view("my_classes"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/teacher/my-classes/<int:teacher_id>",
        view_func=TeacherMyClasses.as_view("teacher_my_classes"),
        methods=["GET"],
    )

    # STUDENT ENROLLMENT
    app.add_url_rule(
        "/api/admin/student/enrollment-options",
        view_func=StudentEnrollmentOptionsAPI.as_view("student_enrollment_options"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/student/enrollment-preview",
        view_func=StudentEnrollmentPreviewAPI.as_view("student_enrollment_preview"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/student/enroll",
        view_func=EnrollStudentAPI.as_view("enroll_student"),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/admin/student/promote",
        view_func=StudentPromotionAPI.as_view("promote_student"),
        methods=["POST"],
    )

    # STUDENT ROSTER (Academic Admin Students section, Accounts Admin
    app.add_url_rule(
        "/api/admin/students",
        view_func=AdminStudentsListAPI.as_view("admin_students_list"),
        methods=["GET"],
    )

    # STAFF DIRECTORY (Accounts Admin Staff section - teachers +
    app.add_url_rule(
        "/api/admin/staff",
        view_func=AdminStaffListAPI.as_view("admin_staff_list"),
        methods=["GET"],
    )

    # ==================== ACCOUNTS: STUDENT FEES ====================
    app.add_url_rule(
        "/api/accounts/students/<int:student_id>/fees",
        view_func=StudentFeeOverviewAPI.as_view("accounts_student_fee_overview"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/accounts/students/<int:student_id>/installments",
        view_func=FeeInstallmentListAPI.as_view("accounts_fee_installments"),
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/accounts/installments/<int:installment_id>",
        view_func=FeeInstallmentDetailAPI.as_view("accounts_fee_installment_detail"),
        methods=["PUT", "DELETE"],
    )
    app.add_url_rule(
        "/api/accounts/students/<int:student_id>/payments",
        view_func=FeePaymentListAPI.as_view("accounts_fee_payments"),
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/accounts/payments/<int:payment_id>",
        view_func=FeePaymentDetailAPI.as_view("accounts_fee_payment_detail"),
        methods=["GET", "DELETE"],
    )
    app.add_url_rule(
        "/api/accounts/fees/summary",
        view_func=FeeDashboardSummaryAPI.as_view("accounts_fee_summary"),
        methods=["GET"],
    )

    # ==================== ACCOUNTS: STAFF PAYROLL ====================
    app.add_url_rule(
        "/api/accounts/staff/<string:record_type>/<int:record_id>/salary",
        view_func=StaffSalaryOverviewAPI.as_view("accounts_staff_salary_overview"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/accounts/staff/<string:record_type>/<int:record_id>/salary-structure",
        view_func=SalaryStructureAPI.as_view("accounts_salary_structure"),
        methods=["GET", "PUT"],
    )
    app.add_url_rule(
        "/api/accounts/staff/<string:record_type>/<int:record_id>/payslips",
        view_func=PayslipListAPI.as_view("accounts_payslips"),
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/accounts/payslips/<int:payslip_id>",
        view_func=PayslipDetailAPI.as_view("accounts_payslip_detail"),
        methods=["GET", "PUT"],
    )
    app.add_url_rule(
        "/api/accounts/payroll/summary",
        view_func=PayrollSummaryAPI.as_view("accounts_payroll_summary"),
        methods=["GET"],
    )

    # ==================== ACCOUNTS: GENERAL LEDGER ====================
    app.add_url_rule(
        "/api/accounts/transactions",
        view_func=AccountsTransactionListAPI.as_view("accounts_transactions"),
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/accounts/transactions/<int:transaction_id>",
        view_func=AccountsTransactionDetailAPI.as_view("accounts_transaction_detail"),
        methods=["GET", "PUT", "DELETE"],
    )

    # ==================== ACCOUNTS: FEE STRUCTURE TEMPLATES ====================
    app.add_url_rule(
        "/api/accounts/fee-structures",
        view_func=FeeStructureListAPI.as_view("accounts_fee_structures"),
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/accounts/fee-structures/<int:structure_id>",
        view_func=FeeStructureDetailAPI.as_view("accounts_fee_structure_detail"),
        methods=["PUT", "DELETE"],
    )
    app.add_url_rule(
        "/api/accounts/fee-structures/<int:structure_id>/apply",
        view_func=FeeStructureApplyAPI.as_view("accounts_fee_structure_apply"),
        methods=["POST"],
    )
    app.add_url_rule(
        "/api/accounts/fee-structures/preview",
        view_func=FeeStructurePreviewAPI.as_view("accounts_fee_structure_preview"),
        methods=["POST"],
    )
    app.add_url_rule(
        "/api/accounts/fee-targets",
        view_func=FeeTargetsAPI.as_view("accounts_fee_targets"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/accounts/fee-targets/students",
        view_func=FeeTargetStudentsAPI.as_view("accounts_fee_target_students"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/accounts/students/<int:student_id>/school-fees",
        view_func=StudentSchoolFeesAPI.as_view("student_school_fees"),
        methods=["GET"],
    )

    # ==================== ACCOUNTS: PENDING FEES ====================
    app.add_url_rule(
        "/api/accounts/fees/pending",
        view_func=PendingFeesListAPI.as_view("accounts_pending_fees"),
        methods=["GET"],
    )

    # ==================== ACCOUNTS: BATCH OPTIONS ====================
    app.add_url_rule(
        "/api/accounts/batches",
        view_func=AccountsBatchOptionsAPI.as_view("accounts_batch_options"),
        methods=["GET"],
    )

    # ==================== ACCOUNTS: FEE REPORTS ====================
    app.add_url_rule(
        "/api/accounts/fees/reports",
        view_func=FeeReportsAPI.as_view("accounts_fee_reports"),
        methods=["GET"],
    )

    # ==================== ACCOUNTS: EXPENSE CATEGORIES ====================
    app.add_url_rule(
        "/api/accounts/expense-categories",
        view_func=ExpenseCategoryListAPI.as_view("accounts_expense_categories"),
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/accounts/expense-categories/<int:category_id>",
        view_func=ExpenseCategoryDetailAPI.as_view("accounts_expense_category_detail"),
        methods=["PUT", "DELETE"],
    )

    # ==================== ACCOUNTS: SALARY MANAGEMENT ====================
    app.add_url_rule(
        "/api/accounts/payroll/staff",
        view_func=PayrollStaffListAPI.as_view("accounts_payroll_staff_list"),
        methods=["GET"],
    )

    # ==================== ACCOUNTS: PAYSLIPS (ROSTER-WIDE) ====================
    app.add_url_rule(
        "/api/accounts/payslips",
        view_func=PayslipsAllListAPI.as_view("accounts_payslips_all"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/accounts/payroll/run",
        view_func=RunPayrollAPI.as_view("accounts_payroll_run"),
        methods=["POST"],
    )

    # ==================== ACCOUNTS: BANK ACCOUNTS ====================
    app.add_url_rule(
        "/api/accounts/bank-accounts",
        view_func=BankAccountListAPI.as_view("accounts_bank_accounts"),
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/accounts/bank-accounts/<int:account_id>",
        view_func=BankAccountDetailAPI.as_view("accounts_bank_account_detail"),
        methods=["PUT", "DELETE"],
    )

    # ==================== ACCOUNTS: FINANCIAL REPORTS ====================
    app.add_url_rule(
        "/api/accounts/financial-overview",
        view_func=FinancialOverviewAPI.as_view("accounts_financial_overview"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/accounts/profit-loss",
        view_func=ProfitLossAPI.as_view("accounts_profit_loss"),
        methods=["GET"],
    )
    app.add_url_rule(
        "/api/accounts/fees/send-reminders",
        view_func=SendFeeRemindersAPI.as_view("accounts_send_fee_reminders"),
        methods=["POST"],
    )

    # ==================== ACCOUNTS: ACTIVITY LOGS (Super Admin only) ====================
    app.add_url_rule(
        "/api/accounts/activity-logs",
        view_func=AccountsActivityLogsAPI.as_view("accounts_activity_logs"),
        methods=["GET"],
    )

    # ADMIN TEACHER MANAGEMENT
    app.add_url_rule(
        "/api/admin/teachers/options",
        view_func=AdminTeacherOptionsAPI.as_view("admin_teacher_options"),
        methods=["GET"],
    )

    app.add_url_rule(
        "/api/admin/teachers",
        view_func=AdminTeachersAPI.as_view("admin_teachers"),
        methods=["GET", "POST"],
    )

    app.add_url_rule(
        "/api/admin/teachers/<int:teacher_id>",
        view_func=AdminTeacherDetailAPI.as_view("admin_teacher_detail"),
        methods=["GET", "PUT", "DELETE"],
    )

    app.add_url_rule(
        "/api/admin/teachers/<int:teacher_id>/assignments",
        view_func=AdminTeacherAssignmentsAPI.as_view("admin_teacher_assignments"),
        methods=["PUT"],
    )

    app.add_url_rule(
        "/api/admin/teachers/<int:teacher_id>/password",
        view_func=AdminTeacherPasswordAPI.as_view("admin_teacher_password"),
        methods=["PUT"],
    )

    app.add_url_rule(
        "/api/admin/teachers/<int:teacher_id>/status",
        view_func=AdminTeacherStatusAPI.as_view("admin_teacher_status"),
        methods=["PUT"],
    )

    # SUBJECT MANAGEMENT
    app.add_url_rule(
        "/api/admin/subjects",
        view_func=AdminSubjectsAPI.as_view("admin_subjects"),
        methods=["GET", "POST"],
    )

    app.add_url_rule(
        "/api/admin/subjects/<int:subject_id>",
        view_func=AdminSubjectDetailAPI.as_view("admin_subject_detail"),
        methods=["GET", "PUT", "DELETE"],
    )

    # FILE SERVING
    BASE_DIR = os.path.abspath(os.path.dirname(__file__))
    SUBMITTED_FOLDER = UPLOAD_BASE
    TEACHER_ASSIGNMENT_FOLDER = ASSIGNMENT_BASE

    def _school_folder(root):
        # Only the folder of the school the request belongs to. Other schools are unreachable.
        sid = g.get("tenant_school_id")
        return os.path.join(root, str(int(sid))) if sid else None

    def _safe_send(base_folder, filename):
        # Resolve filename under base_folder and refuse to serve anything
        base_abs = os.path.abspath(base_folder)
        full_path = os.path.abspath(os.path.join(base_abs, filename))

        if os.path.commonpath([base_abs, full_path]) != base_abs:
            return None

        if not os.path.isfile(full_path):
            return None

        return full_path

    # STUDENT SUBMITTED FILES
    @app.route("/Submitted_Assignments/<path:filename>")
    @login_required
    def submitted_files(filename):

        try:
            folder = _school_folder(SUBMITTED_FOLDER)
            full_path = _safe_send(folder, filename) if folder else None

            if full_path is None:
                return jsonify({"error": "File not found"}), 404

            directory = os.path.dirname(full_path)
            actual_filename = os.path.basename(full_path)
            response = send_from_directory(
                directory, actual_filename, as_attachment=not actual_filename.lower().endswith(".pdf")
            )

            return response

        except Exception:
            app.logger.exception("Failed to serve submitted assignment file")
            return jsonify({"error": "Unable to serve file"}), 500

    # TEACHER ASSIGNMENT FILES
    @app.route("/Assignment_Files/<path:filename>")
    @login_required
    def assignment_files(filename):

        try:
            folder = _school_folder(TEACHER_ASSIGNMENT_FOLDER)
            full_path = _safe_send(folder, filename) if folder else None

            if full_path is None:
                return jsonify({"error": "File not found"}), 404

            directory = os.path.dirname(full_path)
            actual_filename = os.path.basename(full_path)
            response = send_from_directory(
                directory, actual_filename, as_attachment=not actual_filename.lower().endswith(".pdf")
            )

            return response

        except Exception:
            app.logger.exception("Failed to serve assignment file")
            return jsonify({"error": "Unable to serve file"}), 500

    # ERROR HANDLERS: every failure becomes JSON with a request id (utils/errors.py)
    register_error_handlers(app)

    # RBAC defaults are seeded into each school's database when it is
    # provisioned (utils/tenant_routing.py). Nothing to seed on the platform DB.
    return app


# RUN
app = create_app()

if __name__ == "__main__":
    is_dev = os.getenv("FLASK_ENV", "development") == "development"

    with app.app_context():
        if is_dev:
            # Dev convenience only: create the platform tables. School databases
            # are created by the Developer console when a school is added.
            from utils.database import platform_tables
            db.metadata.create_all(bind=db.engine, tables=platform_tables(db.metadata))
            from utils.db_connections import ensure_connection_columns
            ensure_connection_columns(db.engine)
            from utils.database import ensure_platform
            ensure_platform(db.engine)
        from utils.developer_admin import ensure_owner_exists
        ensure_owner_exists()

    # debug=True enables the Werkzeug interactive debugger, which allows
    app.run(host="0.0.0.0", port=5000, debug=is_dev)
