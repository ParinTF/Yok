using System.Collections.Generic;
using System.Linq;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.RazorPages;
using Microsoft.EntityFrameworkCore;

namespace LoanDesk.Pages
{
    public class LoansModel : PageModel
    {
        private readonly LoanContext _db;

        public LoansModel(LoanContext db) => _db = db;

        public List<Loan> Loans { get; private set; }

        public void OnGet()
        {
            Loans = _db.Loans.Include(loan => loan.Item).OrderBy(loan => loan.DueDate).ToList();
        }

        public IActionResult OnPostReturn(int id)
        {
            var loan = _db.Loans.Find(id);
            if (loan == null) return NotFound();
            _db.Loans.Remove(loan);
            _db.SaveChanges();
            TempData["Message"] = $"{loan.Borrower} คืนของแล้ว";
            return RedirectToPage();
        }
    }
}
