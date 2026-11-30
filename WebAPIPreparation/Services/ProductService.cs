using Microsoft.EntityFrameworkCore;
using WebAPIPreparation.Models;
using WebAPIPreparation.Utility;

namespace WebAPIPreparation.Services;

public interface IProductService
{
    Task<List<ProductResponse>> GetAllAsync(CancellationToken ct);
    Task<ProductResponse?> GetByIdAsync(int id, CancellationToken ct);
    Task<ProductResponse> CreateAsync(CreateProductRequest r, CancellationToken ct);
    Task<ProductResponse?> UpdateAsync(int id, UpdateProductRequest r, CancellationToken ct);
    Task<ProductResponse?> AdjustStockAsync(int id, AdjustStockRequest r, CancellationToken ct);
    Task<bool> DeleteAsync(int id, CancellationToken ct);
}

public class ProductService(AppDbContext db, ILogger<ProductService> logger) : IProductService
{
    public Task<List<ProductResponse>> GetAllAsync(CancellationToken ct) =>
        db.Products.AsNoTracking().OrderBy(p => p.Id)
          .Select(p => new ProductResponse(p.Id, p.ProductName, p.Unit, p.Price, p.Stock))
          .ToListAsync(ct);

    public Task<ProductResponse?> GetByIdAsync(int id, CancellationToken ct) =>
        db.Products.AsNoTracking().Where(p => p.Id == id)
          .Select(p => new ProductResponse(p.Id, p.ProductName, p.Unit, p.Price, p.Stock))
          .FirstOrDefaultAsync(ct);

    public async Task<ProductResponse> CreateAsync(CreateProductRequest r, CancellationToken ct)
    {
        var name = r.ProductName.Trim();
        if (await db.Products.AnyAsync(p => p.ProductName == name, ct))
            throw new ConflictException($"Product '{name}' already exists.");

        var entity = new Product { ProductName = name, Unit = r.Unit.Trim(), Price = r.Price, Stock = r.Stock };
        db.Products.Add(entity);
        await db.SaveChangesAsync(ct);
        return new ProductResponse(entity.Id, entity.ProductName, entity.Unit, entity.Price, entity.Stock);
    }

    public async Task<ProductResponse?> UpdateAsync(int id, UpdateProductRequest r, CancellationToken ct)
    {
        var entity = await db.Products.FindAsync([id], ct);
        if (entity is null) return null;

        var name = r.ProductName.Trim();
        if (await db.Products.AnyAsync(p => p.ProductName == name && p.Id != id, ct))
            throw new ConflictException($"Product '{name}' already exists.");

        entity.ProductName = name;
        entity.Unit = r.Unit.Trim();
        entity.Price = r.Price;                 // Stock is NOT touched here
        await db.SaveChangesAsync(ct);
        return new ProductResponse(entity.Id, entity.ProductName, entity.Unit, entity.Price, entity.Stock);
    }

    // One SQL UPDATE: change the stock only if it stays at zero or above.
    // Safe even while the Inventory consumer is reserving stock at the same moment.
    public async Task<ProductResponse?> AdjustStockAsync(int id, AdjustStockRequest r, CancellationToken ct)
    {
        var rows = await db.Products
            .Where(p => p.Id == id && p.Stock + r.Change >= 0)
            .ExecuteUpdateAsync(s => s.SetProperty(p => p.Stock, p => p.Stock + r.Change), ct);

        if (rows == 0)
        {
            if (!await db.Products.AnyAsync(p => p.Id == id, ct)) return null;
            throw new ValidationException("Stock cannot go below zero.");
        }

        logger.LogInformation("Stock of product {ProductId} changed by {Change}: {Reason}", id, r.Change, r.Reason);
        return await GetByIdAsync(id, ct);
    }

    public async Task<bool> DeleteAsync(int id, CancellationToken ct)
    {
        if (await db.OrderDetails.AnyAsync(d => d.ProductId == id, ct))
            throw new ConflictException("This product is used in orders and cannot be deleted.");

        return await db.Products.Where(p => p.Id == id).ExecuteDeleteAsync(ct) > 0;
    }
}