-- Run in SQL Server Management Studio on 192.168.27.31 (the Biometric database server).
-- Creates the login SmartAttend uses. Change the password first.
CREATE LOGIN smartattend WITH PASSWORD = 'Change-This-Password-1!';
GO
USE Biometric;
GO
CREATE USER smartattend FOR LOGIN smartattend;
ALTER ROLE db_datareader ADD MEMBER smartattend;
GO
-- To let SmartAttend make amendments (leave, missing punches, shifts, holidays, employees, users),
-- also run sql/write-access.sql.
