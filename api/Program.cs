using System.Text.Json;
using Prometheus;
using StackExchange.Redis;

// A "minimal API": no controllers, just the app and two endpoints below.
var builder = WebApplication.CreateBuilder(args);

// --- CORS -------------------------------------------------------------------
// The React UI runs in the browser on a DIFFERENT origin (presentation.local)
// than this API (api.presentation.local), so the browser blocks the calls
// unless we explicitly allow that origin. Origins are read from CORS_ORIGINS
// (comma-separated); the default covers the cluster UI host and the local Vite
// dev server (http://localhost:7860).
var corsOrigins = (Environment.GetEnvironmentVariable("CORS_ORIGINS")
        ?? "http://presentation.local,http://localhost:7860")
    .Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
builder.Services.AddCors(options =>
    options.AddDefaultPolicy(policy =>
        policy.WithOrigins(corsOrigins).AllowAnyHeader().AllowAnyMethod()));

var app = builder.Build();

// Turn CORS on in the pipeline (before the endpoints below).
app.UseCors();

// Mät varje HTTP-anrop (antal, varaktighet, statuskod per endpoint). Måste ligga
// före endpoints för att hinna se dem. Prometheus skrapar siffrorna via /metrics.
app.UseHttpMetrics();

// --- Redis connection -------------------------------------------------------
// One shared connection for the whole app (that is how StackExchange.Redis is
// meant to be used). REDIS_URL lets Kubernetes point us at the Redis Service
// later; locally it defaults to the Redis container on localhost.
var redisUrl = Environment.GetEnvironmentVariable("REDIS_URL") ?? "localhost:6379";
redisUrl = redisUrl.Replace("redis://", "");  // Python uses redis://host:port; we want host:port
var redis = await ConnectionMultiplexer.ConnectAsync(redisUrl);
var db = redis.GetDatabase();

const string QueueKey = "jobs";  // must match worker.py's QUEUE_KEY

// Hur länge ett jobb (ljud + status + rapport) får ligga kvar. Redis raderar det
// sedan själv, så att disken inte fylls på för evigt.
var jobTtl = TimeSpan.FromDays(7);

// --- POST /jobs : take an upload, queue it, return a job id -----------------
app.MapPost("/jobs", async (IFormFile file) =>
{
    if (file is null || file.Length == 0)
        return Results.BadRequest(new { error = "ingen fil bifogad" });

    var id = Guid.NewGuid().ToString("N");

    using var ms = new MemoryStream();
    await file.CopyToAsync(ms);
    byte[] audio = ms.ToArray();

    // Store the audio bytes, mark the job queued, then push the id onto the queue.
    // The order matters: everything the worker needs must exist BEFORE we push.
    await db.StringSetAsync($"job:{id}:audio", audio, jobTtl);
    await db.HashSetAsync($"job:{id}", new HashEntry[]
    {
        new("status", "queued"),
        new("filename", file.FileName),
    });
    // Tiden räknas från uppladdningen. Workerns HSET på samma nyckel nollställer den inte.
    await db.KeyExpireAsync($"job:{id}", jobTtl);
    await db.ListLeftPushAsync(QueueKey, id);

    return Results.Ok(new { id, status = "queued" });
}).DisableAntiforgery();  // allow a plain file upload without an antiforgery token

// --- GET /jobs/{id} : check status / fetch the report -----------------------
app.MapGet("/jobs/{id}", async (string id) =>
{
    HashEntry[] entries = await db.HashGetAllAsync($"job:{id}");
    if (entries.Length == 0)
        return Results.NotFound(new { error = "okänt jobb-id" });

    var map = entries.ToDictionary(e => e.Name.ToString(), e => e.Value.ToString());

    // When the worker is done it stores the report as a JSON string. Parse it so
    // the HTTP response embeds real JSON, not a quoted string.
    object? report = null;
    if (map.TryGetValue("report", out var reportJson) && !string.IsNullOrEmpty(reportJson))
        report = JsonSerializer.Deserialize<JsonElement>(reportJson);

    return Results.Ok(new
    {
        id,
        status = map.GetValueOrDefault("status"),
        report,
        error = map.GetValueOrDefault("error"),
    });
});

// --- Health probes ----------------------------------------------------------
// Två små endpoints som Kubernetes anropar själv för att avgöra om podden mår bra.
//   /healthz (liveness)  : lever processen? Svarar alltid 200 om vi kan svara alls.
//                          Slutar den svara -> k8s STARTAR OM containern.
//   /readyz  (readiness) : kan vi faktiskt jobba, dvs. nå Redis? 200 om en PING
//                          lyckas, annars 503. Vid 503 slutar k8s skicka trafik hit
//                          (men startar INTE om oss) tills Redis svarar igen.
app.MapGet("/healthz", () => Results.Ok("alive"));

app.MapGet("/readyz", async () =>
{
    try
    {
        await db.PingAsync();          // en riktig tur-och-retur mot Redis
        return Results.Ok("ready");
    }
    catch (Exception ex)
    {
        return Results.Json(new { status = "not ready", error = ex.Message },
            statusCode: StatusCodes.Status503ServiceUnavailable);
    }
});

app.MapGet("/", () => "Presentation API — POST /jobs (fält 'file'), GET /jobs/{id}");

// Exponera alla uppmätta siffror på /metrics i Prometheus textformat.
app.MapMetrics();

app.Run();
