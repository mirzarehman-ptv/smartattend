-- Lets SmartAttend write the same tables the old AttendanceReport software writes, plus its own SA_ tables.
-- Run sql/smartattend-tables.sql first.
USE Biometric;
GO
GRANT INSERT, DELETE ON dbo.ShiftOverwrite TO smartattend;
GRANT INSERT, DELETE ON dbo.CheckInOut TO smartattend;
GRANT INSERT, DELETE ON dbo.UserShifts TO smartattend;
GRANT INSERT, DELETE ON dbo.DepartmentShifts TO smartattend;
GRANT INSERT, UPDATE, DELETE ON dbo.GazettedLeaves TO smartattend;
GRANT INSERT, UPDATE ON dbo.TimeTable TO smartattend;
GRANT INSERT, UPDATE ON dbo.Employe TO smartattend;
GRANT INSERT, UPDATE ON dbo.Users TO smartattend;
GRANT INSERT ON dbo.UsersHistory TO smartattend;
GRANT INSERT, DELETE ON dbo.UserDepartments TO smartattend;
GRANT INSERT ON dbo.Roles TO smartattend;
GRANT INSERT, UPDATE ON dbo.Notifications TO smartattend;
GRANT SELECT, INSERT, UPDATE, DELETE ON dbo.SA_Requests TO smartattend;
GRANT SELECT, INSERT ON dbo.SA_Files TO smartattend;
GRANT SELECT, INSERT ON dbo.SA_AuditLog TO smartattend;
GRANT SELECT, INSERT, DELETE ON dbo.SA_RolePermissions TO smartattend;
GRANT SELECT, INSERT, DELETE ON dbo.SA_Passwords TO smartattend;
GO
