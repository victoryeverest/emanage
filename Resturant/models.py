from django.db import models
from django.utils import timezone
from decimal import Decimal
from django.db.models import Sum
from users.models import CustomUser
from tenants.models import TenantManager

class Day(models.Model):
    objects = TenantManager()
    staff = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, related_name='resturant_days')
    waiters = models.ManyToManyField(CustomUser, related_name='waiter_days')  # Changed to ManyToManyField
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='days')
    start_amount = models.DecimalField(max_digits=15, decimal_places=2)
    end_amount = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    start = models.BooleanField(default=True)
    end = models.BooleanField(default=False)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    no_of_sales = models.PositiveIntegerField(default=0)
    date = models.DateTimeField(auto_now_add=True)
    approved = models.BooleanField(default=False)

    def end_day(self):
        total_sales = self.sale_set.aggregate(total=Sum('total'))['total'] or Decimal('0.00')
        self.end_amount = total_sales
        self.end_time = timezone.now().time()
        self.save()

    def __str__(self):
        return f"Day by {self.staff} - started by {self.start_time}"

class Table(models.Model):
    objects = TenantManager()
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='tables')
    name = models.CharField(max_length=50)
    capacity = models.PositiveIntegerField()
    is_available = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['tenant', 'name'], name='uniq_table_name_per_tenant'),
        ]

    def __str__(self):
        return self.name

# ===================FOOD==========================================================================================================================

class Unit(models.Model):
    objects = TenantManager()
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='units')
    name = models.CharField(max_length=100)
    abbreviation = models.CharField(max_length=50)
    description = models.TextField()
    date = models.DateTimeField(auto_now_add=True, null=True)
    updated = models.DateTimeField(auto_now=True, null=True)
    def __str__(self):
        return self.name

class Stock(models.Model):
    objects = TenantManager()
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='stocks')
    name = models.CharField(max_length=100)
    image = models.ImageField(upload_to='stock_images', null=True, blank=True)
    quantity = models.PositiveIntegerField()
    unit = models.ForeignKey(Unit, on_delete=models.CASCADE, related_name='unit_stocks')
    description = models.TextField()
    reorder_level = models.PositiveIntegerField()
    date = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.name} ({self.unit.name})'

class Purchase(models.Model):
    objects = TenantManager()
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='purchases')
    stock = models.ForeignKey(Stock, on_delete=models.CASCADE, related_name='purchases')
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    total_price = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    purchased_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, related_name='purchases')
    supplier_name = models.CharField(max_length=255)
    purchase_date = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        # Automatically calculate total price before saving
        self.total_price = self.quantity * self.unit_price
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.stock.name} - {self.quantity} units from {self.supplier_name}"

class IngredientUnitConvertion(models.Model):
    objects = TenantManager()
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='ingredient_unit_conversions')
    ingredient = models.ForeignKey(Stock, on_delete=models.CASCADE, related_name='ingredient_unit_conversions')
    unit1 = models.ForeignKey(Unit, on_delete=models.CASCADE, related_name='unit_1')
    unit2 = models.ForeignKey(Unit, on_delete=models.CASCADE, related_name='unit_2')
    quantity = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.ingredient.name} - {self.unit1.name} to {self.unit2.name} ({self.quantity})"

class Category(models.Model):
    objects = TenantManager()
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='categories')
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=50, null=True)
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

class Menu(models.Model):
    objects = TenantManager()
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='menu_items')
    staff = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, related_name='restaurant_inventories')
    name = models.CharField(max_length=100)
    main_category = models.CharField(max_length=100, choices=[('Food', 'Food'), ('Drink', 'Drink')], default='Food')
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='restaurant_category')
    date = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name} - {self.category.name} items"

    def is_in_stock(self):
        return self.category is not None  # Or define a proper stock check
    
    def cost(self):
        from .manage_ingredient import calculate_menu_cost
        return calculate_menu_cost(self)

class Recipe(models.Model):
    objects = TenantManager()
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='recipes')
    menu = models.ForeignKey(Menu, on_delete=models.CASCADE, related_name='restaurant_recipes')
    ingredients = models.ManyToManyField(Stock, through='RecipeIngredient', related_name='recipes')
    description = models.TextField(null=True, blank=True)
    date = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Recipe for {self.menu.name}"

class RecipeIngredient(models.Model):
    objects = TenantManager()
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='recipe_ingredients')
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name='recipe_ingredients')
    ingredient = models.ForeignKey(Stock, on_delete=models.CASCADE, related_name='ingredient_recipes')
    quantity = models.PositiveIntegerField()
    unit = models.ForeignKey(Unit, on_delete=models.CASCADE, related_name='unit_recipes')

    def __str__(self):
        return f"{self.ingredient.name} - {self.quantity} {self.unit.name}"



# ===================/FOOD==========================================================================================================================

class Sale(models.Model):
    objects = TenantManager()
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='sales')
    type = models.CharField(max_length=100, default='Dine In', choices=[('Take Away', 'Take Away'), ('Dine In', 'Dine In')])
    table_no = models.ForeignKey(Table, null=True, on_delete=models.SET_NULL, related_name="table")
    table_code = models.CharField(max_length=100, null=True, blank=True)
    cashier = models.ForeignKey(CustomUser, null=True, on_delete=models.SET_NULL, related_name="resturant_sale")  # Who handled the sale
    day = models.ForeignKey(Day, on_delete=models.CASCADE)
    total = models.DecimalField(max_digits=15, decimal_places=2)  # Total amount for the sale
    completed = models.BooleanField(default=False)
    date = models.DateTimeField(auto_now_add=True)  # When the sale occurred
    waiter = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, related_name="resturant_waiter")
    approved = models.BooleanField(default=False)
    paid = models.BooleanField(default=False)
    done = models.BooleanField(default=False)
    is_deleted = models.BooleanField(default=False)  # Soft delete flag
    discount = models.DecimalField(max_digits=15, decimal_places=2, default=0)  # Discount field
    is_complimentary = models.BooleanField(default=False)  # Complimentary flag



    def __str__(self):
        return f"Sale #{self.id} by {self.cashier}"
    
    def __str__(self):
        return f"Sale #{self.id}"

    def calculate_total(self):
        items_total = self.resturant_items.aggregate(total=Sum('total'))['total'] or Decimal('0.00')
        self.total = items_total - self.discount
        self.save()

class SaleItem(models.Model):
    objects = TenantManager()
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='sale_items')
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="resturant_items")  # Reference to the sale
    product = models.ForeignKey(Menu, on_delete=models.CASCADE, related_name="resturant_product")  # The product being sold
    quantity = models.PositiveIntegerField()  # Quantity sold
    price = models.DecimalField(max_digits=10, decimal_places=2)  # Price per unit
    total = models.DecimalField(max_digits=10, decimal_places=2)  # Total price for this line item (price * quantity)
    is_complimentary = models.BooleanField(default=False)  # Complimentary flag


    def __str__(self):
        return f"{self.product.name} x{self.quantity} in Sale #{self.sale.id}"


class Receipt(models.Model):
    objects = TenantManager()
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='receipts')
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE)
    receipt_number = models.CharField(max_length=20, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def tenant_receipt_number(self):
        """Display form of the receipt number scoped to its tenant."""
        return self.receipt_number

class SaleDiscount(models.Model):
    objects = TenantManager()
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='sale_discounts')
    cashier = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, related_name='resturant_discounts')
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name='discounts')
    proposed_discount = models.DecimalField(max_digits=10, decimal_places=2)
    approved = models.BooleanField(default=False)
    approved_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, blank=True, related_name='resturant_approver')

class SaleItemDiscount(models.Model):
    objects = TenantManager()
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='sale_item_discounts')
    cashier = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, related_name='resturant_saleitem_discounts')
    sale = models.ForeignKey(SaleItem, on_delete=models.CASCADE, related_name='resturant_discounts')
    proposed_discount = models.DecimalField(max_digits=10, decimal_places=2)
    approved = models.BooleanField(default=False)
    approved_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, blank=True, related_name='resturant_saleitem_approver')

# models.py
from django.db import models

class Payment(models.Model):
    objects = TenantManager()
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, null=True, blank=True, related_name='payments')
    PAYMENT_CHOICES = [
        ('cash', 'Cash'),
        ('transfer', 'Transfer'),
        ('card', 'Card'),
    ]
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name='resturant_payments')
    cashier = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, related_name='resturant_cashier_payments')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_type = models.CharField(max_length=10, choices=PAYMENT_CHOICES)
    paid_by = models.CharField(max_length=100)
    date = models.DateTimeField(auto_now_add=True)
    payment_id = models.CharField(max_length=100, unique=True, null=True, blank=True)

    def __str__(self):
        return f"{self.cashier} - {self.amount} ({self.payment_type})"

