using System;
using System.Linq;
using Microsoft.EntityFrameworkCore;

namespace LoanDesk
{
    public class Item
    {
        public int Id { get; set; }
        public string Name { get; set; }
        public string Kind { get; set; }
    }

    public class Loan
    {
        public int Id { get; set; }
        public Item Item { get; set; }
        public string Borrower { get; set; }
        public DateTime BorrowedOn { get; set; }
        public DateTime DueDate { get; set; }
        public string Note { get; set; }

        /// <summary>ให้ยืมนานเท่าไร</summary>
        public TimeSpan Length => DueDate - BorrowedOn;
    }

    public class LoanContext : DbContext
    {
        public LoanContext(DbContextOptions<LoanContext> options) : base(options) { }

        public DbSet<Item> Items { get; set; }
        public DbSet<Loan> Loans { get; set; }

        public void AddSampleData()
        {
            if (Items.Any()) return;
            var laptop = new Item { Name = "โน้ตบุ๊ก Dell", Kind = "คอมพิวเตอร์" };
            Items.AddRange(
                laptop,
                new Item { Name = "โปรเจกเตอร์ Epson", Kind = "ห้องประชุม" },
                new Item { Name = "ไมค์ลอย", Kind = "ห้องประชุม" },
                new Item { Name = "กล้อง Sony", Kind = "ถ่ายภาพ" });
            Loans.Add(new Loan
            {
                Item = laptop,
                Borrower = "ฝ่ายบัญชี",
                BorrowedOn = DateTime.Today.AddDays(-2),
                DueDate = DateTime.Today.AddDays(5),
            });
            SaveChanges();
        }
    }
}
