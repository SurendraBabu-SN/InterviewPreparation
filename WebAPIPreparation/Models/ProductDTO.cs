using System.ComponentModel.DataAnnotations;

namespace WebAPIPreparation.Models;

public record ProductResponse(int Id, string ProductName, string Unit, decimal Price, int Stock);

public record CreateProductRequest(
    [Required, StringLength(100)] string ProductName,
    [Required, StringLength(20)] string Unit,
    [Range(0.01, 1000000)] decimal Price,
    [Range(0, 1000000)] int Stock);

// No Stock here on purpose: stock changes only through orders or AdjustStockRequest
public record UpdateProductRequest(
    [Required, StringLength(100)] string ProductName,
    [Required, StringLength(20)] string Unit,
    [Range(0.01, 1000000)] decimal Price);

// A deliberate stock change: goods received (+), damage (-)
public record AdjustStockRequest(
    [Range(-1000000, 1000000)] int Change,
    [Required, StringLength(200)] string Reason);