"""Seed the database with a realistic demo restaurant for demos and testing.

Usage:
    python manage.py seed_demo

Creates tenant "Lekki Lounge & Grill" with staff, menu, tables, stock,
and a day of trading history so every screen has believable data.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from Resturant.models import (
    Category, Day, Menu, Payment, Receipt, Sale, SaleItem, SaleDiscount,
    SaleItemDiscount, Stock, Table, Unit,
)
from tenants.models import Tenant
from users.models import CustomUser


BUSINESS_NAME = 'Lekki Lounge & Grill'
DEMO_PASSWORD = 'demo1234'

MENU = [
    # (category, name, main_category, price)
    ('Starters', 'Peppered Snail Bites', 'Food', 5500),
    ('Starters', 'Asun (Spicy Goat Meat)', 'Food', 6500),
    ('Starters', 'Plantain & Peppered Beef Skewers', 'Food', 5000),
    ('Starters', 'Fish Rolls (4 pcs)', 'Food', 3500),
    ('Main Course', 'Jollof Rice with Grilled Chicken', 'Food', 9500),
    ('Main Course', 'Egusi Soup & Pounded Yam', 'Food', 10500),
    ('Main Course', 'Ofada Rice & Ayamase Sauce', 'Food', 9000),
    ('Main Course', 'Suya Platter with Onions', 'Food', 11000),
    ('Main Course', 'Seafood Okra Soup', 'Food', 13500),
    ('Sides', 'Fried Plantain (Dodo)', 'Food', 2500),
    ('Sides', 'Moi Moi', 'Food', 2000),
    ('Sides', 'Coconut Rice', 'Food', 7000),
    ('Drinks', 'Chapman (Signature)', 'Drink', 4000),
    ('Drinks', 'Fresh Palm Wine', 'Drink', 3500),
    ('Drinks', 'Zobo Drink', 'Drink', 2000),
    ('Drinks', 'Bottled Water', 'Drink', 800),
    ('Drinks', 'Nigerian Beer (Star)', 'Drink', 2500),
    ('Desserts', 'Puff Puff (6 pcs)', 'Food', 1500),
    ('Desserts', 'Coconut Candy Ice Cream', 'Food', 3000),
]

STOCK = [
    # (name, unit, quantity, reorder_level, description)
    ('Long Grain Rice', 'kilogram', 120, 40, 'Premium parboiled rice'),
    ('Chicken (Whole)', 'piece', 60, 20, 'Frozen whole chicken'),
    ('Goat Meat', 'kilogram', 45, 15, 'Fresh goat meat'),
    ('Beef (Bone-in)', 'kilogram', 50, 20, 'Fresh bone-in beef'),
    ('Vegetable Oil', 'litre', 80, 30, 'Refined cooking oil'),
    ('Tomatoes', 'kilogram', 35, 10, 'Fresh tomatoes'),
    ('Onions', 'kilogram', 40, 10, 'Fresh onions'),
    ('Peppers (Ata Rodo)', 'kilogram', 25, 8, 'Scotch bonnet peppers'),
    ('Plantain', 'kilogram', 55, 20, 'Ripe plantain'),
    ('Catfish (Fresh)', 'piece', 30, 10, 'Fresh farm catfish'),
    ('Pounded Yam Flour', 'kilogram', 45, 15, 'Processed yam flour'),
    ('Palm Wine', 'litre', 40, 10, 'Fresh tapped palm wine'),
]


class Command(BaseCommand):
    help = 'Seed the database with demo data for one restaurant business.'

    def handle(self, *args, **options):
        # Reset the demo dataset completely (this command is for demo/test databases)
        Day.objects.all().delete()
        Sale.objects.all().delete()
        SaleItem.objects.all().delete()
        Payment.objects.all().delete()
        Receipt.objects.all().delete()
        SaleDiscount.objects.all().delete()
        SaleItemDiscount.objects.all().delete()
        Menu.objects.all().delete()
        Category.objects.all().delete()
        Stock.objects.all().delete()
        Unit.objects.all().delete()
        Table.objects.all().delete()
        # Demo staff accounts (and any test tenants created via signup)
        CustomUser.objects.filter(is_superuser=False).delete()
        Tenant.objects.all().delete()

        tenant = Tenant.objects.create(name=BUSINESS_NAME)

        manager, _ = CustomUser.objects.get_or_create(
            username='manager',
            defaults=dict(
                tenant=tenant, role='Manager', section='restaurant', level=3,
                phone='08031234567', email='manager@lekkilounge.ng',
                description='Demo business owner',
            ),
        )
        manager.set_password(DEMO_PASSWORD)
        manager.save()

        cashier, _ = CustomUser.objects.get_or_create(
            username='cashier',
            defaults=dict(
                tenant=tenant, role='Cashier', section='restaurant', level=1,
                phone='08032345678', email='cashier@lekkilounge.ng',
                description='Demo cashier',
            ),
        )
        cashier.set_password(DEMO_PASSWORD)
        cashier.save()

        waiters = []
        for i, (name, phone) in enumerate(
            [('tunde', '08033456789'), ('amaka', '08034567890')], start=1
        ):
            w, _ = CustomUser.objects.get_or_create(
                username=name,
                defaults=dict(
                    tenant=tenant, role='Waiter', section='restaurant', level=1,
                    phone=phone, email=f'{name}@lekkilounge.ng',
                    description='Demo waiter',
                ),
            )
            w.set_password(DEMO_PASSWORD)
            w.save()
            waiters.append(w)

        # Categories and menu
        cats = {}
        for cat_name in ['Starters', 'Main Course', 'Sides', 'Drinks', 'Desserts']:
            cats[cat_name] = Category.objects.create(
                name=cat_name, slug=cat_name.lower().replace(' ', '-'), tenant=tenant
            )

        menu_by_name = {}
        for cat_name, item_name, main_cat, price in MENU:
            m = Menu.objects.create(
                staff=manager, name=item_name, main_category=main_cat,
                description=f'Delicious {item_name.lower()} prepared fresh daily.',
                price=price, category=cats[cat_name], tenant=tenant,
            )
            menu_by_name[item_name] = m

        # Tables
        for i in range(1, 9):
            Table.objects.create(name=f'Table {i}', capacity=4 if i < 7 else 8, tenant=tenant)

        # Units and stock
        units = {}
        for unit_name, abbr in [
            ('kilogram', 'kg'), ('litre', 'L'), ('piece', 'pc'), ('gram', 'g')
        ]:
            units[unit_name] = Unit.objects.create(
                name=unit_name, abbreviation=abbr, tenant=tenant,
                description=f'Standard {unit_name} measurement unit.'
            )

        for name, unit, qty, reorder, desc in STOCK:
            Stock.objects.create(
                name=name, unit=units[unit], quantity=qty,
                reorder_level=reorder, description=desc, tenant=tenant
            )

        # One active trading day started by the cashier
        now = timezone.now()
        day = Day.objects.create(
            staff=cashier, start_amount=50000, tenant=tenant,
            start_time=now.time(), no_of_sales=0,
        )
        day.waiters.set(waiters)
        day.save()

        # Trading history: paid, completed sales with receipts and payments
        history = [
            ('Jollof Rice with Grilled Chicken', 2, 'Chapman (Signature)', 2,
             'Main Course', 'cash', 10),
            ('Asun (Spicy Goat Meat)', 1, 'Suya Platter with Onions', 1,
             'Starters', 'transfer', 10),
            ('Seafood Okra Soup', 1, 'Fresh Palm Wine', 2,
             'Main Course', 'card', 9),
            ('Egusi Soup & Pounded Yam', 2, 'Zobo Drink', 3,
             'Main Course', 'cash', 8),
            ('Ofada Rice & Ayamase Sauce', 1, 'Nigerian Beer (Star)', 2,
             'Main Course', 'cash', 7),
        ]
        n = 0
        for items in history:
            n += 1
            main_name, main_qty, drink_name, drink_qty, main_cat, pay_type, hours_ago = items
            sale = Sale.objects.create(
                type='Dine In', table_no=Table.objects.get(name=f'Table {n}'),
                table_code=f'T{n}', cashier=cashier, day=day, tenant=tenant,
                total=0, completed=True, waiter=waiters[n % 2],
                approved=True, paid=True, done=True,
                date=now - timedelta(hours=hours_ago),
            )
            total = 0
            for name, qty in [(main_name, main_qty), (drink_name, drink_qty)]:
                m = menu_by_name[name]
                line = m.price * qty
                total += line
                SaleItem.objects.create(
                    sale=sale, product=m, quantity=qty,
                    price=m.price, total=line, tenant=tenant,
                )
            sale.total = total
            sale.save()
            Payment.objects.create(
                sale=sale, cashier=cashier, amount=total,
                payment_type=pay_type, paid_by='Walk-in customer', tenant=tenant,
            )
            Receipt.objects.create(sale=sale, receipt_number=f'LLG-{n:06d}', tenant=tenant)

        self.stdout.write(self.style.SUCCESS(
            f'Demo data seeded for "{BUSINESS_NAME}".\n'
            f'  Owner/Manager : manager / {DEMO_PASSWORD}\n'
            f'  Cashier       : cashier / {DEMO_PASSWORD}\n'
            f'  Waiters       : tunde, amaka / {DEMO_PASSWORD}\n'
            f'  {len(MENU)} menu items, {len(STOCK)} stock items, 8 tables, '
            f'{n} historical sales.\n'
            f'An active trading day has been started by the cashier.'
        ))
