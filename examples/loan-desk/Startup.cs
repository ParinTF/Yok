using Microsoft.AspNetCore.Builder;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;

namespace LoanDesk
{
    public class Startup
    {
        public void ConfigureServices(IServiceCollection services)
        {
            services.AddDbContext<LoanContext>(options => options.UseInMemoryDatabase("loans"));
            services.AddRazorPages();
            services.AddControllers();
        }

        public void Configure(IApplicationBuilder app, LoanContext db)
        {
            db.AddSampleData();

            app.UseExceptionHandler("/Error");
            app.UseRequestLocalization("th-TH");
            app.UseStaticFiles();
            app.UseRouting();
            app.UseEndpoints(endpoints =>
            {
                endpoints.MapRazorPages();
                endpoints.MapControllers();
            });
        }
    }
}
