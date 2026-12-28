using System;
using System.ComponentModel.DataAnnotations;
using System.Linq;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.Filters;
using Microsoft.AspNetCore.Mvc.RazorPages;
using Microsoft.AspNetCore.Mvc.Rendering;

namespace LeaveDesk.Pages
{
    public class NewModel : PageModel
    {
        private readonly LeaveDb _db;

        public NewModel(LeaveDb db) => _db = db;

        public SelectList Employees { get; private set; }

        public SelectList Kinds { get; } = new SelectList(new[] { "ลาป่วย", "ลากิจ", "ลาพักร้อน" });

        [BindProperty]
        [Display(Name = "พนักงาน")]
        public int EmployeeId { get; set; }

        [BindProperty]
        [Display(Name = "ประเภท")]
        public string Kind { get; set; }

        [BindProperty]
        [Display(Name = "ตั้งแต่วันที่")]
        [DataType(DataType.Date)]
        public DateTime FirstDay { get; set; } = DateTime.Today.AddDays(1);

        [BindProperty]
        [Display(Name = "จำนวนวัน")]
        [Range(0.5, 30, ErrorMessage = "ลาได้ครั้งละครึ่งวันถึง 30 วัน")]
        public decimal Days { get; set; } = 1;

        [BindProperty]
        [Display(Name = "เหตุผล")]
        public string Reason { get; set; }

        public override void OnPageHandlerExecuting(PageHandlerExecutingContext context) =>
            Employees = new SelectList(_db.Employees.OrderBy(employee => employee.Id), "Id", "Name");

        public IActionResult OnPost()
        {
            if (!ModelState.IsValid) return Page();
            var leave = new Leave
            {
                EmployeeId = EmployeeId,
                Kind = Kind,
                FirstDay = FirstDay,
                LastDay = FirstDay.AddDays((int)Math.Ceiling(Days) - 1),
                Days = Days,
                Reason = Reason,
                Status = "รออนุมัติ",
            };
            _db.Leaves.Add(leave);
            _db.SaveChanges();
            return RedirectToPage("/Leave", new { id = leave.Id });
        }
    }
}
