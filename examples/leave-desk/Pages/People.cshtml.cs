using System;
using System.Collections.Generic;
using System.Linq;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.RazorPages;
using Microsoft.EntityFrameworkCore;

namespace LeaveDesk.Pages
{
    public class PeopleModel : PageModel
    {
        private readonly LeaveDb _db;

        public PeopleModel(LeaveDb db) => _db = db;

        [BindProperty(SupportsGet = true)]
        public string Search { get; set; }

        public List<Employee> People { get; private set; }

        public Dictionary<int, decimal> Used { get; private set; }

        public void OnGet()
        {
            // คนพิมพ์แค่ต้นชื่อ เช่น "ก" ก็ต้องเจอ "กำพล"
            People = _db.Employees.Include(person => person.Department)
                .OrderBy(person => person.Id)
                .AsEnumerable()
                .Where(person => person.Name.StartsWith(Search ?? "", StringComparison.CurrentCultureIgnoreCase))
                .ToList();
            var leaves = _db.Leaves.Where(leave => leave.Status == "อนุมัติ").ToList();
            Used = People.ToDictionary(
                person => person.Id,
                person => leaves.Where(leave => leave.EmployeeId == person.Id).Sum(leave => leave.Days));
        }
    }
}
