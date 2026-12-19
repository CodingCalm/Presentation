using System.Text.Json;
using StackExchange.Redis;

// A "minimal API": no controllers, just the app and two endpoints below.
var builder = WebApplication.CreateBuilder(args);
var app = builder.Build();

// --- Redis connection -------------------------------------------------------
// One shared connection for the whole app (that is how StackExchange.Redis is
// meant to be used). REDIS_URL lets Kubernetes point us at the Redis Service
// later; locally it defaults to the Redis container on localhost.
var redisUrl = Environment.GetEnvironmentVariable("REDIS_URL") ?? "localhost:6379";
redisUrl = redisUrl.Replace("redis://", "");  // Python uses redis://host:port; we want host:port
var redis = await ConnectionMultiplexer.ConnectAsync(redisUrl);
var db = redis.GetDatabase();

const string QueueKey = "jobs";  // must match worker.py's QUEUE_KEY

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
    await db.StringSetAsync($"job:{id}:audio", audio);
    await db.HashSetAsync($"job:{id}", new HashEntry[]
    {
        new("status", "queued"),
        new("filename", file.FileName),
    });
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

app.MapGet("/", () => "Presentation API — POST /jobs (fält 'file'), GET /jobs/{id}");

app.Run();
