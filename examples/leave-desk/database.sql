USE [master]
GO
/****** Object:  Database [LeaveDb]    Script Date: 12/3/2563 9:12:44 ******/
CREATE DATABASE [LeaveDb]
 CONTAINMENT = NONE
 ON  PRIMARY
( NAME = N'LeaveDb', FILENAME = N'D:\SQLData\LeaveDb.mdf' , SIZE = 8192KB , MAXSIZE = UNLIMITED, FILEGROWTH = 65536KB )
 LOG ON
( NAME = N'LeaveDb_log', FILENAME = N'D:\SQLData\LeaveDb_log.ldf' , SIZE = 8192KB , MAXSIZE = 2048GB , FILEGROWTH = 65536KB )
 COLLATE Thai_CI_AS
GO
ALTER DATABASE [LeaveDb] SET COMPATIBILITY_LEVEL = 120
GO
USE [LeaveDb]
GO
/****** Object:  User [leave_app]    Script Date: 12/3/2563 9:12:44 ******/
CREATE USER [leave_app] FOR LOGIN [leave_app] WITH DEFAULT_SCHEMA=[dbo]
GO
ALTER ROLE [db_datareader] ADD MEMBER [leave_app]
GO
ALTER ROLE [db_datawriter] ADD MEMBER [leave_app]
GO
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
CREATE TABLE [dbo].[Departments](
	[Id] [int] IDENTITY(1,1) NOT NULL CONSTRAINT [PK_Departments] PRIMARY KEY,
	[Name] [varchar](50) NOT NULL
)
GO
CREATE TABLE [dbo].[Employees](
	[Id] [int] IDENTITY(1,1) NOT NULL CONSTRAINT [PK_Employees] PRIMARY KEY,
	[Name] [varchar](100) NOT NULL,
	[DepartmentId] [int] NOT NULL CONSTRAINT [FK_Employees_Departments] REFERENCES [dbo].[Departments]([Id])
)
GO
CREATE TABLE [dbo].[Leaves](
	[Id] [int] IDENTITY(1,1) NOT NULL CONSTRAINT [PK_Leaves] PRIMARY KEY,
	[EmployeeId] [int] NOT NULL CONSTRAINT [FK_Leaves_Employees] REFERENCES [dbo].[Employees]([Id]),
	[Kind] [varchar](20) NOT NULL,
	[FirstDay] [datetime] NOT NULL,
	[LastDay] [datetime] NOT NULL,
	[Days] [decimal](4, 1) NOT NULL,
	[Reason] [varchar](200) NULL,
	[Status] [varchar](20) NOT NULL,
	[DecidedAt] [datetime] NULL
)
GO
SET IDENTITY_INSERT [dbo].[Departments] ON
INSERT [dbo].[Departments] ([Id], [Name]) VALUES (1, 'บัญชี'), (2, 'คลังสินค้า'), (3, 'ไอที')
SET IDENTITY_INSERT [dbo].[Departments] OFF
GO
SET IDENTITY_INSERT [dbo].[Employees] ON
INSERT [dbo].[Employees] ([Id], [Name], [DepartmentId]) VALUES
	(1, 'กำพล ใจดี', 1), (2, 'สมหญิง รักงาน', 1), (3, 'ธนา ขยันยิ่ง', 2), (4, 'น้ำฝน เย็นใจ', 3)
SET IDENTITY_INSERT [dbo].[Employees] OFF
GO
SET IDENTITY_INSERT [dbo].[Leaves] ON
INSERT [dbo].[Leaves] ([Id], [EmployeeId], [Kind], [FirstDay], [LastDay], [Days], [Reason], [Status], [DecidedAt]) VALUES
	(1, 1, 'ลาป่วย', '20201005', '20201005', 0.5, 'พบหมอตอนเช้า', 'อนุมัติ', '20201005 13:05:10'),
	(2, 3, 'ลาพักร้อน', '20201228', '20201230', 3, NULL, 'รออนุมัติ', NULL),
	(3, 4, 'ลากิจ', '20201116', '20201117', 2, 'ย้ายบ้าน', 'รออนุมัติ', NULL)
SET IDENTITY_INSERT [dbo].[Leaves] OFF
GO
USE [master]
GO
ALTER DATABASE [LeaveDb] SET READ_WRITE
GO
