from django.contrib import admin
from .models import Menu, Sale, SaleItem, Receipt, SaleDiscount, SaleItemDiscount, Day, Category, Payment, Table, Stock, Recipe, RecipeIngredient,Unit, IngredientUnitConvertion, Unit

admin.site.register(Table)
admin.site.register(Unit)
admin.site.register(IngredientUnitConvertion)

from django.contrib import admin
from .models import Stock, Category, Menu, Recipe, RecipeIngredient

@admin.register(Stock)
class StockAdmin(admin.ModelAdmin):
    list_display = ('name', 'quantity', 'unit', 'reorder_level', 'updated')
    search_fields = ('name', 'description')
    list_filter = ('updated',)
    ordering = ('name',)

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'date')
    search_fields = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}

@admin.register(Menu)
class MenuAdmin(admin.ModelAdmin):
    list_display = ('name', 'main_category', 'price', 'category', 'updated')
    search_fields = ('name', 'description')
    list_filter = ('main_category', 'updated', 'category')
    ordering = ('name',)

class RecipeIngredientItemInline(admin.TabularInline):
    model = RecipeIngredient
    extra = 1
    fields = ('ingredient', 'quantity', 'unit')

@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
    list_display = ('menu', 'date', 'updated')
    search_fields = ('menu__name',)
    list_filter = ('date', 'updated')
    inlines = [RecipeIngredientItemInline]


class SaleItemInline(admin.TabularInline):
    model = SaleItem
    extra = 1
    fields = ('product', 'quantity', 'price', 'total')
    readonly_fields = ('total',)

@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    list_display = ('id', 'cashier', 'total', 'date')
    list_filter = ('date', 'cashier__username')
    search_fields = ('cashier__username', 'id')
    ordering = ('-date',)
    inlines = [SaleItemInline]

@admin.register(SaleItem)
class SaleItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'sale', 'product', 'quantity', 'price', 'total')
    list_filter = ('sale__date', 'product__name')
    search_fields = ('sale__id', 'product__name')
    ordering = ('-sale__date',)

@admin.register(Receipt)
class ReceiptAdmin(admin.ModelAdmin):
    list_display = ('receipt_number', 'sale', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('receipt_number', 'sale__id')
    ordering = ('-created_at',)

@admin.register(SaleDiscount)
class SaleDiscountAdmin(admin.ModelAdmin):
    list_display = ('sale', 'cashier', 'proposed_discount', 'approved', 'approved_by')
    list_filter = ('approved', 'cashier__username', 'sale__date')
    search_fields = ('sale__id', 'cashier__username')
    ordering = ('-sale__date',)

@admin.register(SaleItemDiscount)
class SaleItemDiscountAdmin(admin.ModelAdmin):
    list_display = ('sale', 'cashier', 'proposed_discount', 'approved', 'approved_by')
    list_filter = ('approved', 'cashier__username', 'sale__sale__date')
    search_fields = ('sale__sale__id', 'cashier__username')
    ordering = ('-sale__sale__date',)

@admin.register(Day)
class DayAdmin(admin.ModelAdmin):
    list_display = ('staff', 'start_amount', 'end_amount', 'start_time', 'end_time', 'no_of_sales', 'date')
    list_filter = ('staff', 'date')
    search_fields = ('staff__username', 'start_amount', 'end_amount')


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('sale', 'cashier', 'amount', 'payment_type', 'paid_by', 'date', 'payment_id')
    list_filter = ('payment_type', 'date', 'cashier__username')
    search_fields = ('sale__id', 'cashier__username', 'payment_id')
    ordering = ('-date',)

