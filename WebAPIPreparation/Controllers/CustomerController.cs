using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using WebAPIPreparation.Auth;
using WebAPIPreparation.Models;
using WebAPIPreparation.Services;

namespace WebAPIPreparation.Controllers;

[ApiController]
[Route("api/[controller]")]            // api/customer
public class CustomerController(ICustomerService service) : ControllerBase
{
    [HttpGet]
    [Authorize(Policy = Permissions.CustomersView)]
    public async Task<IActionResult> GetAll(CancellationToken ct) => Ok(await service.GetAllAsync(ct));

    [HttpGet("{id:int}")]
    [Authorize(Policy = Permissions.CustomersView)]
    public async Task<IActionResult> GetById(int id, CancellationToken ct) =>
        await service.GetByIdAsync(id, ct) is { } c ? Ok(c) : NotFound();

    [HttpPost]
    [Authorize(Policy = Permissions.CustomersEdit)]
    public async Task<IActionResult> Create(CreateCustomerRequest request, CancellationToken ct)
    {
        var created = await service.CreateAsync(request, ct);
        return CreatedAtAction(nameof(GetById), new { id = created.Id }, created);   // 201
    }

    [HttpPut("{id:int}")]
    [Authorize(Policy = Permissions.CustomersEdit)]
    public async Task<IActionResult> Update(int id, UpdateCustomerRequest request, CancellationToken ct) =>
        await service.UpdateAsync(id, request, ct) is { } c ? Ok(c) : NotFound();

    [HttpDelete("{id:int}")]
    [Authorize(Policy = Permissions.CustomersDelete)]
    public async Task<IActionResult> Delete(int id, CancellationToken ct) =>
        await service.DeleteAsync(id, ct) ? NoContent() : NotFound();                 // 204 or 404
}