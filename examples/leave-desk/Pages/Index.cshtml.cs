using System.Collections.Generic;
using System.Linq;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.RazorPages;
using Microsoft.EntityFrameworkCore;

namespace LeaveDesk.Pages
{
    public class IndexModel : PageModel
    {
        private readonly LeaveDb _db;

        public IndexModel(LeaveDb db) => _db = db;

        [BindProperty(SupportsGet = true)]
        public List<int> Department { get; set; } = new List<int>();

        public List<Department> Departments { get; private set; }

        public List<Leave> Leaves { get; private set; }

        public void OnGet()
        {
            Departments = _db.Departments.OrderBy(department => department.Id).ToList();
            var leaves = _db.Leaves.Include(leave => leave.Employee.Department).AsQueryable();
            if (Department.Any())
                leaves = leaves.Where(leave => Department.Contains(leave.Employee.DepartmentId));
            Leaves = leaves.OrderBy(leave => leave.FirstDay).ToList();
        }
    }
}
