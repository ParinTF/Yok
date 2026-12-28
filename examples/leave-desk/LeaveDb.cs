using System;
using Microsoft.EntityFrameworkCore;

namespace LeaveDesk
{
    public class Department
    {
        public int Id { get; set; }
        public string Name { get; set; }
    }

    public class Employee
    {
        public int Id { get; set; }
        public string Name { get; set; }
        public int DepartmentId { get; set; }
        public Department Department { get; set; }
    }

    public class Leave
    {
        public int Id { get; set; }
        public int EmployeeId { get; set; }
        public Employee Employee { get; set; }
        public string Kind { get; set; }
        public DateTime FirstDay { get; set; }
        public DateTime LastDay { get; set; }
        public decimal Days { get; set; }
        public string Reason { get; set; }
        public string Status { get; set; }
        public DateTime? DecidedAt { get; set; }
    }

    /// <summary>ตารางสร้างไว้ก่อนแล้วใน SQL Server ดู database.sql</summary>
    public class LeaveDb : DbContext
    {
        public LeaveDb(DbContextOptions<LeaveDb> options) : base(options) { }

        public DbSet<Department> Departments { get; set; }
        public DbSet<Employee> Employees { get; set; }
        public DbSet<Leave> Leaves { get; set; }

        protected override void OnModelCreating(ModelBuilder model)
        {
            model.Entity<Leave>().Property(leave => leave.Days).HasColumnType("decimal(4, 1)");
            model.Entity<Leave>().Property(leave => leave.FirstDay).HasColumnType("datetime");
            model.Entity<Leave>().Property(leave => leave.LastDay).HasColumnType("datetime");
            model.Entity<Leave>().Property(leave => leave.DecidedAt).HasColumnType("datetime");
        }
    }
}
