using Microsoft.EntityFrameworkCore;

namespace WebAPIPreparation.Models;

public partial class AppDbContext
{
    public virtual DbSet<Product> Products { get; set; }
    public virtual DbSet<OrderHeader> OrderHeaders { get; set; }
    public virtual DbSet<OrderDetail> OrderDetails { get; set; }

    partial void OnModelCreatingPartial(ModelBuilder modelBuilder)
    {
        modelBuilder.Entity<Product>(entity =>
        {
            entity.ToTable("Product");
            entity.HasKey(e => e.Id);
            entity.Property(e => e.Id).ValueGeneratedOnAdd();
            entity.Property(e => e.ProductName).HasMaxLength(100);
            entity.Property(e => e.Unit).HasMaxLength(20);
            entity.Property(e => e.Price).HasPrecision(18, 2);
        });

        modelBuilder.Entity<OrderHeader>(entity =>
        {
            entity.ToTable("OrderHeader");
            entity.HasKey(e => e.Id);
            entity.Property(e => e.Id).ValueGeneratedOnAdd();
            entity.Property(e => e.Total).HasPrecision(18, 2);
            entity.Property(e => e.Status).HasMaxLength(30);
            entity.Property(e => e.StatusReason).HasMaxLength(200);
            entity.Property(e => e.StockStatus).HasMaxLength(20);
            entity.Property(e => e.InvoiceNumber).HasMaxLength(30);

            entity.HasOne<Customer>().WithMany().HasForeignKey(e => e.CustomerId);

            entity.HasMany(e => e.Details)
                  .WithOne(d => d.OrderHeader)
                  .HasForeignKey(d => d.OrderHeaderId);
        });

        modelBuilder.Entity<OrderDetail>(entity =>
        {
            entity.ToTable("OrderDetail");
            entity.HasKey(e => e.Id);
            entity.Property(e => e.Id).ValueGeneratedOnAdd();
            entity.Property(e => e.UnitPrice).HasPrecision(18, 2);
            entity.HasOne(e => e.Product).WithMany().HasForeignKey(e => e.ProductId);
        });
    }
}