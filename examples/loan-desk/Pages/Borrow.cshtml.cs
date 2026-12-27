using System;
using System.ComponentModel.DataAnnotations;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.Filters;
using Microsoft.AspNetCore.Mvc.RazorPages;

namespace LoanDesk.Pages
{
    public class BorrowModel : PageModel
    {
        private readonly LoanContext _db;

        public BorrowModel(LoanContext db) => _db = db;

        public Item Item { get; private set; }

        [BindProperty]
        [Display(Name = "ผู้ยืม")]
        [Required(ErrorMessage = "กรุณากรอกชื่อผู้ยืม")]
        public string Borrower { get; set; }

        [BindProperty]
        [Display(Name = "กำหนดคืน")]
        [DataType(DataType.Date)]
        public DateTime DueDate { get; set; } = DateTime.Today.AddDays(7);

        [BindProperty]
        [Display(Name = "หมายเหตุ")]
        public string Note { get; set; }

        public override void OnPageHandlerExecuting(PageHandlerExecutingContext context)
        {
            Item = _db.Items.Find(int.Parse((string)RouteData.Values["id"]));
            if (Item == null) context.Result = NotFound();
        }

        public IActionResult OnPost()
        {
            if (!ModelState.IsValid) return Page();
            _db.Loans.Add(new Loan
            {
                Item = Item,
                Borrower = Borrower,
                BorrowedOn = DateTime.Today,
                DueDate = DueDate,
                Note = Note,
            });
            _db.SaveChanges();
            TempData["Message"] = $"{Borrower} ยืม{Item.Name} คืนภายใน {DueDate:d MMMM yyyy}";
            return RedirectToPage("/Loans");
        }
    }
}
