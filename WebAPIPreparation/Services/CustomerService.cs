using Microsoft.EntityFrameworkCore;
using WebAPIPreparation.Models;
using WebAPIPreparation.Utility;

namespace WebAPIPreparation.Services;

public interface ICustomerService
{
    Task<List<CustomerResponse>> GetAllAsync(CancellationToken ct);
    Task<CustomerResponse?> GetByIdAsync(int id, CancellationToken ct);
    Task<CustomerResponse> CreateAsync(CreateCustomerRequest r, CancellationToken ct);
    Task<CustomerResponse?> UpdateAsync(int id, UpdateCustomerRequest r, CancellationToken ct);
    Task<bool> DeleteAsync(int id, CancellationToken ct);
}

public class CustomerService(AppDbContext db) : ICustomerService
{
    public Task<List<CustomerResponse>> GetAllAsync(CancellationToken ct) =>
        db.Customers.AsNoTracking()
          .OrderBy(c => c.CustomerName)
          .Select(c => new CustomerResponse(c.Id, c.CustomerName, c.Address, c.Pincode, c.City, c.State, c.Country))
          .ToListAsync(ct);

    public Task<CustomerResponse?> GetByIdAsync(int id, CancellationToken ct) =>
        db.Customers.AsNoTracking()
          .Where(c => c.Id == id)
          .Select(c => new CustomerResponse(c.Id, c.CustomerName, c.Address, c.Pincode, c.City, c.State, c.Country))
          .FirstOrDefaultAsync(ct);

    public async Task<CustomerResponse> CreateAsync(CreateCustomerRequest r, CancellationToken ct)
    {
        var entity = new Customer
        {
            CustomerName = r.CustomerName.Trim(),
            Address = r.Address,
            Pincode = r.Pincode,
            City = r.City,
            State = r.State,
            Country = r.Country
        };                                      // no Id: SQL Server creates it
        db.Customers.Add(entity);
        await db.SaveChangesAsync(ct);          // entity.Id is filled in here
        return ToResponse(entity);
    }

    public async Task<CustomerResponse?> UpdateAsync(int id, UpdateCustomerRequest r, CancellationToken ct)
    {
        var entity = await db.Customers.FindAsync([id], ct);
        if (entity is null) return null;

        entity.CustomerName = r.CustomerName.Trim();
        entity.Address = r.Address; entity.Pincode = r.Pincode;
        entity.City = r.City; entity.State = r.State; entity.Country = r.Country;
        await db.SaveChangesAsync(ct);
        return ToResponse(entity);
    }

    public async Task<bool> DeleteAsync(int id, CancellationToken ct)
    {
        // The foreign key would refuse it anyway; this gives a clear 409 instead of a 500
        if (await db.OrderHeaders.AnyAsync(o => o.CustomerId == id, ct))
            throw new ConflictException("This customer has orders and cannot be deleted.");

        return await db.Customers.Where(c => c.Id == id).ExecuteDeleteAsync(ct) > 0;
    }

    private static CustomerResponse ToResponse(Customer c) =>
        new(c.Id, c.CustomerName, c.Address, c.Pincode, c.City, c.State, c.Country);
}