/** Shared API resource types (mirrors backend serializers). */

export type Role = "admin" | "instructor" | "student";
export type AttendanceStatus = "present" | "late" | "absent" | "excused";

export interface User {
  id: string;
  username: string;
  email: string;
  role: Role;
  is_active: boolean;
  date_joined?: string;
  created_at?: string;
  updated_at?: string;
  student_code?: string | null;
}

export interface StudentProfile {
  id: string;
  user: string;
  username: string;
  email: string;
  account_active: boolean;
  student_code: string;
  first_name: string;
  last_name: string;
  program: string | null;
  program_name: string | null;
  academic_year_level: number;
  class_group: string | null;
  class_group_name: string | null;
  status: "studying" | "graduated" | "withdrawn" | "leave_of_absence";
  created_at?: string;
  updated_at?: string;
}

export type StudentListItem = StudentProfile;

export interface InstructorProfile {
  id: string;
  user: string;
  username: string;
  email: string;
  employee_code: string;
  first_name: string;
  last_name: string;
  department: string;
  status: "active" | "suspended" | "inactive";
  created_at?: string;
  updated_at?: string;
}

export interface Program {
  id: string;
  program_code: string;
  program_name: string;
  degree_level: "bachelor" | "master" | "doctoral" | "higher_diploma";
  is_active: boolean;
}

export interface ClassGroup {
  id: string;
  group_code: string;
  group_name: string;
  program: string;
  program_name: string;
  academic_year_level: number;
}

export interface AcademicTerm {
  id: string;
  academic_year: number;
  semester: "1" | "2" | "3";
  semester_display: string;
  start_date: string;
  end_date: string;
  is_active: boolean;
  is_current: boolean;
}

export interface Course {
  id: string;
  course_code: string;
  course_name: string;
  credits: string;
  description: string;
  is_active: boolean;
}

export interface CourseOffering {
  id: string;
  course: string;
  course_code: string;
  course_name: string;
  academic_term: string;
  term_label: string;
  instructor: string | null;
  instructor_name: string | null;
  /** รายการ pk ของอาจารย์ผู้รับผิดชอบทั้งหมด (เลือกได้หลายคน) */
  instructors: string[];
  instructor_ids?: string[];
  instructor_names?: string[];
  class_group: string | null;
  status: "open" | "in_progress" | "completed" | "cancelled";
  enrollment_count: number;
}

export interface Enrollment {
  id: string;
  student: string;
  student_code: string;
  student_name: string;
  course_offering: string;
  course_code: string;
  course_name: string;
  enrollment_status: "enrolled" | "dropped" | "completed";
  enrolled_at: string;
  attendance_record_count: number;
}

/** One row of a batch withdraw/delete response. */
export interface EnrollmentBatchRow {
  id: string;
  student_code: string;
  course_code: string;
  ok: boolean;
  skipped: boolean;
  code: string;
  message: string;
}

/** Result of `POST /enrollments/batch-withdraw/` or `batch-delete/`. */
export interface EnrollmentBatchResult {
  requested: number;
  succeeded: number;
  skipped: number;
  failed: number;
  results: EnrollmentBatchRow[];
}

/** One row of a student year-level promotion response. */
export interface StudentPromotionRow {
  id: string;
  student_code: string;
  student_name: string;
  from_year: number | null;
  to_year: number | null;
  ok: boolean;
  skipped: boolean;
  code: string;
  message: string;
}

/** Result of `POST /students/promote-group/` or `promote-selected/`. */
export interface StudentPromotionResult {
  mode: "group" | "selected";
  scope: Record<string, unknown>;
  dry_run: boolean;
  requested: number;
  succeeded: number;
  skipped: number;
  failed: number;
  results: StudentPromotionRow[];
}

export interface ClassSchedule {
  id: string;
  course_offering: string;
  course_code: string;
  course_name: string;
  term_label: string;
  weekday: number;
  weekday_display: string;
  start_time: string;
  end_time: string;
  classroom: string;
  status: "planned" | "active" | "cancelled";
}

export interface AttendanceSession {
  id: string;
  course_offering: string;
  course_code: string;
  course_name: string;
  term_label: string;
  class_schedule: string | null;
  instructor: string;
  instructor_name: string | null;
  session_date: string;
  check_in_start: string;
  check_in_end: string;
  check_in_effective_end: string | null;
  late_threshold_minutes: number;
  status: "scheduled" | "open" | "paused" | "closed" | "cancelled";
  status_display: string;
  enrolled_count: number;
  checked_in_count: number;
  created_at?: string;
  updated_at?: string;
  closed_at?: string | null;
}

export interface QRTokenInfo {
  id: string;
  expires_at: string;
  expires_in_seconds: number;
  issued_at: string;
  use_count: number;
  qr: string; // raw token — shown once per issue
}

export interface RosterRow {
  id: string;
  student_code: string;
  student_name: string;
  checked_in_status: AttendanceStatus | null;
  checked_in_at: string | null;
  record_id: string | null;
  /** Display-only leave projection — never changes checked_in_status. */
  leave_status: LeaveRequestStatus | null;
  leave_status_display: string | null;
  leave_type: LeaveType | null;
  leave_type_display: string | null;
  leave_request_id: string | null;
  leave_course_id: string | null;
  leave_request_count: number | null;
}

// ---- Student leave (Phase 1) ----
export type LeaveType = "sick" | "personal" | "other";
export type LeaveAttachmentType = "medical_certificate" | "other";

export interface LeaveAttachment {
  id: string;
  attachment_type: LeaveAttachmentType;
  attachment_type_display: string;
  original_name: string;
  content_type: string;
  size: number;
  uploaded_by: string | null;
  uploaded_by_name: string | null;
  /** Authenticated download path (never a public media URL). */
  download_url: string;
  created_at: string;
}

export interface LeavePolicy {
  personal_advance_days: number;
  sick_normal_grace_days: number;
  sick_late_grace_days: number;
  medical_certificate_min_days: number;
  max_attachment_bytes: number;
  max_attachment_count: number;
  allowed_attachment_extensions: string[];
  allowed_attachment_content_types: string[];
  server_date: string;
}
export type LeaveRequestStatus =
  | "draft"
  | "submitted"
  | "pending_advisor_review"
  | "pending_program_head_review"
  | "pending_final_approval"
  | "approved"
  | "rejected"
  | "returned"
  | "cancelled";
export type LeaveCourseReviewStatus =
  | "pending"
  | "reviewed"
  | "acknowledged"
  | "rejected";

export interface LeaveCourseSchedule {
  weekday: number;
  weekday_display: string;
  start_time: string;
  end_time: string;
  classroom: string;
}

export interface LeaveCourseReview {
  id: string;
  review_status: Exclude<LeaveCourseReviewStatus, "pending">;
  review_status_display: string;
  comment: string;
  reviewer: string;
  reviewer_username: string;
  reviewer_name: string;
  created_at: string;
}

export interface LeaveCourse {
  id: string;
  course_offering: string;
  course_code: string;
  course_name: string;
  term_label: string;
  class_group_name: string | null;
  schedules: LeaveCourseSchedule[];
  affected_start_date: string;
  affected_end_date: string;
  affected_start_time: string | null;
  affected_end_time: string | null;
  review_status: LeaveCourseReviewStatus;
  review_status_display: string;
  reviewed_by: string | null;
  reviewed_by_name: string | null;
  reviewed_at: string | null;
  reviews: LeaveCourseReview[];
  created_at: string;
  updated_at: string;
}

// ---- Approval workflow (Phase 2) ----
export type LeaveWorkflowRoleType = "advisor" | "program_head" | "final_approver";
export type LeaveWorkflowStepStatus = "pending" | "completed" | "skipped";
export type LeaveWorkflowAction =
  | "cancel"
  | "resubmit"
  | "advisor_opinion"
  | "program_head_opinion"
  | "final_decision"
  | "return"
  | "admin_override";

export interface LeaveWorkflowStep {
  id: string;
  step_order: number;
  role_type: LeaveWorkflowRoleType;
  role_type_display: string;
  assignee: string | null;
  assignee_name: string | null;
  assignee_username: string | null;
  status: LeaveWorkflowStepStatus;
  status_display: string;
  acted_by: string | null;
  acted_by_name: string | null;
  acted_at: string | null;
  comment: string;
  created_at: string;
}

export interface LeaveWorkflowHistoryEntry {
  id: string;
  step_order: number | null;
  role_type: string;
  role_type_display: string;
  action: string;
  action_display: string;
  from_status: string;
  to_status: string;
  actor: string | null;
  actor_name: string | null;
  comment: string;
  created_at: string;
}

export interface LeaveRoleAssignment {
  id: string;
  user: string;
  user_username: string;
  user_name: string;
  role_type: LeaveWorkflowRoleType;
  role_type_display: string;
  program: string | null;
  program_name: string | null;
  class_group: string | null;
  class_group_name: string | null;
  academic_term: string | null;
  term_label: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface LeaveWorkflowConfig {
  id: string;
  name: string;
  program: string | null;
  program_name: string | null;
  class_group: string | null;
  class_group_name: string | null;
  academic_term: string | null;
  term_label: string;
  steps: LeaveWorkflowRoleType[];
  steps_display: string;
  step_count: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface LeaveHistoryRow {
  leave_type: "sick" | "personal";
  label: string;
  previous_days: number;
  current_days: number;
}

export interface LeaveRequest {
  id: string;
  student: string;
  student_code: string;
  student_name: string;
  student_program_name: string | null;
  student_class_group_name: string | null;
  student_year_level: number;
  leave_type: LeaveType;
  leave_type_display: string;
  start_date: string;
  end_date: string;
  start_time: string | null;
  end_time: string | null;
  total_days: number;
  reason: string;
  late_submission_reason: string;
  contact_phone: string;
  line_id: string;
  address_during_leave: string;
  guardian_acknowledged: boolean;
  guardian_phone: string;
  guardian_address: string;
  status: LeaveRequestStatus;
  status_display: string;
  submitted_at: string | null;
  cancelled_at: string | null;
  attachments: LeaveAttachment[];
  requires_medical_certificate: boolean;
  medical_certificate_attached: boolean;
  submission_deadline: string | null;
  submission_grace_deadline: string | null;
  course_count: number;
  courses: LeaveCourse[];
  is_editable: boolean;
  is_cancellable: boolean;
  workflow_steps: LeaveWorkflowStep[];
  workflow_history: LeaveWorkflowHistoryEntry[];
  current_step: LeaveWorkflowStep | null;
  available_actions: LeaveWorkflowAction[];
  leave_history: LeaveHistoryRow[];
  created_at: string;
  updated_at: string;
}

export interface AvailableLeaveCourse {
  id: string;
  course_code: string;
  course_name: string;
  term_label: string;
  class_group_name: string | null;
  schedules: LeaveCourseSchedule[];
  has_class_in_period: boolean;
  affected_count: number;
  affected_dates: string[];
  affected_classes: (LeaveCourseSchedule & { date: string })[];
}

export interface LeaveCourseInboxItem {
  id: string;
  leave_request_id: string;
  request_status: LeaveRequestStatus;
  request_status_display: string;
  student_code: string;
  student_name: string;
  leave_type: LeaveType;
  leave_type_display: string;
  start_date: string;
  end_date: string;
  start_time: string | null;
  end_time: string | null;
  reason: string;
  late_submission_reason: string;
  submitted_at: string | null;
  attachments: LeaveAttachment[];
  requires_medical_certificate: boolean;
  medical_certificate_attached: boolean;
  course_offering: string;
  course_code: string;
  course_name: string;
  term_label: string;
  class_group_name: string | null;
  affected_start_date: string;
  affected_end_date: string;
  affected_start_time: string | null;
  affected_end_time: string | null;
  review_status: LeaveCourseReviewStatus;
  review_status_display: string;
  reviewed_by: string | null;
  reviewed_at: string | null;
  reviews: LeaveCourseReview[];
  is_reviewable: boolean;
  leave_history: LeaveHistoryRow[];
}

// ---- Printable leave document (Phase 3) ----
export interface LeavePrintCourse {
  id: string;
  course_code: string;
  course_name: string;
  term_label: string;
  class_group_name: string | null;
  instructor_names: string[];
  schedules: LeaveCourseSchedule[];
  affected_start_date: string;
  affected_end_date: string;
  affected_start_time: string | null;
  affected_end_time: string | null;
  review_status: LeaveCourseReviewStatus;
  review_status_display: string;
  reviewed_at: string | null;
  reviews: LeaveCourseReview[];
}

export interface LeavePrintDocument {
  id: string;
  student_code: string;
  student_name: string;
  student_program_name: string | null;
  student_class_group_name: string | null;
  student_year_level: number;
  leave_type: LeaveType;
  leave_type_display: string;
  start_date: string;
  end_date: string;
  start_time: string | null;
  end_time: string | null;
  total_days: number;
  reason: string;
  late_submission_reason: string;
  contact_phone: string;
  line_id: string;
  address_during_leave: string;
  guardian_acknowledged: boolean;
  guardian_phone: string;
  guardian_address: string;
  status: LeaveRequestStatus;
  status_display: string;
  submitted_at: string | null;
  cancelled_at: string | null;
  created_at: string;
  scope: "full" | "course";
  generated_at: string;
  attachments: LeaveAttachment[];
  requires_medical_certificate: boolean;
  medical_certificate_attached: boolean;
  courses: LeavePrintCourse[];
  workflow_steps: LeaveWorkflowStep[];
  workflow_history: LeaveWorkflowHistoryEntry[];
  leave_history: LeaveHistoryRow[];
}

export interface AttendanceRecord {
  id: string;
  attendance_session: string;
  session_date: string;
  course_code: string;
  student: string;
  student_code: string;
  student_name: string;
  status: AttendanceStatus;
  status_display: string;
  checked_in_at: string;
  check_in_method: "qr" | "manual";
  method_display: string;
  /** Device-location evidence from the scan (fail-open, may be null) */
  latitude: number | null;
  longitude: number | null;
  location_accuracy_m: number | null;
  location_status: "" | "granted" | "denied" | "unavailable" | "unsupported";
  /** Staff-facing only — always null for students on their own history */
  client_ip: string | null;
  edited_by_username: string | null;
  edit_reason: string | null;
}

export interface AuditLog {
  id: string;
  actor: string | null;
  actor_username: string;
  action: string;
  resource_type: string;
  resource_id: string;
  metadata: Record<string, unknown> | null;
  ip_address: string | null;
  user_agent: string;
  created_at: string;
}

export interface AdminDashboardData {
  users_total: number;
  users_active: number;
  students_total: number;
  instructors_total: number;
  programs_total: number;
  courses_total: number;
  courses_active: number;
  offerings_total: number;
  sessions_total: number;
  sessions_open: number;
  sessions_today: number;
  records_today: number;
  records_this_week: number;
  daily_trend: { date: string; count: number }[];
  status_breakdown: Partial<Record<AttendanceStatus, number>>;
  program_students: { program: string | null; students: number }[];
  high_absence_courses: {
    course_code: string;
    course_name: string;
    total_records: number;
    absent_count: number;
    absence_rate: number;
  }[];
  overall_attendance_rate: number;
  attendance_totals: {
    present: number;
    late: number;
    absent: number;
    excused: number;
    sessions: number;
    records: number;
    attendance_rate: number;
  };
  leave_totals: LeaveSummaryData["totals"];
  monthly_trend: ReportSummaryRow[];
  program_year_comparison: ReportSummaryRow[];
}

export interface InstructorDashboardData {
  offerings: {
    id: string;
    course_code: string;
    course_name: string;
    term: string;
    enrolled: number;
    status: string;
  }[];
  sessions_today: number;
  open_session_id: string | null;
  total_records: number;
  total_absent: number;
  sessions_closed: number;
  attendance_rate: number;
  status_breakdown: Partial<Record<AttendanceStatus, number>>;
}

export interface StudentDashboardData {
  current_term: string | null;
  profile:
    | {
        student_code: string;
        first_name: string;
        last_name: string;
        email: string;
        username: string;
        program_name: string | null;
        class_group_name: string | null;
        academic_year_level: number;
        status: string;
        status_display: string;
      }
    | null;
  courses: { id: string; course_code: string; course_name: string; term: string }[];
  schedules: {
    id: string;
    course_code: string;
    course_name: string;
    weekday: number;
    weekday_display: string;
    start_time: string;
    end_time: string;
    classroom: string;
    status: string;
  }[];
  statistics: Record<AttendanceStatus, number>;
  attendance_rate: number;
  sessions_counted: number;
  recent_records: {
    course_code: string;
    session_date: string;
    status: AttendanceStatus;
    checked_in_at: string;
  }[];
}

export interface CheckInResult {
  attendance_session: string;
  course_code: string;
  course_name: string;
  session_date: string;
  status: AttendanceStatus;
  checked_in_at: string;
}

export interface ReportRow {
  student_id: string;
  student_code: string;
  student_name: string;
  program_name: string | null;
  class_group_name: string | null;
  academic_year_level: number | null;
  present: number;
  late: number;
  absent: number;
  excused: number;
  eligible_sessions: number;
  attendance_rate: number;
}

export interface AttendanceReportData {
  rows: ReportRow[];
  total_closed_sessions: number;
  formula: string;
  note: string;
}

export type ReportDimension =
  | "course"
  | "class_group"
  | "program"
  | "month"
  | "term"
  | "academic_year";

export type ReportGranularity = "month" | "term" | "academic_year";

export interface ReportSummaryRow {
  key: string;
  label: string;
  sublabel?: string;
  present: number;
  late: number;
  absent: number;
  excused: number;
  sessions: number;
  students: number;
  attendance_rate: number;
  absence_rate: number;
  late_rate: number;
  enrolled?: number;
  course_code?: string;
  course_name?: string;
  academic_year?: number | null;
  semester?: string | null;
  class_group_name?: string | null;
  period?: string;
  session_date?: string;
}

export interface ReportSummaryData {
  dimension: ReportDimension;
  rows: ReportSummaryRow[];
  formula: string;
  note: string;
}

export interface ReportTrendData {
  granularity: ReportGranularity;
  rows: ReportSummaryRow[];
  formula: string;
  note: string;
}

export interface LeaveSummaryData {
  totals: {
    sick_days: number;
    personal_days: number;
    other_days: number;
    total_days: number;
    approved_requests: number;
    pending_requests: number;
    submitted_requests: number;
    rejected_requests: number;
  };
  by_month: {
    month: string;
    sick_days: number;
    personal_days: number;
    other_days: number;
    total_days: number;
  }[];
  by_program: {
    program: string;
    sick_days: number;
    personal_days: number;
    other_days: number;
    total_days: number;
  }[];
  note: string;
}

export interface StudentLeaveHistoryRow {
  id: string;
  leave_type: string;
  leave_type_display: string;
  start_date: string;
  end_date: string;
  days: number;
  status: string;
  status_display: string;
  reason: string;
  submitted_at: string | null;
}

export interface StudentReportDetail {
  student: {
    id: string;
    student_code: string;
    first_name: string;
    last_name: string;
    full_name: string;
    program_name: string | null;
    class_group_name: string | null;
    academic_year_level: number | null;
    status: string;
    status_display: string;
  };
  totals: {
    present: number;
    late: number;
    absent: number;
    excused: number;
    sessions: number;
    records: number;
    attendance_rate: number;
  };
  courses: ReportSummaryRow[];
  monthly: ReportSummaryRow[];
  leaves: StudentLeaveHistoryRow[];
  leave_totals: LeaveSummaryData["totals"];
  recent_records: {
    id: string;
    course_code: string;
    course_name: string;
    session_date: string;
    status: AttendanceStatus;
    status_display: string;
    checked_in_at: string | null;
  }[];
  formula: string;
  note: string;
}

export interface OfferingReportDetail {
  offering: {
    id: string;
    course_code: string;
    course_name: string;
    academic_year: number;
    semester: string;
    class_group_name: string | null;
    status: string;
    instructors: string[];
    enrolled: number;
  };
  totals: {
    present: number;
    late: number;
    absent: number;
    excused: number;
    sessions: number;
    records: number;
    attendance_rate: number;
  };
  sessions: ReportSummaryRow[];
  students: ReportRow[];
  formula: string;
  note: string;
}

export type ReportComparisonMode = "month" | "term" | "year";

export interface ReportComparisonRow extends ReportSummaryRow {
  change_rate: number | null;
  change_absence_rate: number | null;
  change_late_rate: number | null;
}

export interface ReportComparisonData {
  mode: ReportComparisonMode;
  rows: ReportComparisonRow[];
  formula: string;
  note: string;
}


// ---- Reporting Phase 4: risk, interventions & role dashboards ----
export type RiskLevel = "normal" | "monitoring" | "at_risk" | "high_risk";
export type RiskLevelFilter = "all" | RiskLevel;

export interface RiskReason {
  code: string;
  label: string;
  value: number;
}

export interface RiskIndicators {
  consecutive_absences: number;
  frequent_absences: number;
  course_absences: number;
  low_rate_courses: number;
  decline_points: number;
  late_count: number;
}

export interface RiskCounts {
  present: number;
  late: number;
  absent: number;
  excused: number;
  approved_leave: number;
  pending_leave: number;
  sessions: number;
}

export interface RiskLevelCounts {
  normal: number;
  monitoring: number;
  at_risk: number;
  high_risk: number;
}

export interface RiskThresholds {
  normal_threshold: number;
  monitoring_threshold: number;
  at_risk_threshold: number;
  consecutive_absence_threshold: number;
  frequent_absence_days: number;
  frequent_absence_threshold: number;
  course_absence_threshold: number;
  late_threshold: number;
  decline_threshold_points: number;
}

export interface RiskCourseRow {
  course_offering_id: string;
  course_code: string;
  course_name: string;
  present: number;
  late: number;
  absent: number;
  excused: number;
  approved_leave: number;
  pending_leave: number;
  sessions: number;
  attendance_rate: number;
}

export interface RiskMonthlyRow {
  period: string;
  present: number;
  late: number;
  absent: number;
  excused: number;
  approved_leave: number;
  pending_leave: number;
  sessions: number;
  attendance_rate: number;
}

export interface RiskRow {
  student_id: string;
  student_code: string;
  student_name: string;
  program_id: string | null;
  program_name: string | null;
  class_group_id: string | null;
  class_group_name: string | null;
  academic_year_level: number | null;
  counts: RiskCounts;
  attendance_rate: number;
  risk_level: RiskLevel;
  risk_level_display: string;
  reasons: RiskReason[];
  indicators: RiskIndicators;
  courses: RiskCourseRow[];
  monthly: RiskMonthlyRow[];
  rule: RiskThresholds;
  formula: string;
  note: string;
}

export interface RiskListData {
  rows: RiskRow[];
  counts: RiskLevelCounts;
  risk_level_filter: RiskLevelFilter;
  formula: string;
  note: string;
}

export interface RiskRule extends RiskThresholds {
  id: string;
  name: string;
  program: string | null;
  program_name: string | null;
  class_group: string | null;
  class_group_name: string | null;
  academic_term: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface RiskRuleListData {
  rules: RiskRule[];
  defaults: RiskThresholds;
  note: string;
}

export type InterventionStatus =
  | "identified"
  | "assigned"
  | "contacting"
  | "counseling_scheduled"
  | "under_follow_up"
  | "resolved"
  | "escalated";

export interface InterventionRow {
  id: string;
  student_id: string;
  student_code: string;
  student_name: string;
  risk_level: RiskLevel;
  risk_level_display: string;
  risk_reasons: RiskReason[];
  status: InterventionStatus;
  status_display: string;
  assigned_advisor_id: string | null;
  assigned_advisor_name: string | null;
  follow_up_date: string | null;
  intervention_actions: { action?: string; result?: string; [key: string]: unknown }[];
  follow_up_result: string;
  counseling_notes?: string;
  created_by: string | null;
  updated_by: string | null;
  created_at: string;
  updated_at: string;
}

export interface InterventionListData {
  rows: InterventionRow[];
}

export interface InterventionHistoryRow {
  id: string;
  status: InterventionStatus;
  status_display: string;
  note: string;
  snapshot: Record<string, unknown>;
  changed_by: string | null;
  created_at: string;
}

export interface InterventionOverview {
  total: number;
  open: number;
  resolved: number;
  escalated: number;
  status_counts: Record<string, number>;
  recent: InterventionRow[];
}

export interface DashboardAssignment {
  id: string;
  role_type: "advisor" | "program_head" | "final_approver";
  role_type_display: string;
  program_id: string | null;
  program_name: string | null;
  class_group_id: string | null;
  class_group_name: string | null;
  academic_term_id: string | null;
  term_label: string;
}

export interface DashboardViewer {
  role: Role;
  role_label: string;
  is_advisor: boolean;
  is_program_head: boolean;
  is_final_approver: boolean;
  institution_wide: boolean;
  can_configure_rules: boolean;
  assignments: DashboardAssignment[];
}

export interface RoleDashboardData {
  viewer: DashboardViewer;
  scope: {
    students: number;
    programs: string[];
    class_groups: string[];
  };
  attendance: {
    present: number;
    late: number;
    absent: number;
    excused: number;
    sessions: number;
    records: number;
    attendance_rate: number;
  };
  leaves: LeaveSummaryData["totals"];
  risk: {
    counts: RiskLevelCounts;
    total_students: number;
    attention_total: number;
    indicator_totals: {
      students_with_reasons: number;
      frequent_absence_students: number;
      consecutive_absence_students: number;
      pending_leave_students: number;
      declining_students: number;
    };
    attention: RiskRow[];
    formula: string;
    note: string;
  };
  interventions: InterventionOverview;
  by_program: ReportSummaryRow[];
  by_class_group: ReportSummaryRow[];
  by_class_year: ReportSummaryRow[];
  by_course: ReportSummaryRow[];
  monthly_trend: ReportSummaryRow[];
  term_trend: ReportSummaryRow[];
  generated_at: string;
  note: string;
  institution?: {
    students_total: number;
    instructors_total: number;
    programs_total: number;
    courses_total: number;
    offerings_total: number;
    sessions_total: number;
  };
}
