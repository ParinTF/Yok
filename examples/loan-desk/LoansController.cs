using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using System.Linq;

namespace LoanDesk
{
    /// <summary>จอหน้าห้องยืมของเรียกทุกนาที แล้วโชว์ length.days ว่ายืมไปกี่วัน</summary>
    [ApiController]
    [Route("api/loans")]
    public class LoansController : ControllerBase
    {
        private readonly LoanContext _db;

        public LoansController(LoanContext db) => _db = db;

        [HttpGet("{id}")]
        public ActionResult<Loan> Get(int id)
        {
            var loan = _db.Loans.Include(l => l.Item).FirstOrDefault(l => l.Id == id);
            if (loan == null) return NotFound();
            return loan;
        }
    }
}
