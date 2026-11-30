using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Identity;
using Microsoft.EntityFrameworkCore;
using Microsoft.IdentityModel.Tokens;
using Microsoft.OpenApi.Models;
using System.Text;
using WebAPIPreparation.Auth;
using WebAPIPreparation.Messaging;
using WebAPIPreparation.Messaging.Consumers;
using WebAPIPreparation.Models;
using WebAPIPreparation.Services;
using WebAPIPreparation.Utility;

var builder = WebApplication.CreateBuilder(args);

// Add services to the container.

builder.Services.AddControllers();
builder.Services.AddEndpointsApiExplorer();

builder.Services.AddScoped<IPasswordHasher<User>, PasswordHasher<User>>();
builder.Services.AddScoped<IAuthService, AuthService>(); // here  class with default contructor 
builder.Services.AddScoped<IUserService, UserService>();
builder.Services.AddScoped<ICustomerService, CustomerService>();
builder.Services.AddScoped<ICountryService, CountryService>();
builder.Services.AddScoped<IStateService, StateService>();


builder.Services.AddSwaggerGen(options =>
{
    options.SwaggerDoc("v1", new OpenApiInfo { Title = "WebAPIPreparation", Version = "v1" });

    options.AddSecurityDefinition("Bearer", new OpenApiSecurityScheme
    {
        Name = "Authorization",
        Type = SecuritySchemeType.Http,
        Scheme = "bearer",
        BearerFormat = "JWT",
        In = ParameterLocation.Header,
        Description = "Paste only the token (no 'Bearer ' prefix)."
    });
    options.AddSecurityRequirement(new OpenApiSecurityRequirement
    {
        {
            new OpenApiSecurityScheme
            {
                Reference = new OpenApiReference
                {
                    Type = ReferenceType.SecurityScheme,
                    Id = "Bearer"
                }
            },
            Array.Empty<string>()
        }
    });
});

builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme)
.AddJwtBearer(options =>
{
    options.TokenValidationParameters =
        new TokenValidationParameters
        {
            ValidateIssuer = true, // who created the token
            ValidateAudience = true, //who the token is for
            ValidateLifetime = true, //exp (expiry): is it still valid?
            ValidateIssuerSigningKey = true, //was it signed with your key?

            ValidIssuer = builder.Configuration["Jwt:Issuer"],
            ValidAudience = builder.Configuration["Jwt:Audience"],

            IssuerSigningKey =
                new SymmetricSecurityKey(
                    Encoding.UTF8.GetBytes(
                        builder.Configuration["Jwt:Key"]!))
        };
});

builder.Services.AddAuthorization(options =>
{
    // Create one policy per permission: "allowed if the user's role has this permission"
    var allPermissions = Permissions.ByRole.Values.SelectMany(p => p).Distinct();

    foreach (var permission in allPermissions)
    {
        var rolesWithIt = Permissions.ByRole
            .Where(r => r.Value.Contains(permission))
            .Select(r => r.Key)
            .ToArray();

        options.AddPolicy(permission, policy => policy.RequireRole(rolesWithIt));
    }

    // Safety net: every endpoint needs login unless marked [AllowAnonymous]
    options.FallbackPolicy = new AuthorizationPolicyBuilder()
        .RequireAuthenticatedUser().Build();
});



// Learn more about configuring OpenAPI at https://aka.ms/aspnet/openapi
builder.Services.AddOpenApi(); // code generator for swagger ui with json

// Registering services for AppDB context created by EF Core
builder.Services.AddDbContext<AppDbContext>(o =>
    o.UseSqlServer(builder.Configuration.GetConnectionString("DefaultConnection")));

builder.Services.AddProblemDetails();                              // ← add this
builder.Services.AddExceptionHandler<GlobalExceptionHandler>();

builder.Services.AddScoped<ICustomerService, CustomerService>();
builder.Services.AddScoped<IProductService, ProductService>();
builder.Services.AddScoped<IOrderService, OrderService>();

// ---- RabbitMQ: one connection, one publisher, one duplicate list for the whole app ----
builder.Services.Configure<RabbitMqOptions>(builder.Configuration.GetSection("RabbitMq"));
builder.Services.AddSingleton<RabbitMqConnection>();
builder.Services.AddSingleton<EventPublisher>();
builder.Services.AddSingleton<ProcessedMessages>();

// ---- The five consumers run inside the API process as background services ----
builder.Services.AddHostedService<InventoryConsumer>();
builder.Services.AddHostedService<PaymentConsumer>();
builder.Services.AddHostedService<BillingConsumer>();
builder.Services.AddHostedService<PackingConsumer>();
builder.Services.AddHostedService<OrderStatusConsumer>();


var app = builder.Build();

// Configure the HTTP request pipeline.
if (app.Environment.IsDevelopment())
{
    app.MapOpenApi();
    app.UseSwagger();
    app.UseSwaggerUI();
}

app.UseExceptionHandler();
app.UseHttpsRedirection();
app.UseAuthentication();  // must come before UseAuthorization
app.UseAuthorization();

app.MapControllers();

app.Run();
