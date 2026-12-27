using System.Collections.Generic;
using System.Linq;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.RazorPages;
using Microsoft.AspNetCore.Mvc.Rendering;

namespace LoanDesk.Pages
{
    public class IndexModel : PageModel
    {
        private static readonly string[] AllKinds = { "คอมพิวเตอร์", "ห้องประชุม", "ถ่ายภาพ" };

        private readonly LoanContext _db;

        public IndexModel(LoanContext db) => _db = db;

        [BindProperty(SupportsGet = true)]
        public string Kind { get; set; }

        public SelectList Kinds { get; } = new SelectList(AllKinds);

        public List<Item> Items { get; private set; }

        public void OnGet()
        {
            var wanted = string.IsNullOrEmpty(Kind) ? AllKinds : new[] { Kind };
            Items = _db.Items.Where(item => wanted.Contains(item.Kind)).OrderBy(item => item.Name).ToList();
        }
    }
}
