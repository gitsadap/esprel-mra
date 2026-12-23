-- ดัชนีสำหรับหน้าที่เปิดบ่อย (ภาพรวม, ห้องปฏิบัติการของฉัน, จัดทีม, ไฟล์แนบใบสมัคร)
CREATE INDEX IF NOT EXISTS ix_app_files_app ON app_files(application_id);
CREATE INDEX IF NOT EXISTS ix_applications_year ON applications(year_be, status);
CREATE INDEX IF NOT EXISTS ix_reports_audit ON reports(audit_id);
CREATE INDEX IF NOT EXISTS ix_audits_lab ON audits(lab_id);
CREATE INDEX IF NOT EXISTS ix_labs_owner ON labs(owner_user_id);
CREATE INDEX IF NOT EXISTS ix_lab_members_user ON lab_members(user_id);
CREATE INDEX IF NOT EXISTS ix_audit_team_user ON audit_team(user_id);
CREATE INDEX IF NOT EXISTS ix_assignments_user ON assignments(user_id);
