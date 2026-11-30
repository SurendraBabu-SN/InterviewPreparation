using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using WebAPIPreparation.Auth;
using WebAPIPreparation.Models;
using WebAPIPreparation.Services;

namespace WebAPIPreparation.Controllers;

[ApiController]
[Route("api/[controller]")]            // api/order
public class OrderController(IOrderService orders, IProductService products) : ControllerBase
{
    [HttpGet]
    [Authorize(Policy = Permissions.OrdersView)]
    public async Task<IActionResult> GetAll(CancellationToken ct) => Ok(await orders.GetAllAsync(ct));

    [HttpGet("{id:int}")]
    [Authorize(Policy = Permissions.OrdersView)]
    public async Task<IActionResult> GetById(int id, CancellationToken ct) =>
        await orders.GetByIdAsync(id, ct) is { } o ? Ok(o) : NotFound();

    // Products with price and stock, for the "new order" screen
    [HttpGet("products")]
    [Authorize(Policy = Permissions.OrdersCreate)]
    public async Task<IActionResult> GetProducts(CancellationToken ct) => Ok(await products.GetAllAsync(ct));

    [HttpPost]
    [Authorize(Policy = Permissions.OrdersCreate)]
    public async Task<IActionResult> Place(PlaceOrderRequest request, CancellationToken ct)
    {
        var order = await orders.PlaceAsync(request, ct);
        // 202 Accepted: saved, but stock and payment are still being processed
        return AcceptedAtAction(nameof(GetById), new { id = order.Id }, order);
    }

    [HttpPost("simulate")]
    [Authorize(Policy = Permissions.OrdersCreate)]
    public async Task<IActionResult> Simulate(CancellationToken ct) => Ok(await orders.SimulateTenOrdersAsync(ct));
}