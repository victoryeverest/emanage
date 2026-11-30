"""Set up one business on this machine (single-tenant local edition).

Usage:
    python manage.py bootstrap_local --business "My Restaurant" \
        --manager alice --password 'StrongPass#1'

Creates the business, its first manager account and the starter data
(units, categories, a dining-table set and the first trading day) so the
POS is ready to use. Run it once; afterwards the manager creates staff
accounts inside the app.
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from Resturant.models import Category, Day, Table, Unit
from tenants.models import Tenant
from users.models import CustomUser

STARTER_UNITS = [
    ('piece', 'pcs'),
    ('kilogram', 'kg'),
    ('litre', 'l'),
    ('pack', 'pack'),
    ('crate', 'crate'),
]

STARTER_CATEGORIES = ['Food', 'Drinks', 'Desserts']

STARTER_TABLES = [('Table 1', 4), ('Table 2', 4), ('Table 3', 4), ('Table 4', 4), ('Table 5', 8), ('Table 6', 8)]


class Command(BaseCommand):
    help = 'Create the first (and only) business plus its manager account for local use.'

    def add_arguments(self, parser):
        parser.add_argument('--business', required=True, help='Business name, e.g. "Mama\'s Kitchen"')
        parser.add_argument('--manager', required=True, help='Login username for the manager')
        parser.add_argument('--password', required=True, help='Password for the manager account')
        parser.add_argument('--email', default='', help='Optional manager email')
        parser.add_argument('--phone', default='', help='Optional manager phone number')
        parser.add_argument('--reset', action='store_true',
                            help='Delete all existing data first (DESTRUCTIVE - wipes all businesses)')

    @transaction.atomic
    def handle(self, *args, **options):
        if options['reset']:
            CustomUser.objects.filter(is_superuser=False).delete()
            Tenant.objects.all().delete()
            self.stdout.write(self.style.WARNING('Existing data deleted (--reset).'))

        if Tenant.objects.exists():
            raise CommandError(
                'A business already exists on this machine. This local edition holds a single '
                'business; to start over run again with --reset (this deletes all data).'
            )

        tenant = Tenant.objects.create(name=options['business'])

        manager = CustomUser.objects.create_user(
            username=options['manager'],
            password=options['password'],
            tenant=tenant,
            role='Manager',
            section='restaurant',
            level=3,
            email=options['email'] or '',
            phone=options['phone'] or '',
        )

        from django.utils import timezone
        Day.objects.create(
            staff=manager, start_amount=0, tenant=tenant,
            start_time=timezone.now().time(), no_of_sales=0,
        )
        for name, abbr in STARTER_UNITS:
            Unit.objects.create(name=name, abbreviation=abbr, tenant=tenant)
        for name in STARTER_CATEGORIES:
            Category.objects.create(name=name, tenant=tenant)
        for name, capacity in STARTER_TABLES:
            Table.objects.create(name=name, capacity=capacity, tenant=tenant)

        self.stdout.write(self.style.SUCCESS(
            f'Business "{tenant.name}" is ready. Sign in as "{manager.username}" and add your '
            f'menu, stock and staff from the in-app management pages.'
        ))
