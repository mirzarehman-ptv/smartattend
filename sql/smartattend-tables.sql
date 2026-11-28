-- SmartAttend's own tables in the Biometric database.
-- They hold amendment requests, attachments, the audit log, role permissions and SmartAttend passwords.
-- The old AttendanceReport software does not use them, so creating them changes nothing for it.
-- Safe to run more than once.
IF OBJECT_ID('dbo.SA_Requests') IS NULL
CREATE TABLE dbo.SA_Requests (
  ID INT IDENTITY(1,1) PRIMARY KEY, Kind VARCHAR(10) NOT NULL, PNo INT NOT NULL,
  DateFrom DATE NOT NULL, DateTo DATE NOT NULL, Code INT NULL, InTime VARCHAR(5) NULL, OutTime VARCHAR(5) NULL,
  Reason NVARCHAR(400) NULL, ApprovedByName NVARCHAR(120) NULL, Status VARCHAR(10) NOT NULL,
  RequestedBy INT NOT NULL, RequestedAt DATETIME NOT NULL, DecidedBy INT NULL, DecidedAt DATETIME NULL,
  DecisionNote NVARCHAR(300) NULL, Applied NVARCHAR(MAX) NULL);
IF OBJECT_ID('dbo.SA_Files') IS NULL
CREATE TABLE dbo.SA_Files (
  ID INT IDENTITY(1,1) PRIMARY KEY, RequestID INT NOT NULL, FileName NVARCHAR(200) NOT NULL, MimeType VARCHAR(100) NULL,
  Size INT NOT NULL, Data VARBINARY(MAX) NOT NULL, UploadedBy INT NOT NULL, UploadedAt DATETIME NOT NULL);
IF OBJECT_ID('dbo.SA_AuditLog') IS NULL
CREATE TABLE dbo.SA_AuditLog (
  ID INT IDENTITY(1,1) PRIMARY KEY, LogTime DATETIME NOT NULL, UserID INT NOT NULL, UserName NVARCHAR(120) NULL,
  Action NVARCHAR(80) NOT NULL, Entity NVARCHAR(40) NULL, EntityKey NVARCHAR(400) NULL, Details NVARCHAR(MAX) NULL);
IF OBJECT_ID('dbo.SA_RolePermissions') IS NULL
CREATE TABLE dbo.SA_RolePermissions (RoleID INT NOT NULL, Permission VARCHAR(30) NOT NULL);
IF OBJECT_ID('dbo.SA_Passwords') IS NULL
CREATE TABLE dbo.SA_Passwords (UserID INT PRIMARY KEY, Hash VARCHAR(255) NOT NULL, ChangedAt DATETIME NOT NULL);
IF OBJECT_ID('dbo.SA_Notes') IS NULL
CREATE TABLE dbo.SA_Notes (Kind VARCHAR(20) NOT NULL, KeyText NVARCHAR(120) NOT NULL, Value NVARCHAR(MAX) NULL,
                           ChangedBy NVARCHAR(50) NULL, ChangedAt DATETIME NOT NULL);
