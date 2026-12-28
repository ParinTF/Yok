# From .NET Core 3.1 to .NET 10: what is known to change in an ASP.NET Core site

Search this file for a word from the error or from the difference.

## Packages

- Packages that belong to .NET (Microsoft.AspNetCore.*, Microsoft.EntityFrameworkCore.*,
  Microsoft.Extensions.*, System.Text.Json) need version 10.0.x. A newer .NET is already out, so the
  latest version of a package may not fit net10.0. `dotnet package search NAME --exact-match` lists
  every version, and `dotnet add package NAME --version 10.0.0` picks one.
- Newtonsoft.Json used to come along with other packages. If a library cannot load it, add a
  PackageReference to it, or move that library to a version that brings it.
- System.Linq.Async clashes with the AsyncEnumerable that .NET 10 has built in. Remove the package. A
  few methods are written differently now: `SelectAwait(f)` is `Select(f)`, `MaxAsync(x => x.Date)` is
  `Select(x => x.Date).MaxAsync()`, and an AsAsyncEnumerable() on what is an IAsyncEnumerable already
  can go.
- "Could not load type ... from assembly Microsoft.AspNetCore...": a library was built for a much older
  ASP.NET Core. Look for a newer version of it, or for its successor.
- System.Data.SqlClient still works. Moving to Microsoft.Data.SqlClient is not needed, and changes how
  connections are encrypted.

## Dates, times and languages

- The value of `<input type="date">`, `month`, `time` or `number` made by a tag helper or an HTML helper
  is now written in the invariant culture, with a hidden `__Invariant` field next to it. On a site in
  another culture the value changes, for example from the Buddhist year 2569 to 2026 in th-TH.
  To keep the old value and the old way of reading it, with `using Microsoft.AspNetCore.Mvc.Rendering;`:
  `services.AddRazorPages().AddViewOptions(options => options.HtmlHelperOptions.FormInputRenderMode =
  FormInputRenderMode.AlwaysUseCurrentCulture);`
  AddMvc() and AddControllersWithViews() have AddViewOptions too.
- A DateTime in an address or a form that names a time zone, such as `?from=2026-01-02T03:04:05Z`, used
  to become the local time of the server. Now it stays in UTC, so the hour is different. To go back,
  with `using System.Linq;` and `using Microsoft.AspNetCore.Mvc.ModelBinding.Binders;`:
  `services.Configure<MvcOptions>(options => options.ModelBinderProviders.Remove(
  options.ModelBinderProviders.OfType<DateTimeModelBinderProvider>().Single()));`
- Newer language data changes how some cultures write dates and times. en-US has a narrow no-break
  space (U+202F) before AM and PM, en-GB has no comma after the day of the week, zh-CN uses 24 hours.
  To keep the old text, set ShortTimePattern, LongTimePattern or LongDatePattern on
  `culture.DateTimeFormat`, for example "h:mm tt" and "h:mm:ss tt" for en-US.
- With InvariantGlobalization turned on, other cultures throw CultureNotFoundException. Leave it off.

## JSON

- System.Text.Json writes a TimeSpan as "2.00:00:00". It used to write an object with ticks, days,
  hours, milliseconds, minutes, seconds, totalDays, totalHours, totalMilliseconds, totalMinutes and
  totalSeconds. To keep that, add a `JsonConverter<TimeSpan>` with
  `AddJsonOptions(options => options.JsonSerializerOptions.Converters.Add(...))`.
- A number in quotes, such as `{"qty": "5"}`, used to be refused with status 400. Now it is accepted. To
  refuse it: `options.JsonSerializerOptions.NumberHandling = JsonNumberHandling.Strict`.
- AddNewtonsoftJson() needs Microsoft.AspNetCore.Mvc.NewtonsoftJson 10.0.x.

## APIs and login

- An action of an `[ApiController]` whose parameter has a type that is registered as a service now gets
  the service instead of what was sent. Put `[FromBody]` on the parameter.
- An API behind a cookie login now answers 401 or 403 where it used to redirect to the login page. To
  redirect again, add to the project file: `<ItemGroup><RuntimeHostConfigurationOption
  Include="Microsoft.AspNetCore.Authentication.Cookies.IgnoreRedirectMetadata" Value="true" /></ItemGroup>`
- With `<Nullable>enable</Nullable>` every string in a form model becomes required. Leave Nullable off.
- JwtBearer now gives a JsonWebToken instead of a JwtSecurityToken. `options.UseSecurityTokenValidators
  = true` brings the old one back.

## Databases

- "certificate chain", "pre-login handshake", "UntrustedRoot": Microsoft.Data.SqlClient 4 and later, and
  so EF Core 7 and later, encrypt the connection by default and check the certificate of the server.
  Add `TrustServerCertificate=True` to the connection string to accept the one the server made for
  itself, or `Encrypt=False` to connect without encryption as before.
- "cannot have any enabled triggers if the statement contains an OUTPUT clause": tell EF Core about it
  with `modelBuilder.Entity<Order>().ToTable(table => table.UseSqlOutputClause(false));`
- "Incorrect syntax near" or OPENJSON in a query that worked: the database runs at an old compatibility
  level. `UseSqlServer(connection, options => options.UseCompatibilityLevel(120))`
- "has pending changes. Add a new migration": Migrate() now stops when the model does not match the last
  migration. To go on as before: `options.ConfigureWarnings(warnings =>
  warnings.Ignore(RelationalEventId.PendingModelChangesWarning))`
- SQLite: a DateTimeOffset saved without a time zone is now read as UTC. To read it as local time again,
  start Main with `AppContext.SetSwitch("Microsoft.Data.Sqlite.Pre10TimeZoneHandling", true);`

## No longer there, or not on Linux

- BinaryFormatter throws. System.Drawing.Common works on Windows only.
- Startup.cs, WebHost and Razor runtime compilation still work. Some give a warning that they are
  obsolete. There is no need to rewrite them.
