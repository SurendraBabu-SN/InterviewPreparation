using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using WebAPIPreparation.Auth;
using WebAPIPreparation.Models;
using WebAPIPreparation.Services;

namespace WebAPIPreparation.Controllers;

[ApiController]
[Route("api/[controller]")]            // api/product
public class ProductController(IProductService service) : ControllerBase
{
    [HttpGet]
    [Authorize(Policy = Permissions.MastersView)]
    public async Task<IActionResult> GetAll(CancellationToken ct) => Ok(await service.GetAllAsync(ct));

    [HttpGet("{id:int}")]
    [Authorize(Policy = Permissions.MastersView)]
    public async Task<IActionResult> GetById(int id, CancellationToken ct) =>
        await service.GetByIdAsync(id, ct) is { } p ? Ok(p) : NotFound();

    [HttpPost]
    [Authorize(Policy = Permissions.MastersEdit)]
    public async Task<IActionResult> Create(CreateProductRequest request, CancellationToken ct)
    {
        var created = await service.CreateAsync(request, ct);
        return CreatedAtAction(nameof(GetById), new { id = created.Id }, created);
    }

    [HttpPut("{id:int}")]
    [Authorize(Policy = Permissions.MastersEdit)]
    public async Task<IActionResult> Update(int id, UpdateProductRequest request, CancellationToken ct) =>
        await service.UpdateAsync(id, request, ct) is { } p ? Ok(p) : NotFound();

    [HttpPost("{id:int}/adjust-stock")]
    [Authorize(Policy = Permissions.MastersEdit)]
    public async Task<IActionResult> AdjustStock(int id, AdjustStockRequest request, CancellationToken ct) =>
        await service.AdjustStockAsync(id, request, ct) is { } p ? Ok(p) : NotFound();

    [HttpDelete("{id:int}")]
    [Authorize(Policy = Permissions.MastersEdit)]
    public async Task<IActionResult> Delete(int id, CancellationToken ct) =>
        await service.DeleteAsync(id, ct) ? NoContent() : NotFound();
}