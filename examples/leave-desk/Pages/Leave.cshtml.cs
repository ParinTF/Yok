using System;
using System.Linq;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.Filters;
using Microsoft.AspNetCore.Mvc.RazorPages;
using Microsoft.EntityFrameworkCore;

namespace LeaveDesk.Pages
{
    public class LeaveModel : PageModel
    {
        private readonly LeaveDb _db;

        public LeaveModel(LeaveDb db) => _db = db;

        public Leave Leave { get; private set; }

        public override void OnPageHandlerExecuting(PageHandlerExecutingContext context)
        {
            var id = int.Parse((string)RouteData.Values["id"]);
            Leave = _db.Leaves.Include(leave => leave.Employee).FirstOrDefault(leave => leave.Id == id);
            if (Leave == null) context.Result = NotFound();
        }

        public IActionResult OnPost(string status)
        {
            Leave.Status = status;
            Leave.DecidedAt = DateTime.Now;
            _db.SaveChanges();
            return RedirectToPage("/Index");
        }
    }
}
