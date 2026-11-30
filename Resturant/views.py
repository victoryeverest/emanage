
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.http import JsonResponse
from django.utils.text import slugify
import logging

from django.db import transaction

from .models import Menu, Category, Receipt

logger = logging.getLogger(__name__)


def is_manager(request):
    """Managers (and above) administer menu, inventory, staff and reports."""
    return (
        request.user.is_superuser
        or request.user.level >= 3
        or request.user.role in ('Manager', 'General Manager', 'CEO', 'IT Manager', 'Accountant')
    )


def is_cashier_or_manager(request):
    """Only cashiers and managers handle payments."""
    return is_manager(request) or request.user.role == 'Cashier'
from .forms import MenuForm, StartDayForm, EndDayForm, CategoryForm
from users.models import CustomUser
from .models import Day

from .forms import StartDayForm

@login_required
def start_day(request):
    # Check if there is any day that has not ended
    unfinished_day = Day.objects.filter(staff=request.user, end=False).first()
    if unfinished_day:
        return redirect('resturant_cashier')

    if request.method == 'POST':
        form = StartDayForm(request.POST)
        if form.is_valid():
            day = form.save(commit=False)  # Save Day instance without committing yet
            day.staff = request.user
            day.tenant = request.user.tenant
            day.start_time = datetime.now().time()
            day.save()  # Save the Day instance first
            
            # Now save the many-to-many relationship
            waiters = form.cleaned_data.get('waiters')
            if waiters:
                day.waiters.set(waiters)  # Assign the selected waiters to the Day instance
            return redirect('resturant_cashier')
    else:
        form = StartDayForm()

    return render(request, 'resturant/start_day.html', {'form': form})

from .models import Table
@login_required
def waiter(request):
    # Check if there is any day that has not ended
    unfinished_day = Day.objects.filter(waiters=request.user, end=False).first()  # Updated here
    last_sale = Sale.objects.filter(waiter=request.user, type='Dine In' ,day=unfinished_day, completed=True, done=False).last()
    if not unfinished_day:
        return redirect('resturant_start_day')  # Redirect to the start day view if no day has started

    items = Menu.objects.all()
    category = Category.objects.all()
    table = Table.objects.all()
    context = {
        'last_sale':last_sale,
        'items': items,
        'category': category,
        'table': table
    }
    return render(request, 'resturant/pos.html', context)

from itertools import groupby
from operator import itemgetter

@login_required
def cashier(request):
    # Check if there is any day that has not ended
    unfinished_day = Day.objects.filter(staff=request.user, end=False).first()
    if not unfinished_day:
        return redirect('resturant_start_day')

    # Filter sales for the selected waiters
    pending_TA = Sale.objects.filter(
        day=unfinished_day, 
        waiter__in=unfinished_day.waiters.all(), 
        completed=True, 
        done=False, 
        is_deleted=False,
        type='Take Away'
    ).order_by('-date')

    orders = Sale.objects.filter(
        day=unfinished_day, 
        waiter__in=unfinished_day.waiters.all(), 
        completed=True, 
        done=False, 
        is_deleted=False,
        type='Dine In'
    ).all().values(
        'id', 'waiter', 'type', 'table_no__name', 'table_code', 'total', 'paid', 'approved'
    )
    # Group orders by table_code and then by type
    grouped_orders = {}
    sorted_orders = sorted(orders, key=lambda x: (x['table_code'] or '', x['type'] or ''))

    for table_code, table_group in groupby(sorted_orders, key=itemgetter('table_code')):
        grouped_orders[table_code] = {}
        for order_type, type_group in groupby(sorted(table_group, key=itemgetter('type')), key=itemgetter('type')):
            grouped_orders[table_code][order_type] = list(type_group)

    context = {
        'TAorders': pending_TA,
        'grouped_orders': grouped_orders
    }
    return render(request, 'resturant/cashier.html', context)

from django.db.models import Sum

def get_table_receipt(request, table_code):
    # Fetch orders for the given table code
    orders = Sale.objects.filter(table_code=table_code).prefetch_related('resturant_items')

    # Construct the response
    orders_data = []
    for order in orders:
        # Fetch sale items for the order
        items = order.resturant_items.values(
            'product__name', 'quantity', 'price', 'total'
        )
        orders_data.append({
            'id': order.id,
            'waiter__username': order.waiter.username,
            'table_no__name': order.table_no.name if order.table_no else "Take Away",
            'total': order.total,
            'paid': order.paid,
            'items': list(items),
        })

    total_amount = orders.aggregate(total=Sum('total'))['total'] or 0

    return JsonResponse({
        'table_code': table_code,
        'orders': orders_data,
        'total_amount': total_amount,
    })


from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.http import JsonResponse
from .models import Sale, Payment
from decimal import Decimal
from .manage_ingredient import subtract_ingredients_for_menu
from django.views.decorators.http import require_POST
# View to process payment
@require_POST
@login_required
def process_payment(request):
    # Only cashiers and managers may record payments
    if not is_cashier_or_manager(request):
        return JsonResponse({'success': False, 'error': 'Not allowed.'}, status=403)

    sale_id = request.POST.get('sale_id')
    amount_raw = request.POST.get('amount')
    payment_type = request.POST.get('payment_type')
    paid_by = (request.POST.get('paid_by') or '').strip()

    if not (sale_id and amount_raw and payment_type and paid_by):
        return JsonResponse({'success': False, 'error': 'Missing required fields'}, status=400)
    if payment_type not in ('cash', 'transfer', 'card'):
        return JsonResponse({'success': False, 'error': 'Invalid payment type.'}, status=400)
    try:
        amount = Decimal(amount_raw)
    except Exception:
        return JsonResponse({'success': False, 'error': 'Invalid amount.'}, status=400)
    if amount <= 0:
        return JsonResponse({'success': False, 'error': 'Amount must be greater than zero.'}, status=400)

    try:
        sale_id_int = int(sale_id)
    except (TypeError, ValueError):
        return JsonResponse({'success': False, 'error': 'Invalid sale reference.'}, status=400)

    try:
        with transaction.atomic():
            sale = get_object_or_404(Sale.objects.select_for_update(), id=sale_id_int)
            if sale.paid:
                return JsonResponse({'success': False, 'error': 'This sale is already fully paid.'}, status=400)

            payment = Payment.objects.create(
                sale=sale,
                cashier=request.user,
                amount=amount,
                payment_type=payment_type,
                paid_by=paid_by,
                tenant=sale.tenant,
            )

            # The sale only counts as paid once the payments cover the total
            paid_so_far = Payment.objects.filter(sale=sale).aggregate(
                s=Sum('amount'))['s'] or Decimal('0.00')
            if paid_so_far >= sale.total:
                sale.paid = True
                sale.save(update_fields=['paid'])
                # Sequential, tenant-scoped receipt number (auditable)
                prefix = (sale.tenant.slug[:3].upper() + '-') if sale.tenant else 'RC-'
                n = Receipt.objects.filter(receipt_number__startswith=prefix).count() + 1
                Receipt.objects.create(
                    sale=sale, receipt_number=f'{prefix}{n:06d}', tenant=sale.tenant)

        # Best-effort stock deduction after the payment is safely committed
        try:
            if sale.paid:
                for order in sale.resturant_items.all():
                    subtract_ingredients_for_menu(order.product.id, order.quantity)
        except Exception:
            logger.warning('Stock deduction failed for sale %s', sale_id, exc_info=True)

        return JsonResponse({'success': True, 'message': 'Payment processed successfully!'})
    except Http404:
        return JsonResponse({'success': False, 'error': 'Sale not found.'}, status=404)
    except Exception:
        logger.exception('process_payment failed')
        return JsonResponse({'success': False, 'error': 'Payment could not be processed.'}, status=500)

@require_POST
@login_required
def approve_order(request):
    if not is_cashier_or_manager(request):
        return JsonResponse({'success': False, 'error': 'Not allowed.'}, status=403)
    try:
        sale_id = request.POST.get('Asale_id')

        # Ensure all required fields are present
        if not (sale_id):
            return JsonResponse({'success': False, 'error': 'Missing required fields'}, status=400)

        sale = get_object_or_404(Sale, id=sale_id)
        sale.cashier = request.user
        sale.approved = True
        # Mark the sale as paid
        sale.save()

        return JsonResponse({'success': True, 'message': 'Payment processed successfully!'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)

@require_POST
@login_required
def sale_done(request):
    try:
        sale_id = request.POST.get('Asale_id')

        # Ensure all required fields are present
        if not (sale_id):
            return JsonResponse({'success': False, 'error': 'Missing required fields'}, status=400)

        sale = get_object_or_404(Sale, id=sale_id)
        sale.done = True
        # Mark the sale as paid
        sale.save()

        return JsonResponse({'success': True, 'message': ' successfully!'})
    except Exception:
        logger.exception('approve_order failed')
        return JsonResponse({'success': False, 'error': 'Request failed.'}, status=500)


@login_required
def add_menu(request):
    # Check if the user has an associated staff profile
    try:
        user = request.user
    except AttributeError:
        messages.error(request, "You don't have permission to upload menu.")
        return redirect('resturant_menu_list')

    if not is_manager(request):
        return JsonResponse({'success': False, 'message': 'Only managers can edit the menu.'}, status=403)
    if request.method == "POST":
        form = MenuForm(request.POST, request.FILES)
        if form.is_valid():
            # Save the form but don't commit to the database yet
            menu_item = form.save(commit=False)
            # Associate the logged-in staff and business with the menu
            menu_item.staff = user
            menu_item.tenant = user.tenant
            menu_item.save()
            messages.success(request, "Menu item added successfully!")
            return redirect('resturant_menu_list')
    else:
        form = MenuForm()

    return render(request, 'resturant/menu/add.html', {'form': form, 'name':'Menu'})

@login_required
def create_category(request):
    if not is_manager(request):
        return JsonResponse({'success': False, 'message': 'Only managers can edit categories.'}, status=403)
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            form.instance.slug = '_'.join(form.cleaned_data['name'].split())
            form.instance.tenant = request.user.tenant
            form.save()
            return redirect('resturant_menu_categorry')
    else:
        form = CategoryForm()
    return render(request, 'resturant/menu/add.html', {'form': form, 'name':'Category'})

def menu_list(request):
    items = Menu.objects.all().order_by('-date')
    return render(request, 'resturant/menu/list.html', {'items': items})


# Update Menu View
@login_required
def update_menu(request, pk):
    if not is_manager(request):
        return JsonResponse({'success': False, 'message': 'Only managers can edit the menu.'}, status=403)
    item = get_object_or_404(Menu, pk=pk)
    if request.method == "POST":
        form = MenuForm(request.POST, instance=item)
        if form.is_valid():
            form.save()
            # Respond to AJAX request with success message
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({"success": True, "message": "Menu item updated successfully!"})
            messages.success(request, "Menu item updated successfully!")
            return redirect('resturant_menu_list')
        else:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({"success": False, "errors": form.errors})
    else:
        form = MenuForm(instance=item)
    return render(request, 'resturant/menu/update_menu.html', {'form': form, 'item':item})


# Delete Menu View
@login_required
def delete_menu(request, pk):
    if not is_manager(request):
        return JsonResponse({'success': False, 'message': 'Only managers can edit the menu.'}, status=403)
    item = get_object_or_404(Menu, pk=pk)
    if request.method == "POST":
        item.delete()
        # Respond to AJAX request with success message
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({"success": True, "message": "Menu item deleted successfully!"})
        messages.success(request, "Menu item deleted successfully!")
        return redirect('resturant_menu_list')
    return render(request, 'resturant/menu/delete_menu.html', {'item': item})


from django.http import JsonResponse
from .models import Sale, SaleItem, Menu

@login_required
@require_POST
def create_sale(request):
    unfinished_day = (
        Day.objects.filter(staff=request.user, end=False).last()
        if request.user.role == 'Cashier'
        else Day.objects.filter(end=False).last()
    )
    if not unfinished_day:
        return JsonResponse(
            {'status': 'error', 'message': 'No active trading day. Please start the day first.'},
            status=400)

    try:
        # Never trust the client total: the cart is rebuilt server-side
        total_amount = Decimal(request.POST.get('total_amount') or '0')
    except Exception:
        total_amount = Decimal('0.00')
    if total_amount < 0:
        return JsonResponse({'status': 'error', 'message': 'Invalid amount.'}, status=400)

    sale = Sale.objects.create(
        waiter=request.user,
        cashier=unfinished_day.staff,
        total=total_amount,
        day=unfinished_day,
        tenant=unfinished_day.tenant or request.user.tenant,
    )
    return JsonResponse({'status': 'success', 'sale_id': sale.id})


from django.db.models import F
@login_required
def update_item_quantity(request):
    if request.method == 'POST':
        item_id = request.POST.get('item_id')
        new_quantity = int(request.POST.get('new_quantity'))

        try:
            item = Menu.objects.get(id=item_id)
            item.quantity = new_quantity
            item.save()
            return JsonResponse({'status': 'success', 'message': 'Item quantity updated successfully!'})
        except Menu.DoesNotExist:
            return JsonResponse({'status': 'error', 'message': 'Item not found.'})
    return JsonResponse({'status': 'error', 'message': 'Invalid request method.'})

@login_required
@require_POST
def add_sale_item(request):
    sale_id = request.POST.get('sale_id')
    product_id = request.POST.get('product_id')
    quantity_raw = request.POST.get('quantity', '1')

    if not (sale_id and product_id):
        return JsonResponse({'status': 'error', 'message': 'Missing sale or product.'}, status=400)
    try:
        quantity = int(quantity_raw)
    except (TypeError, ValueError):
        return JsonResponse({'status': 'error', 'message': 'Invalid quantity.'}, status=400)
    if not 1 <= quantity <= 999:
        return JsonResponse({'status': 'error', 'message': 'Quantity must be between 1 and 999.'}, status=400)

    try:
        with transaction.atomic():
            sale = Sale.objects.get(id=sale_id)
            product = Menu.objects.get(id=product_id)
            if SaleItem.objects.filter(sale=sale, product=product).exists():
                return JsonResponse({
                    'status': 'success',
                    'message': 'Item already exists in the cart!',
                    'sale_item_id': sale.resturant_items.filter(product=product).last().id,
                    'updated_sale_total': float(sale.total),
                })

            # The price ALWAYS comes from the server-side menu, never the client
            sale_item = SaleItem.objects.create(
                sale=sale,
                product=product,
                quantity=quantity,
                price=product.price,
                total=product.price * quantity,
                tenant=sale.tenant,
            )

            updated_total = SaleItem.objects.filter(sale=sale).aggregate(
                total_sum=Sum('total'))['total_sum'] or 0
            sale.total = updated_total
            sale.save(update_fields=['total'])
            sale.refresh_from_db()

        return JsonResponse({
            'status': 'success',
            'message': 'Item added to the cart!',
            'sale_item_id': sale_item.id,
            'updated_sale_total': float(sale.total),
        })
    except (Sale.DoesNotExist, Menu.DoesNotExist):
        return JsonResponse({'status': 'error', 'message': 'Sale or product not found.'}, status=404)
    

@login_required
@require_POST
def delete_sale_item(request):
    sale_id = request.POST.get('sale_id')
    product_id = request.POST.get('product_id')
    try:
        with transaction.atomic():
            # Resolve the parent sale first so tenant scoping applies
            sale = Sale.objects.get(id=sale_id)
            sale_item = sale.resturant_items.filter(product_id=product_id).last()
            if not sale_item:
                raise SaleItem.DoesNotExist
            sale_item.delete()

            updated_total = sale.resturant_items.aggregate(
                total=Sum('total'))['total'] or 0
            sale.total = updated_total
            sale.save(update_fields=['total'])

        return JsonResponse({'success': True, 'message': 'Sale item deleted successfully.'})
    except Sale.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'Sale not found.'}, status=404)
    except SaleItem.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'Sale item not found.'}, status=404)
    except Exception:
        logger.exception('delete_sale_item failed')
        return JsonResponse({'success': False, 'message': 'Could not delete item.'}, status=500)

@login_required
def increase_sale_item(request):
    if request.method == 'POST':
        sale_id = request.POST.get('sale_id')
        product_id = request.POST.get('product_id')

        try:
            sale = Sale.objects.get(id=sale_id)
            sale_item = SaleItem.objects.filter(sale=sale, product_id=product_id).last()
            sale_item.quantity += 1
            sale_item.total = sale_item.quantity * sale_item.price
            sale_item.save()
            updated_item_total = sale_item.total
            # Update the sale total
            updated_total = SaleItem.objects.filter(sale=sale).aggregate(total_sum=Sum('total'))['total_sum'] or 0
            sale.total = updated_total
            sale.save(update_fields=['total'])

            return JsonResponse({'status': 'success', 'message': 'Cart item increased successfully!', 'updated_item_total': updated_item_total,'updated_sale_total': float(sale.total)})
        except (Sale.DoesNotExist, SaleItem.DoesNotExist):
            return JsonResponse({'status': 'error', 'message': 'Sale or Sale item not found.'})

    return JsonResponse({'status': 'error', 'message': 'Invalid request method.'})

@login_required
def decrease_sale_item(request):
    if request.method == 'POST':
        sale_id = request.POST.get('sale_id')
        product_id = request.POST.get('product_id')

        try:
            sale = Sale.objects.get(id=sale_id)
            sale_item = SaleItem.objects.filter(sale=sale, product_id=product_id).last()
            if sale_item.quantity > 1:
                sale_item.quantity -= 1
                sale_item.total = sale_item.quantity * sale_item.price
                sale_item.save()
                updated_item_total = sale_item.total

                # Update the sale total
                updated_total = SaleItem.objects.filter(sale=sale).aggregate(total_sum=Sum('total'))['total_sum'] or 0
                sale.total = updated_total
                sale.save(update_fields=['total'])

                return JsonResponse({'status': 'success', 'message': 'Cart item decreased successfully!', 'updated_item_total': updated_item_total, 'updated_sale_total': float(sale.total)})
            else:
                return JsonResponse({'status': 'error', 'message': 'Quantity cannot be less than 1.'})
        except (Sale.DoesNotExist, SaleItem.DoesNotExist):
            return JsonResponse({'status': 'error', 'message': 'Sale or Sale item not found.'})

    return JsonResponse({'status': 'error', 'message': 'Invalid request method.'})

def set_sale_type(request):
    if request.method == 'POST':
        sale_id = request.POST.get('sale_id')
        sale_type = request.POST.get('sale_type')  # 'dine' or 'takeaway'

        try:
            sale = Sale.objects.get(id=sale_id)
            sale.type = sale_type
            sale.save()
            return JsonResponse({'status': 'success', 'message': 'Sale type updated successfully!'})
        except Sale.DoesNotExist:
            return JsonResponse({'status': 'error', 'message': 'Sale not found.'})
    return JsonResponse({'status': 'error', 'message': 'Invalid request method.'})



def generate_unique_code():
    # Get all existing table codes in memory
    existing_codes = set(Sale.objects.values_list('table_code', flat=True))
    
    # Generate a unique code
    while True:
        code = str(randint(100000, 999999))
        if code not in existing_codes:
            return code

def set_sale_table(request):
    if request.method == 'POST':
        sale_id = request.POST.get('sale_id')
        sale_table = request.POST.get('table_number')
        table = Table.objects.get(id=sale_table)
        if table.is_available:
            try:
                sale = Sale.objects.get(id=sale_id)
                sale.table_no = table

                sale.table_code = generate_unique_code()
                sale.save()
                table.is_available = False
                table.save()
                return JsonResponse({'status': 'success', 'message': 'Sale type updated successfully!'})
            except Sale.DoesNotExist:
                return JsonResponse({'status': 'error', 'message': 'Sale not found.'})
        else:
            last_sale = Sale.objects.filter(table_no=table).order_by('-date').first()
            if last_sale:
                sale = Sale.objects.get(id=sale_id)
                sale.table_no = table

                sale.table_code = last_sale.table_code
                sale.save()
                table.is_available = False
                table.save()
            return JsonResponse({'status': 'error', 'message': 'Table is not available!'})
    return JsonResponse({'status': 'error', 'message': 'Invalid request method.'})


def send_to_cashier(request):
    if request.method == 'POST':
        sale_id = request.POST.get('sale_id')
        sale = get_object_or_404(Sale, id=sale_id)

        # Fetch only the active items
        sale_items = SaleItem.objects.filter(sale=sale)

        # Process the sale and sale_items as required
        # Example: Pass to template or cashier
        context = {
            'sale': sale,
            'sale_items': sale_items,
        }
        return render(request, 'resturant/cashier.html', context)


@login_required
def complete_sale(request):
    if request.method == 'POST':
        sale_id = request.POST.get('sale_id')

        try:
            sale = Sale.objects.get(id=sale_id)
            if sale.waiter and sale.waiter != request.user and not is_manager(request):
                return JsonResponse({'status': 'error', 'message': 'Not allowed.'}, status=403)
            sale.completed = True
            sale.save()
            
            return redirect('/restaurant/waiter/')
        except Sale.DoesNotExist:
            return JsonResponse({'status': 'error', 'message': 'Sale not found.'})

from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from .models import Sale, SaleItem, SaleDiscount, SaleItemDiscount, CustomUser

@login_required
def apply_sale_discount(request):
    if request.method == 'POST':
        cashier = request.user
        sale_id = request.POST.get('sale_id')
        proposed_discount = request.POST.get('proposed_discount')

        sale = get_object_or_404(Sale, id=sale_id)
        try:
            proposed_discount = Decimal(proposed_discount)
        except Exception:
            return JsonResponse({'success': False, 'message': 'Invalid discount value.'}, status=400)
        if proposed_discount < 0 or proposed_discount > sale.total:
            return JsonResponse({'success': False, 'message': 'Discount must be between zero and the sale total.'}, status=400)

        # Create SaleDiscount
        SaleDiscount.objects.create(
            cashier=cashier,
            sale=sale,
            proposed_discount=proposed_discount,
            tenant=sale.tenant,
        )

        return JsonResponse({'success': True, 'message': 'Sale discount created successfully!'})

    return JsonResponse({'success': False, 'message': 'Invalid request method.'})

@login_required
def apply_sale_item_discount(request):
    if request.method == 'POST':
        cashier = request.user
        sale_item_id = request.POST.get('sale_item_id')
        proposed_discount = request.POST.get('proposed_discount')

        sale_item = get_object_or_404(SaleItem, id=sale_item_id)
        try:
            proposed_discount = Decimal(proposed_discount)
        except Exception:
            return JsonResponse({'success': False, 'message': 'Invalid discount value.'}, status=400)
        if proposed_discount < 0 or proposed_discount > sale_item.total:
            return JsonResponse({'success': False, 'message': 'Discount must be between zero and the item total.'}, status=400)

        # Create SaleItemDiscount
        SaleItemDiscount.objects.create(
            cashier=cashier,
            sale=sale_item,
            proposed_discount=proposed_discount,
            tenant=sale_item.tenant,
        )

        return JsonResponse({'success': True, 'message': 'Sale item discount created successfully!'})

    return JsonResponse({'success': False, 'message': 'Invalid request method.'})

from django.db.models import Sum
from django.db.models.functions import TruncDay, TruncMonth
from django.db.models import OuterRef, Subquery

@login_required
def sales_history(request):
    unfinished_day = Day.objects.filter(staff=request.user, end=False).first()
    if not unfinished_day and request.user.role == "Cashier":
        return redirect('resturant_start_day')  # Redirect to the start day view if no day has started

    if request.headers.get('x-requested-with') == 'XMLHttpRequest':  # Check for AJAX request
        # Subquery to fetch the latest payment's payment_type
        latest_payment = Payment.objects.filter(sale=OuterRef('id')).order_by('-date')

        sales = Sale.objects.filter(completed=True, day__approved=False ,is_deleted=False, paid=True)

        if request.user.role == "Cashier":
            sales = sales.filter(day=unfinished_day, cashier=request.user).values(
                'id', 'cashier__username', 'waiter__username', 'completed', 'total', 'paid', 'date',
                payment_type=Subquery(latest_payment.values('payment_type')[:1])  # Add payment type using Subquery
            )
        elif request.user.level >= 3 or request.user.role == "Manager":
            sales = sales.values(
                'id', 'cashier__username', 'waiter__username', 'completed', 'total', 'paid', 'date',
                payment_type=Subquery(latest_payment.values('payment_type')[:1])  # Add payment type using Subquery
            )
        sales_list = list(sales)
        return JsonResponse({'sales': sales_list})
    
    # For non-AJAX requests, render the template
    if request.user.role == "Cashier":
        return render(request, 'resturant/sales_history.html', { 
            'sales_data': Sale.objects.filter(completed=True, day=unfinished_day, cashier=request.user, is_deleted=False).order_by('-date')[:10]
        })
    elif request.user.level >= 3 or request.user.role == "Manager" or request.user.is_superuser:
        return render(request, 'resturant/sales_history.html', { 
            'sales_data': Sale.objects.filter(completed=True, day__approved = False, is_deleted=False).order_by('-date')[:10]
        })
    # Anyone else sees the latest completed sales
    return render(request, 'resturant/sales_history.html', {
        'sales_data': Sale.objects.filter(completed=True, is_deleted=False).order_by('-date')[:10]
        })

from django.http import JsonResponse
from django.db.models import Sum
from django.db.models.functions import TruncDay
from .models import Sale

def fetch_sales_data(request):
    if request.method == 'GET':
        # Aggregate sales data
        graph_data = (
            Sale.objects.filter(completed=True)
            .annotate(day=TruncDay('date'))
            .values('day')
            .annotate(total=Sum('total'))
            .order_by('day')
        )

        graph_labels = [entry['day'].strftime('%Y-%m-%d') for entry in graph_data]
        graph_values = [float(entry['total']) for entry in graph_data]

        return JsonResponse({
            'graph_labels': graph_labels,
            'graph_values': graph_values,
        })

    return JsonResponse({'error': 'Invalid request method.'}, status=400)


from django.shortcuts import render
from django.http import JsonResponse
from .models import Sale  # Replace with your actual model for transactions
from django.db.models import Sum, Count
import datetime





# Generate a custom report (optional extension for downloadable formats like PDF/Excel)
def custom_report(request):
    # Handle filters and dynamic reports (e.g., by cashier, status, date, etc.)
    # Return processed data for export
    return JsonResponse({'status': 'Custom report generation in progress...'})


from django.db.models import Sum, Count
from decimal import Decimal
from django.shortcuts import render
from .models import Day, Payment, Sale, SaleItem, SaleDiscount, SaleItemDiscount, Menu


def end_of_day_report(request):
    # Get the active day
    day = Day.objects.filter(staff=request.user, end=False).last()

    if not day:
        return redirect('resturant_start_day')  # Redirect to the start day view if no day has started

    # Calculate metrics
    sales = Sale.objects.filter(day=day,completed=True, paid=True, cashier=request.user).order_by('-id')
    
    total_sales = sales.aggregate(total=Sum('total'))['total'] or Decimal('0.00')
    total_completed_sales = sales.filter(completed=True).count()
    total_pending_sales = Sale.objects.filter(day=day,completed=False, paid=True, cashier=request.user).count()

    # Ensure that there are no two payments with the same sale ID, instead use the last payment
    from django.db.models import OuterRef, Subquery

    latest_payments = Payment.objects.filter(
        sale=OuterRef('sale')
    ).order_by('-date')

    payments = Payment.objects.filter(
        sale__day=day, sale__paid=True, sale__completed=True, id__in=Subquery(latest_payments.values('id')[:1])
    )
    number_of_payment = payments.count()
    total_cash_payments = payments.filter(payment_type='cash').aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    total_card_payments = payments.filter(payment_type='card').aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    total_transfer_payments = payments.filter(payment_type='transfer').aggregate(total=Sum('amount'))['total'] or Decimal('0.00')

    total_cash_received = total_cash_payments
    total_payments = payments.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    total_change_given = total_payments - total_sales
    expected_cash_at_hand = day.start_amount + total_cash_received - total_change_given

    # Discounts
    total_sale_discounts = SaleDiscount.objects.filter(sale__day=day).aggregate(total=Sum('proposed_discount'))['total'] or Decimal('0.00')
    total_approved_discounts = SaleDiscount.objects.filter(sale__day=day, approved=True).aggregate(total=Sum('proposed_discount'))['total'] or Decimal('0.00')

    # Menu impact
    menu_impact = (
        SaleItem.objects.filter(sale__day=day, sale__paid=True, sale__completed=True)
        .values('product__name')
        .annotate(total_quantity=Sum('quantity'), total_revenue=Sum('total'))
    )
    category_impact = (
        SaleItem.objects.filter(sale__day=day, sale__paid=True, sale__completed=True)
        .values('product__category__name')
        .annotate(total_quantity=Sum('quantity'), total_revenue=Sum('total'))
    )
    for sale in sales:
        payment = Payment.objects.filter(sale=sale).last()
        if payment:
            sale.amount = payment.amount
            sale.payment =payment.payment_type
            if payment.amount != sale.total:
                sale.total = payment.amount
                sale.save()
        else:
            sale.payment = "none"
            sale.amount = "none"

        
    context = {
        'day': day,
        'sales':sales,
        'total_sales': total_sales,
        'number_of_payment':number_of_payment,
        'total_payments':total_payments,
        'total_completed_sales': total_completed_sales,
        'total_pending_sales': total_pending_sales,
        'total_cash_payments': total_cash_payments,
        'total_card_payments': total_card_payments,
        'total_transfer_payments': total_transfer_payments,
        'total_cash_received': total_cash_received,
        'total_change_given': total_change_given,
        'expected_cash_at_hand': expected_cash_at_hand,

        'total_sale_discounts': total_sale_discounts,
        'total_approved_discounts': total_approved_discounts,
        'menu_impact': menu_impact,
        'category_impact': category_impact,
    }

    return render(request, 'resturant/end-of-day.html', context)


@login_required
def manager_approve_day(request, day_id):
# Get the active day
    day = Day.objects.get(pk = day_id)

    if not day:
        return redirect('start_day')  # Redirect to the start day view if no day has started

    # Calculate metrics
    sales = Sale.objects.filter(day=day, paid=True).order_by('-id')
    
    total_sales = sales.aggregate(total=Sum('total'))['total'] or Decimal('0.00')

    # Ensure that there are no two payments with the same sale ID, instead use the last payment
    from django.db.models import OuterRef, Subquery

    latest_payments = Payment.objects.filter(
        sale=OuterRef('sale')
    ).order_by('-date')

    payments = Payment.objects.filter(
        sale__day=day, sale__paid=True,id__in=Subquery(latest_payments.values('id')[:1])
    )
    number_of_sales = sales.count()
    number_of_payment = payments.count()
    number_of_item_sold = SaleItem.objects.filter(sale__day=day, sale__paid = True).aggregate(total=Sum('quantity'))['total'] or 0
    item_sold = SaleItem.objects.filter(sale__day=day, sale__paid = True)
    total_cash_payments = payments.filter(payment_type='cash').aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    total_card_payments = payments.filter(payment_type='card').aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    total_transfer_payments = payments.filter(payment_type='transfer').aggregate(total=Sum('amount'))['total'] or Decimal('0.00')

    total_cash_received = total_cash_payments
    total_payments = payments.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    total_change_given = total_payments - total_sales
    expected_cash_at_hand = day.start_amount + total_cash_received - total_change_given

    # Discounts
    total_sale_discounts = SaleDiscount.objects.filter(sale__day=day).aggregate(total=Sum('proposed_discount'))['total'] or Decimal('0.00')
    total_approved_discounts = SaleDiscount.objects.filter(sale__day=day, approved=True).aggregate(total=Sum('proposed_discount'))['total'] or Decimal('0.00')

    # Menu impact
    menu_impact = (
        SaleItem.objects.filter(sale__day=day, sale__paid = True)
        .values('product__name','price')
        .annotate(total_quantity=Sum('quantity'), total_revenue=Sum('total'))
    )
    for sale in sales:
        payment = Payment.objects.filter(sale=sale).last()
        if payment:
            sale.amount = payment.amount
            sale.payment =payment.payment_type
            if payment.amount != sale.total:
                sale.total = payment.amount
                sale.save()
        else:
            sale.payment = "none"
            sale.amount = "none"

        
    context = {
        'day': day,
        'sales':sales,
        'item_sold':item_sold,
        'total_sales': total_sales,
        'number_of_sales':number_of_sales,
        'number_of_payment':number_of_payment,
        'number_of_item_sold':number_of_item_sold,
        'total_payments':total_payments,
        'total_cash_payments': total_cash_payments,
        'total_card_payments': total_card_payments,
        'total_transfer_payments': total_transfer_payments,
        'total_cash_received': total_cash_received,
        'total_change_given': total_change_given,
        'expected_cash_at_hand': expected_cash_at_hand,

        'total_sale_discounts': total_sale_discounts,
        'total_approved_discounts': total_approved_discounts,
        'menu_impact': menu_impact,
    }
    return render(request, "resturant/approvals/approve_day.html", context)

def waiter_order_details(request, order_id):
    if request.method == "GET":
        try:
            # Fetch the order and related items
            sale = get_object_or_404(Sale, id=order_id)
            items = SaleItem.objects.filter(sale=sale)

            # Build the response data
            data = {
                "sale_id": sale.id,
                "table": sale.table_no.name if sale.table_no else "Takeaway",  # Corrected field name
                "waiter": sale.waiter.username,
                "total": float(sale.total),
                "items": [
                    {
                        "name": item.product.name,
                        "quantity": item.quantity,
                        "price": float(item.price),
                        "total": float(item.total)
                    }
                    for item in items
                ],
            }
            return JsonResponse(data)
        except Exception as e:
            return JsonResponse({"error": f"An error occurred: {str(e)}"}, status=500)

    return JsonResponse({"error": "Invalid request method."}, status=400)



import uuid
from django.http import JsonResponse
from django.shortcuts import render
from .models import Payment

def make_payment(request):
    if request.method == "POST":
        data = request.POST
        sale_id = data.get("sale_id")
        amount = data.get("amount")
        payment_method = data.get("payment_method")
        paid_by = data.get("paid_by")

        # For card payments, expect additional data
        if payment_method == "card":
            payment_id = uuid.uuid4().hex
            # Call Paystack API here to verify payment
            # Add your Paystack verification logic (e.g., check transaction ID)
        else:
            payment_id = None
        sale = Sale.objects.get(id = sale_id)
        # Save payment record
        payment = Payment.objects.create(
            sale = sale,
            cashier = request.user,
            amount=amount,
            payment_type=payment_method,
            paid_by=paid_by,
            payment_id=payment_id,
        )
        payment.save()

        return JsonResponse({"status": "success", "payment_id": payment.id})
    return JsonResponse({"status": "error", "message": "Invalid request"}, status=400)


@login_required
@require_POST
def pay_for_sale(request):
    if not is_cashier_or_manager(request):
        return JsonResponse({'status': 'error', 'message': 'Not allowed.'}, status=403)
    sale_id = request.POST.get('sale_id')

    try:
        sale = Sale.objects.get(id=sale_id)
        with transaction.atomic():
            if not sale.paid:
                sale.paid = True
                sale.save(update_fields=['paid'])
                prefix = (sale.tenant.slug[:3].upper() + '-') if sale.tenant else 'RC-'
                n = Receipt.objects.filter(receipt_number__startswith=prefix).count() + 1
                Receipt.objects.create(
                    sale=sale, receipt_number=f'{prefix}{n:06d}', tenant=sale.tenant)

        try:
            for order in sale.resturant_items.all():
                subtract_ingredients_for_menu(order.product.id, order.quantity)
        except Exception:
            logger.warning('Stock deduction failed for sale %s', sale_id, exc_info=True)

        return JsonResponse({'status': 'success', 'message': 'Sale marked as completed.'})
    except Sale.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Sale not found.'})

def sale_receipt(request, sale_id):
    sale = get_object_or_404(Sale, id=sale_id)
    sale_items = sale.resturant_items.all()

    receipt_data = {
        "id": sale.id,
        "cashier": sale.cashier.username,  # Adjust as necessary
        "date": sale.date.strftime("%Y-%m-%d %H:%M:%S"),
        "total": sale.total,
        "items": [
            {
                "product": item.product.name,
                "quantity": item.quantity,
                "price": item.price,
                "total": item.total
            }
            for item in sale_items
        ]
    }
    return JsonResponse(receipt_data)

from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_POST
from .models import Sale
from datetime import datetime

# API to fetch sales data
@require_GET
def fetch_eod_sales_data(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Unauthorized"}, status=401)

    # Filter sales for today
    today = datetime.now().date()
    sales = Sale.objects.filter(date__date=today)
    
    data = [
        {
            "id": sale.id,
            "cashier": str(sale.cashier),
            "total": float(sale.total),
            "completed": "Yes" if sale.completed else "No",
            "paid": float(sale.paid),
            "date": sale.date.strftime("%Y-%m-%d %H:%M:%S"),
            "payment_method": sale.payment_method if hasattr(sale, 'payment_method') else "N/A",
        }
        for sale in sales
    ]
    return JsonResponse(data, safe=False)

# API to end the day
@login_required
def end_day(request):
    if not is_cashier_or_manager(request):
        return JsonResponse({"error": "Not allowed."}, status=403)
    
    unfinished_day = Day.objects.filter(staff=request.user, end=False).first()
    if not unfinished_day:
        return redirect('resturant_start_day')  # Redirect to the start day view if no day has started
    
    unfinished_day.end_time  = datetime.now().time()
    unfinished_day.end = True
    unfinished_day.no_of_sales = Sale.objects.filter(day = unfinished_day, paid=True).count()
    unfinished_day.end_amount = Sale.objects.filter(day = unfinished_day, paid=True).aggregate(Sum('total'))['total__sum']
    unfinished_day.save()
    return redirect('resturant_end_of_day_report')  # Redirect to the start day view if no day has started

# Reset 'end day' status at midnight (Optional: handled via management command or cron job)

@login_required
def audit_report(request):
    if not is_manager(request):
        return JsonResponse({'error': 'Not allowed.'}, status=403)
    # Aggregate data
    total_sales = Sale.objects.filter(completed=True).aggregate(total=Sum('total'))['total'] or 0
    total_items_sold = SaleItem.objects.aggregate(total=Sum('quantity'))['total'] or 0
    menu_data = Menu.objects.annotate(qty_sold=Sum('resturant_product__quantity'))
    sales_per_day = (
        Sale.objects.filter(completed=True)
        .values('date__date')
        .annotate(total_sales=Sum('total'))
        .order_by('-date__date')
    )

    # Data for charts
    menu_chart_data = {
        "labels": [item.name for item in menu_data],
        "values": [float(item.qty_sold or 0) for item in menu_data],
    }

    sales_chart_data = {
        "labels": [str(day['date__date']) for day in sales_per_day],
        "values": [float(day['total_sales']) for day in sales_per_day],
    }

    context = {
        "total_sales": total_sales,
        "total_items_sold": total_items_sold,
        "menu_data": menu_data,
        "sales_per_day": sales_per_day,
        "menu_chart_data": menu_chart_data,
        "sales_chart_data": sales_chart_data,
    }
    return render(request, "resturant/audit_report.html", context)


def fetch_orders(request):
    orders = Sale.objects.filter(is_deleted=False).values('id', 'waiter', 'resturant_items', 'total', 'completed', 'Table_no', 'type')
    return JsonResponse({'orders': list(orders)})



from calendar import monthrange

def get_available_months():
    today = datetime.today()
    months = [
        (today.year - ((today.month - i - 1) // 12), (today.month - i - 1) % 12 + 1)
        for i in range(12)
    ]
    # Format the months with leading zeros
    return [(year, f"{month:02d}") for year, month in months]



from django.shortcuts import render
from django.db.models import Sum, Count
from .models import Sale, SaleItem, Menu, Payment, Day, CustomUser, Category

from django.db.models import Sum, Count, F, FloatField
from django.db.models.functions import TruncDate
from django.db.models.functions import TruncMonth
from datetime import datetime, timedelta
from django.db.models.functions import TruncDate, TruncMonth, TruncHour

def dashboard(request):
    # Prefetch and aggregate required data
    sales_data = Sale.objects.filter(completed=True, paid=True)
    sale_items_data = SaleItem.objects.filter(sale__paid=True)
    menu_data = Menu.objects.all()

    from django.db.models import OuterRef, Subquery

    latest_payments = Payment.objects.filter(
        sale=OuterRef('sale')
    ).order_by('-date')

    payment_data = Payment.objects.filter(sale__completed=True, sale__paid=True,id__in=Subquery(latest_payments.values('id')[:1]))
    days_count = Day.objects.count()
    categories_count = Category.objects.count()
    staff_count = CustomUser.objects.filter(section="restaurant").count()

    selected_date = request.GET.get('date')
    selected_month = request.GET.get('month')

    # Parse the selected date or month
    selected_date = request.GET.get('date')
    selected_month = request.GET.get('month')

    # Parse the selected date or month
    today = datetime.today()
    if selected_date:
        try:
            selected_date = datetime.strptime(selected_date, '%Y-%m-%d').date()
        except ValueError:
            selected_date = today.date()
    else:
        selected_date = today.date()

    if selected_month:
        try:
            selected_month = datetime.strptime(selected_month, '%Y-%m').date()
        except ValueError:
            selected_month = today.date()
    else:
        selected_month = today.date()

    # Daily sales data
    daily_sales = (
        Sale.objects.filter(completed=True, paid=True, date__date=selected_date)
        .annotate(sales_day=TruncDate('date'))
        .values('sales_day')
        .annotate(total=Sum('total'))
        .order_by('sales_day')
    )
    sales_chart_labels = [entry['sales_day'].strftime('%Y-%m-%d') for entry in daily_sales]
    sales_chart_values = [float(entry['total']) for entry in daily_sales]

    # Monthly sales data
    monthly_sales = (
        Sale.objects.filter(completed=True, paid=True, date__month=selected_month.month, date__year=selected_month.year)
        .annotate(month=TruncMonth('date'))
        .values('month')
        .annotate(total=Sum('total'))
        .order_by('month')
    )
    monthly_sales_labels = [entry['month'].strftime('%Y-%m') for entry in monthly_sales]
    monthly_sales_values = [float(entry['total']) for entry in monthly_sales]

    # Calculate navigation dates
    prev_date = (selected_date - timedelta(days=1)).strftime('%Y-%m-%d')
    next_date = (selected_date + timedelta(days=1)).strftime('%Y-%m-%d')

    prev_month = (selected_month.replace(day=1) - timedelta(days=1)).replace(day=1)
    next_month = (selected_month.replace(day=28) + timedelta(days=4)).replace(day=1)
    
    available_months = get_available_months()
    # Metrics
    total_sales = sales_data.aggregate(total=Sum('total'))['total'] or 0
    total_items_sold = sale_items_data.aggregate(total=Sum('quantity'))['total'] or 0
    total_menu_value = menu_data.aggregate(total=Sum('price'))['total'] or 0
    total_payments = payment_data.aggregate(total=Sum('amount'))['total'] or 0

    # Food Total
    food_total = (
        sale_items_data.exclude(product__main_category="Drink")
        .aggregate(total=Sum(F('quantity') * F('price'), output_field=FloatField()))['total'] or 0
    )

    # Drinks Total
    drinks_total = (
        sale_items_data.filter(product__main_category="Drink")
        .aggregate(total=Sum(F('quantity') * F('price'), output_field=FloatField()))['total'] or 0
    )

    # Total Menu Value
    total_menu = food_total + drinks_total

    # Staff-related Metrics
    waiter_sales = (
         sales_data.values("waiter__username")
        .annotate(total_sales=Sum("total"), sales_count=Count("id"))
        .order_by("-total_sales")[:5]
    )

    # Top-selling Products
    top_products = (
        sale_items_data.exclude(product__main_category="Drink")
        .values("product__name")
        .annotate(quantity_sold=Sum("quantity"))
        .order_by("-quantity_sold")[:5]
    )

    # Top Drinks
    top_drinks = (
        sale_items_data.filter(product__main_category="Drink")
        .values("product__name")
        .annotate(quantity_sold=Sum("quantity"))
        .order_by("-quantity_sold")[:5]
    )

    # Payments Breakdown for Pie Chart
    payment_breakdown = (
        payment_data.values("payment_type")
        .annotate(total=Sum("amount"))
        .order_by("-total")
    )
    payment_chart_labels = [entry["payment_type"] for entry in payment_breakdown]
    payment_chart_values = [float(entry["total"]) for entry in payment_breakdown]

    # Aggregate stock levels for each stock item
    stock_levels = Stock.objects.values('name').annotate(total_quantity=Sum('quantity'))

    # Find the most used stock by summing recipe ingredient quantities
    most_used_stock = RecipeIngredient.objects.values('ingredient__name').annotate(
        total_used=Sum('quantity')
    ).order_by('-total_used')[:5]  # Top 5 most used ingredients

    # Get all available units
    units = Unit.objects.all()

    # Prepare context for rendering
    context = {
        "total_sales": total_sales,
        "total_items_sold": total_items_sold,
        "total_menu_value": total_menu_value,
        "total_payments": total_payments,
        "total_days": days_count,
        "total_categories": categories_count,
        "total_staff": staff_count,
        "waiter_sales": waiter_sales,
        "top_drinks": top_drinks,
        "top_products": top_products,
        "payment_breakdown": payment_breakdown,
        "sales_chart_values": sales_chart_values,
        "menu_chart_labels": monthly_sales_labels,
        "menu_chart_values": monthly_sales_values,
        "payment_chart_labels": payment_chart_labels,
        "payment_chart_values": payment_chart_values,
        "food_total": food_total,
        "drinks_total": drinks_total,
        "total_menu": total_menu,
        "sales_chart_labels": sales_chart_labels,
        "sales_chart_values": sales_chart_values,
        "monthly_sales_labels": monthly_sales_labels,
        "monthly_sales_values": monthly_sales_values,
        "selected_date": selected_date,
        "sales_chart_labels": sales_chart_labels,  # Ensure it's passed to the template
        "sales_chart_values": sales_chart_values,  #
        "selected_month": selected_month,
        "prev_date": prev_date,
        "next_date": next_date,
        "prev_month": prev_month,
        "next_month": next_month,
        "available_months": available_months,
        'stock_levels': stock_levels,
        'most_used_stock': most_used_stock,
        'units': units
    }

    return render(request, "resturant/dashboard.html", context)

def stock_data_api(request):
    stock_levels = list(Stock.objects.values('name').annotate(total_quantity=Sum('quantity')))
    most_used_stock = list(RecipeIngredient.objects.values('ingredient__name').annotate(
        total_used=Sum('quantity')
    ).order_by('-total_used')[:5])
    
    return JsonResponse({
        'stock_levels': stock_levels,
        'most_used_stock': most_used_stock
    })

@login_required
def manage_approvals(request):
    pending_days = Day.objects.filter(approved=False, end=True)
    pending_discounts = SaleDiscount.objects.filter(approved=False)
    context = {
        "pending_days": pending_days,
        "pending_discounts": pending_discounts,
    }
    return render(request, "resturant/approvals/manage_approvals.html", context)

@login_required
def approve_day(request, day_id):
    if request.method == "POST":
        day = get_object_or_404(Day, id=day_id, approved=False)
        day.approved = True
        day.save()
        return redirect('resturant_manage_approvals')
    return JsonResponse({"error": "Invalid request method."}, status=400)

@login_required
def approve_discount(request, discount_id):
    if request.method == "POST":
        discount = get_object_or_404(SaleDiscount, id=discount_id, approved=False)
        discount.approved = True
        discount.save()
        return JsonResponse({"message": "Discount approved successfully!"})
    return JsonResponse({"error": "Invalid request method."}, status=400)


def generate_receipt_number():
    return str(uuid.uuid4())[:12]  

def get_receipt_details(request, sale_id):
    if request.method == 'GET':
        # Fetch the sale and related receipt
        sale = get_object_or_404(Sale, id=sale_id)
        receipt = Receipt.objects.filter(sale=sale).first()
        if not receipt:
            # Sequential, tenant-scoped receipt number (auditable, no UUIDs)
            prefix = (sale.tenant.slug[:3].upper() + '-') if sale.tenant else 'RC-'
            n = Receipt.objects.filter(receipt_number__startswith=prefix).count() + 1
            receipt = Receipt.objects.create(
                sale=sale, receipt_number=f'{prefix}{n:06d}', tenant=sale.tenant)
        payment = Payment.objects.filter(sale=sale).first()

        # Build the receipt details dictionary
        try:
            receipt_details = {
                'receipt_number': receipt.receipt_number,
                'sale_id': sale.id,
                'cashier_name': sale.cashier.username if sale.cashier else 'N/A',
                'total_amount': sale.total,
                'payment_type': payment.payment_type if payment else 'Unknown',
                'paid_by': payment.paid_by if payment else 'Unknown',
                'items': [
                    {
                        'name': item.product.name,
                        'quantity': item.quantity,
                        'price': item.price,
                    }
                    for item in SaleItem.objects.filter(sale=sale)
                ]
            }
        except Exception:
            receipt_details = {
                'receipt_number': receipt.receipt_number,
                'sale_id': sale.id,
                'cashier_name': sale.cashier.username if sale.cashier else 'N/A',
                'total_amount': sale.total,
                'payment_type': payment.payment_type if payment else 'Unknown',
                'paid_by': payment.paid_by if payment else 'Unknown',
                'items': [
                    {
                        'name': item.product.name,
                        'quantity': item.quantity,
                        'price': item.price,
                    }
                    for item in SaleItem.objects.filter(sale=sale)
                ]
            }
        return JsonResponse(receipt_details, safe=False)
    return JsonResponse({'error': 'Invalid request'}, status=400)

@login_required
def get_order_details(request, sale_id):
    if request.method == "GET":  # Ensure the request is GET
        # Fetch the sale and related items
        try:
            sale = get_object_or_404(Sale, id=sale_id)
            items = [
                {
                    "id": item.id,
                    "name": item.product.name,
                    "quantity": item.quantity,
                    "price": float(item.price),
                    "total": float(item.price * item.quantity)
                }
            for item in sale.resturant_items.exclude(product__main_category="Drink")
            ]
            try:
                data = {
                    "sale_id": sale.id,
                    "table": sale.table_no.name,
                    "waiter": sale.waiter.username,
                    "total": float(sale.total),
                    "items": items,
                }
            except:
                data = {
                    "sale_id": sale.id,
                    "waiter": sale.waiter.username,
                    "total": float(sale.total),
                    "items": items,
                }
            return JsonResponse(data)
        except Http404:
            return JsonResponse({"error": "Order not found."}, status=404)
        except Exception:
            logger.exception('get_order_details failed')
            return JsonResponse({"error": "Could not load order details."}, status=500)
    return JsonResponse({"error": "Invalid request method."}, status=400)
    
@login_required
def get_drinks_order_details(request, sale_id):
    if request.method == "GET":  # Ensure the request is GET
        # Fetch the sale and related items
        try:
            sale = get_object_or_404(Sale, id=sale_id)
            items = [
                {
                    "id": item.id,
                    "name": item.product.name,
                    "quantity": item.quantity,
                    "price": float(item.price),
                    "total": float(item.price * item.quantity)
                }
            for item in sale.resturant_items.filter(product__main_category="Drink")
            ]
            data = {
                "sale_id": sale.id,
                "table": sale.table_no.name,
                "waiter": sale.waiter.username,
                "total": float(sale.total),
                "items": items,
            }
            return JsonResponse(data)
        except Http404:
            return JsonResponse({"error": "Order not found."}, status=404)
        except Exception:
            logger.exception('get_order_details failed')
            return JsonResponse({"error": "Could not load order details."}, status=500)
    return JsonResponse({"error": "Invalid request method."}, status=400)

def get_menu_items(request):
    items = Menu.objects.all().values('id', 'name', 'price')
    return JsonResponse(list(items), safe=False)

@require_POST
def edit_order(request, sale_id):
    try:
        sale = get_object_or_404(Sale, id=sale_id)
        

        # Update table number
        table_no = request.POST.get('table_no')
        if table_no:
            sale.Table_no = table_no

        # Update item quantities
        for item in sale.resturant_items.all():  # Use the correct related name
            quantity = request.POST.get(f'quantity_{item.id}')
            if quantity is not None:
                quantity = int(quantity)
                if quantity > 0:
                    item.quantity = quantity
                    item.total = quantity * item.price
                    item.save()
                else:
                    item.delete()  # Remove item if quantity is zero

        # Update the sale total
        new_total = sale.resturant_items.aggregate(total=Sum("total"))["total"] or Decimal('0.00')
        sale.total = new_total
        sale.save()

        return JsonResponse({'success': True, 'message': 'Order updated successfully.'})
    except Sale.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Sale not found'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)
@login_required


@login_required
def waiter_order_history(request):
    from django.db.models import Q  # For combining filters with OR conditions

    # Get the active day for the current staff
    current_day = Day.objects.filter(end=False).last()

    if not current_day:
        # Redirect or show an error message if no day is currently active
        return render(request, 'resturant/waiter_order_history.html', {
            'orders': [],
            'message': "No active sales history for the current day."
        })

    # Fetch orders sent by the logged-in waiter for the current day
    orders = Sale.objects.filter(
        Q(waiter=request.user) & Q(day=current_day) & Q(is_deleted=False) & Q(paid=True)
    ).order_by('-date')

    # Debug the query results

    context = {
        'orders': orders,
        'message': None if orders.exists() else "No orders found for the current day.",
    }
    return render(request, 'resturant/waiter_order_history.html', context)


from django.contrib.auth.decorators import login_required, permission_required

@login_required
def delete_order(request, order_id):
    if not request.user.has_perm('Resturant.delete_sale'):  # Replace with the actual permission
        return JsonResponse({"success": False, "message": "You do not have permission to delete orders."}, status=403)

    try:
        order = get_object_or_404(Sale, id=order_id)
        order.is_deleted = True  # Mark as deleted
        order.save()
        return JsonResponse({"success": True, "message": "Order marked as deleted."})
    except Exception as e:
        return JsonResponse({"success": False, "message": str(e)}, status=500)

from django.db.models import Q

@login_required
def view_table(request):
    if request.user.role == "Manager":
        # Managers can see all tables
        tables = Table.objects.all()
        for table in tables:
            # Get the orders for each table that are not completed or paid
            table.orders = Sale.objects.filter(completed=True, paid=False, table_no=table)
            # Get the total sales for each table
            table.total = Sale.objects.filter(completed=True, paid=False, table_no=table).values('table_no').annotate(total=Sum('total'))

    elif request.user.role == "Waiter":
        # Waiters can only see tables assigned to them
        tables = Table.objects.all()  # Initially get all tables
        for table in tables:
            # Get the orders for this table that are not completed or done by this waiter
            table.orders = Sale.objects.filter(completed=True, done=False, waiter=request.user, table_no=table)
            table.total = Sale.objects.filter(completed=True, done=False, waiter=request.user, table_no=table).values('table_no').annotate(total=Sum('total'))

            # Get the last sale for the table
            sales = Sale.objects.filter(table_no=table, completed=True, done=False).last()
            if sales:
                # If the sale exists and the waiter is not the one who created it, exclude the table
                if sales.waiter != request.user:
                    tables = tables.exclude(id=table.id)
    else:
        # Superusers and other roles get a read-only overview of all tables
        tables = Table.objects.all()
        for table in tables:
            table.orders = Sale.objects.filter(completed=True, paid=False, table_no=table)
            table.total = Sale.objects.filter(completed=True, paid=False, table_no=table).values('table_no').annotate(total=Sum('total'))

    return render(request, 'resturant/table.html', {'tables':tables})

from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.db.models import Sum
from .models import Sale, SaleItem, Menu

def edit_table(request, order_id):
    sale = get_object_or_404(Sale, id=order_id)

    if request.method == "POST" and request.user.role in ["Manager", "Waiter"]:
        try:
            import json
            data = json.loads(request.body)
            
            # Debug: Log incoming data

            product_id = data.get("product_id")
            quantity = int(data.get("quantity", 1))

            # Validate input
            if not product_id or quantity < 1:
                return JsonResponse({"success": False, "message": "Invalid product or quantity."}, status=400)

            product = get_object_or_404(Menu, id=product_id)

            # Add or update items in the order
            sale_item, created = SaleItem.objects.get_or_create(
                sale=sale,
                product=product,
                defaults={
                    "quantity": quantity,
                    "price": product.price,
                    "total": product.price * quantity,
                }
            )

            if not created:
                # Waiters cannot modify existing items
                if request.user.role == "Waiter":
                    return JsonResponse({"success": False, "message": "Waiters cannot modify existing items."}, status=403)

                # Managers can modify items
                sale_item.quantity += quantity
                sale_item.total = sale_item.quantity * sale_item.price
                sale_item.save()

            # Update the sale's total
            sale.total = SaleItem.objects.filter(sale=sale).aggregate(total=Sum("total"))["total"] or 0
            sale.save()

            return JsonResponse({"success": True, "message": "Item added successfully."})

        except Exception as e:
            return JsonResponse({"success": False, "message": str(e)}, status=500)

    return JsonResponse({"success": False, "message": "Invalid request or insufficient permissions."}, status=403)

from .models import Table, Sale
import random
from random import randint

def table_orders(request, tableId):
    table = get_object_or_404(Table, id=tableId)
    sales = Sale.objects.filter( table_no = table, completed=True, done = False).prefetch_related("resturant_items")
    orders = [
        {
            "id": sale.id,
            "type": sale.type,
            "total": float(sale.total),
            "status": "Completed" if sale.completed else "Pending",
            "paid": sale.paid,
            "items": list(
                sale.resturant_items.values("product__name", "quantity", "price")
            ),
            "is_complimentary": sale.is_complimentary,

        }
        for sale in sales
    ]
    response = {"table_name": table.name, "orders": orders, "table_id": table.id}
    return JsonResponse(response)


from django.shortcuts import get_object_or_404
from django.http import JsonResponse

def order_items_view(request, order_id):
    """
    Fetch the items of a specific order and available products.
    """
    try:
        # Get the sale (order)
        sale = get_object_or_404(Sale, id=order_id)

        # Get the items in the sale
        items = sale.resturant_items.all().values(
            'id',  # SaleItem ID
            'product__name',  # Product name
            'product__id',  # Product ID
            'quantity',  # Quantity of the product in this sale
            'price',  # Price of the product
            'total'  # Total cost of this product in this sale
        )

        # Fetch available products (for adding new items)
        products = Menu.objects.all().values('id', 'name', 'price')

        return JsonResponse({
            "order_id": sale.id,
            "items": list(items),
            "products": list(products),
            'is_complimentary':sale.is_complimentary,  # Whether the product is complimentary
            'discount_amount':sale.discount,  # Discount on this product
        }, status=200)

    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


def table_done(request, tableId):
    table = get_object_or_404(Table, id=tableId)
    sales = Sale.objects.filter(table_no=table ,done = False)
    for sale in sales:
        sale.done = True
        sale.save()
    table.is_available = True
    table.save()
    return JsonResponse({"message": "Table marked as done."})





from django.http import JsonResponse
from .models import Table

@login_required
@require_POST
def add_table(request):
    if not is_manager(request):
        return JsonResponse({"success": False, "message": "Only managers can manage tables."}, status=403)
    name = request.POST.get("name")
    capacity = request.POST.get("capacity")
    is_available = request.POST.get("is_available") == "True"

    if not name or not capacity:
        return JsonResponse({"success": False, "message": "Name and capacity are required."}, status=400)
    try:
        capacity = int(capacity)
    except (TypeError, ValueError):
        return JsonResponse({"success": False, "message": "Capacity must be a number."}, status=400)
    if not 1 <= capacity <= 100:
        return JsonResponse({"success": False, "message": "Capacity must be between 1 and 100."}, status=400)

    try:
        Table.objects.create(
            name=name.strip()[:50], capacity=capacity,
            is_available=is_available, tenant=request.user.tenant)
        return JsonResponse({"success": True, "message": "Table added successfully."})
    except Exception:
        logger.exception('add_table failed')
        return JsonResponse({"success": False, "message": "Could not add the table (duplicate name?)."})





from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from .models import Table

def get_table(request, table_id):
    table = get_object_or_404(Table, id=table_id)
    return JsonResponse({
        "id": table.id,
        "name": table.name,
        "capacity": table.capacity,
        "is_available": table.is_available,
    })


# Update Table
def update_table(request):
    if request.method == "POST":
        table_id = request.POST.get("table_id")
        name = request.POST.get("name")
        capacity = request.POST.get("capacity")
        is_available = request.POST.get("is_available") == "True"

        table = get_object_or_404(Table, id=table_id)
        table.name = name
        table.capacity = capacity
        table.is_available = is_available
        table.save()

        return JsonResponse({"success": True, "message": "Table updated successfully!"})
    return JsonResponse({"success": False, "message": "Invalid request method."})

# Delete Table
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from .models import Table

def delete_table(request, table_id):
    if request.method == "POST":
        table = get_object_or_404(Table, id=table_id)
        table.delete()
        return JsonResponse({"success": True, "message": "Table deleted successfully."})
    return JsonResponse({"success": False, "message": "Invalid request method."}, status=400)


from django.shortcuts import render






from django.shortcuts import get_object_or_404
from decimal import Decimal
from django.http import JsonResponse

@login_required
@require_POST
def apply_discount(request):
    if not is_cashier_or_manager(request):
        return JsonResponse({"success": False, "message": "Not allowed."}, status=403)
    try:
        sale_id = request.POST.get("sale_id")
        discount = Decimal(request.POST.get("discount", 0))
        is_percentage = request.POST.get("is_percentage", "false").lower() == "true"

        sale = get_object_or_404(Sale, id=sale_id)

        if is_percentage:
            if not 0 <= discount <= 100:
                return JsonResponse({"success": False, "message": "Percentage discount must be between 0 and 100."}, status=400)
            discount = (discount / 100) * sale.total

        # A discount can never be negative or exceed the sale total
        if discount < 0:
            return JsonResponse({"success": False, "message": "Discount cannot be negative."}, status=400)
        if discount > sale.total + sale.discount:
            return JsonResponse({"success": False, "message": "Discount cannot exceed the sale total."}, status=400)

        sale.discount = discount
        sale.calculate_total()
        sale.save()

        return JsonResponse({"success": True, "message": "Discount applied successfully!", "total": float(sale.total)})
    except Exception:
        logger.exception('apply_discount failed')
        return JsonResponse({"success": False, "message": "Discount could not be applied."})
    



@login_required
@require_POST
def set_complimentary(request):
    # Only managers may comp an order
    if not is_manager(request):
        return JsonResponse({"success": False, "message": "Only managers can mark orders as complimentary."}, status=403)
    try:
        sale_id = request.POST.get("sale_id")
        sale = get_object_or_404(Sale, id=sale_id)

        with transaction.atomic():
            sale.is_complimentary = True
            sale.discount = sale.total  # Mark entire order as free
            sale.paid = True
            sale.completed = True
            sale.calculate_total()
            sale.save()

        try:
            for order in sale.resturant_items.all():
                subtract_ingredients_for_menu(order.product.id, order.quantity)
        except Exception:
            logger.warning('Stock deduction failed for sale %s', sale_id, exc_info=True)

        return JsonResponse({"success": True, "message": "Order marked as complimentary!"})
    except Exception:
        logger.exception('set_complimentary failed')
        return JsonResponse({"success": False, "message": "Could not mark the order as complimentary."})
    








def accounts_view(request):
    return render(request, 'resturant/accounts.html', {})

from django.http import JsonResponse
from django.db.models.functions import TruncDate, TruncMonth, TruncHour
from django.db.models import Sum

# Daily Sales Data Endpoint
def daily_sales(request):
    date = request.GET.get('date')
    if not date:
        return JsonResponse({'error': 'Date is required'}, status=400)
    
    daily_sales_data = (
        Sale.objects.filter(completed=True, date__date=date)
        .annotate(hour=TruncHour('date'))
        .values('hour')
        .annotate(total=Sum('total'))
        .order_by('hour')
    )
    
    labels = [entry['hour'].strftime('%I:%M %p') for entry in daily_sales_data]
    values = [float(entry['total']) for entry in daily_sales_data]

    return JsonResponse({'labels': labels, 'values': values})

# Monthly Sales Data Endpoint
def monthly_sales(request):
    month = request.GET.get('month')
    if not month:
        return JsonResponse({'error': 'Month is required'}, status=400)
    
    try:
        year, month = map(int, month.split('-'))
    except ValueError:
        return JsonResponse({'error': 'Invalid month format. Expected YYYY-MM.'}, status=400)
    
    monthly_sales_data = (
        Sale.objects.filter(completed=True, date__year=year, date__month=month)
        .annotate(sale_day=TruncDate('date'))  # Rename annotation to avoid conflict
        .values('sale_day')
        .annotate(total=Sum('total'))
        .order_by('sale_day')
    )
    
    labels = [entry['sale_day'].strftime('%Y-%m-%d') for entry in monthly_sales_data]
    values = [float(entry['total']) for entry in monthly_sales_data]

    return JsonResponse({'labels': labels, 'values': values})

from django.shortcuts import render
from django.db.models import Sum, F, FloatField
from .models import Sale, SaleItem

from django.http import JsonResponse
from django.shortcuts import render
from django.db.models import Sum, F, FloatField
from django.db.models.functions import TruncDate

# Import required libraries for export
import pandas as pd


from django.db.models import Sum, Q
from django.db.models.functions import TruncDate

from django.db.models import Sum, Q
from django.db.models.functions import TruncDate
from django.shortcuts import render
from django.db.models import Sum, F, FloatField
from django.db.models.functions import TruncDate
from .models import Sale, SaleItem, Payment


from django.db.models import Sum, F, FloatField, Q
from django.db.models.functions import TruncDate
from .models import Sale, SaleItem, Payment


def report_view(request):
    # Total Metrics
    total_sales = Sale.objects.filter(completed=True, paid=True).aggregate(total=Sum('total'))['total'] or 0

    # Payment breakdown totals
    payment_data = Payment.objects.filter(sale__paid=True)
    total_cash = payment_data.filter(payment_type="cash").aggregate(total=Sum('amount'))['total'] or 0
    total_transfer = payment_data.filter(payment_type="transfer").aggregate(total=Sum('amount'))['total'] or 0
    total_card = payment_data.filter(payment_type="card").aggregate(total=Sum('amount'))['total'] or 0
    # Food and Drink Sales Data
    food_drink_sales = (
    Sale.objects.filter(completed=True, paid=True)
    .annotate(sales_day=TruncDate('date'))
    .values('sales_day')
    .annotate(
        food_total=Sum('resturant_items__total', filter=Q(resturant_items__product__main_category='Food')),
        drink_total=Sum('resturant_items__total', filter=Q(resturant_items__product__main_category='Drink'))
    )
    .order_by('sales_day')
)

    food_drink_totals = {
        'food_total': sum(row['food_total'] or 0 for row in food_drink_sales),
        'drink_total': sum(row['drink_total'] or 0 for row in food_drink_sales),
        'total_sales': sum((row['food_total'] or 0) + (row['drink_total'] or 0) for row in food_drink_sales),
    }
 # Ensure that there are no two payments with the same sale ID, instead use the last payment
    from django.db.models import OuterRef, Subquery

    latest_payments = Payment.objects.filter(
        sale=OuterRef('sale')
    ).order_by('-date')

    
    # Payment Breakdown Data
    payment_breakdown = (
        Payment.objects.filter(sale__completed=True, sale__paid=True,id__in=Subquery(latest_payments.values('id')[:1]))
        .annotate(payment_day=TruncDate('sale__date'))
        .values('payment_day')
        .annotate(
            card_total=Sum('amount', filter=Q(payment_type='card')),
            transfer_total=Sum('amount', filter=Q(payment_type='transfer')),
            cash_total=Sum('amount', filter=Q(payment_type='cash')),
            total_payments=Sum('amount')
        )
        .order_by('payment_day')
    )
    payment_totals = {
        'card_total': sum(row['card_total'] or 0 for row in payment_breakdown),
        'transfer_total': sum(row['transfer_total'] or 0 for row in payment_breakdown),
        'cash_total': sum(row['cash_total'] or 0 for row in payment_breakdown),
        'total_payments': sum((row['card_total'] or 0) + (row['transfer_total'] or 0) + (row['cash_total'] or 0) for row in payment_breakdown),
        
    }

    context = {
        'food_drink_sales': food_drink_sales,
        'food_drink_totals': food_drink_totals,
        'payment_breakdown': payment_breakdown,
        'total_sales': total_sales,
        'total_cash': total_cash,
        'total_transfer': total_transfer,
        'total_food': food_drink_totals['food_total'],  # Add total food
        'total_drink': food_drink_totals['drink_total'],  # Add total drink
        'total_card': total_card,
        'payment_totals': payment_totals,
    }
    return render(request, 'resturant/report.html', context)

import pandas as pd
import pandas as pd
from django.http import HttpResponse
from django.db.models import Sum, F
from .models import Sale, SaleItem, Payment

import pandas as pd
from django.http import HttpResponse
from django.db.models import Sum, F, Q
from django.db.models.functions import TruncDate
from .models import Sale, SaleItem, Payment

def export_excel_food_drink(request):
    from django.db.models import Sum, Q
    from django.db.models.functions import TruncDate
    import pandas as pd
    from django.http import HttpResponse

    food_drink_data = (
        Sale.objects.filter(completed=True, paid=True)
        .annotate(sales_day=TruncDate('date'))
        .values('sales_day')
        .annotate(
            food_total=Sum('resturant_items__total', filter=Q(resturant_items__product__main_category='Food')),
            drink_total=Sum('resturant_items__total', filter=Q(resturant_items__product__main_category='Drink'))
        )
        .order_by('sales_day')
    )
    df = pd.DataFrame(list(food_drink_data))
    df['Total Sales'] = df['food_total'] + df['drink_total']

    # Export to Excel
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename="food_drink_sales.xlsx"'

    with pd.ExcelWriter(response, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name="Food & Drink Sales")

    return response


def export_excel_payment(request):
    from django.db.models import Sum, Q
    from django.db.models.functions import TruncDate
    import pandas as pd
    from django.http import HttpResponse

    payment_data = (
        Payment.objects.filter(sale__completed=True, sale__paid=True)
        .annotate(payment_day=TruncDate('sale__date'))
        .values('payment_day')
        .annotate(
            card_total=Sum('amount', filter=Q(payment_type='card')),
            transfer_total=Sum('amount', filter=Q(payment_type='transfer')),
            cash_total=Sum('amount', filter=Q(payment_type='cash'))
        )
        .order_by('payment_day')
    )
    df = pd.DataFrame(list(payment_data))
    df['Total Payments'] = df[['card_total', 'transfer_total', 'cash_total']].sum(axis=1)

    # Export to Excel
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename="payment_breakdown.xlsx"'

    with pd.ExcelWriter(response, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name="Payment Breakdown")

    return response











from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
from django.db.models import Sum, Q
from django.db.models.functions import TruncDate
from .models import Sale, Payment
from docx import Document

    

def export_report_word_DOC(request):
        # Fetch Data
    food_drink_sales = (
        Sale.objects.filter(completed=True, paid=True)
        .annotate(sales_day=TruncDate('date'))
        .values('sales_day')
        .annotate(
            food_total=Sum('resturant_items__total', filter=Q(resturant_items__product__main_category="Food")),
            drink_total=Sum('resturant_items__total', filter=Q(resturant_items__product__main_category="Drink")),
        )
    )
    food_drink_totals = {
        'food_total': sum(row['food_total'] or 0 for row in food_drink_sales),
        'drink_total': sum(row['drink_total'] or 0 for row in food_drink_sales),
        'total_sales': sum((row['food_total'] or 0) + (row['drink_total'] or 0) for row in food_drink_sales),
    }

    payment_breakdown = (
        Payment.objects.filter(sale__completed=True, sale__paid=True)
        .annotate(payment_day=TruncDate('sale__date'))
        .values('payment_day')
        .annotate(
            card_total=Sum('amount', filter=Q(payment_type='card')),
            transfer_total=Sum('amount', filter=Q(payment_type='transfer')),
            cash_total=Sum('amount', filter=Q(payment_type='cash')),
            total_payments=Sum('amount'),
        )
    )
    payment_totals = {
        'card_total': sum(row['card_total'] or 0 for row in payment_breakdown),
        'transfer_total': sum(row['transfer_total'] or 0 for row in payment_breakdown),
        'cash_total': sum(row['cash_total'] or 0 for row in payment_breakdown),
        'total_payments': sum(
            (row['card_total'] or 0) + (row['transfer_total'] or 0) + (row['cash_total'] or 0) for row in payment_breakdown
        ),
    }

    # Create Word Document
    doc = Document()
    doc.add_heading('Sales Report', level=1)

    # Summary Section
    doc.add_heading('Summary', level=2)
    doc.add_paragraph(f"Total Sales: ₦{food_drink_totals['total_sales']:,}")
    doc.add_paragraph(f"Total Cash: ₦{payment_totals['cash_total']:,}")
    doc.add_paragraph(f"Total Transfer: ₦{payment_totals['transfer_total']:,}")
    doc.add_paragraph(f"Total Card: ₦{payment_totals['card_total']:,}")
    doc.add_paragraph(f"Total Food: ₦{food_drink_totals['food_total']:,}")
    doc.add_paragraph(f"Total Drink: ₦{food_drink_totals['drink_total']:,}")

    # Food and Drink Sales Table
    doc.add_heading('Food and Drink Sales', level=2)
    table = doc.add_table(rows=1, cols=4)
    table.style = 'Table Grid'
    hdr_cells = table.rows[0].cells
    hdr_cells[0].text = 'Date'
    hdr_cells[1].text = 'Food Sales (₦)'
    hdr_cells[2].text = 'Drink Sales (₦)'
    hdr_cells[3].text = 'Total Sales (₦)'
    for row in food_drink_sales:
        row_cells = table.add_row().cells
        row_cells[0].text = row['sales_day'].strftime('%Y-%m-%d')
        row_cells[1].text = f"₦{row['food_total'] or 0:,}"
        row_cells[2].text = f"₦{row['drink_total'] or 0:,}"
        row_cells[3].text = f"₦{(row['food_total'] or 0) + (row['drink_total'] or 0):,}"

    # Payment Breakdown Table
    doc.add_heading('Payment Breakdown', level=2)
    table = doc.add_table(rows=1, cols=5)
    table.style = 'Table Grid'
    hdr_cells = table.rows[0].cells
    hdr_cells[0].text = 'Date'
    hdr_cells[1].text = 'Card Payments (₦)'
    hdr_cells[2].text = 'Transfer Payments (₦)'
    hdr_cells[3].text = 'Cash Payments (₦)'
    hdr_cells[4].text = 'Total Payments (₦)'
    for row in payment_breakdown:
        row_cells = table.add_row().cells
        row_cells[0].text = row['payment_day'].strftime('%Y-%m-%d')
        row_cells[1].text = f"₦{row['card_total'] or 0:,}"
        row_cells[2].text = f"₦{row['transfer_total'] or 0:,}"
        row_cells[3].text = f"₦{row['cash_total'] or 0:,}"
        row_cells[4].text = f"₦{(row['card_total'] or 0) + (row['transfer_total'] or 0) + (row['cash_total'] or 0):,}"

    # Save Document to HTTP Response
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    response['Content-Disposition'] = 'attachment; filename="sales_report.docx"'
    doc.save(response)
    return response







# def export_pdf_report(request):
#     # Render HTML
#     sales_data = Sale.objects.all()
#     html_content = render_to_string('restaurant/pdf_template.html', {'sales': sales_data})
    
    # Convert to PDF
    # pdf = HTML(string=html_content).write_pdf()

    # response = HttpResponse(pdf, content_type='application/pdf')
    # response['Content-Disposition'] = 'attachment; filename="sales_report.pdf"'
    # return response

    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import Table, TableStyle
    from reportlab.lib import colors

from xhtml2pdf import pisa
from django.template.loader import render_to_string
from django.http import HttpResponse

def export_report_pdf(request):
    # Fetch data as before
    food_drink_sales = (
        Sale.objects.filter(completed=True, paid=True)
        .annotate(sales_day=TruncDate('date'))
        .values('sales_day')
        .annotate(
            food_total=Sum('resturant_items__total', filter=Q(resturant_items__product__main_category="Food")),
            drink_total=Sum('resturant_items__total', filter=Q(resturant_items__product__main_category="Drink")),
        )
    )
    food_drink_totals = {
        'food_total': sum(row['food_total'] or 0 for row in food_drink_sales),
        'drink_total': sum(row['drink_total'] or 0 for row in food_drink_sales),
        'total_sales': sum((row['food_total'] or 0) + (row['drink_total'] or 0) for row in food_drink_sales),
    }

    payment_breakdown = (
        Payment.objects.filter(sale__completed=True, sale__paid=True)
        .annotate(payment_day=TruncDate('sale__date'))
        .values('payment_day')
        .annotate(
            card_total=Sum('amount', filter=Q(payment_type='card')),
            transfer_total=Sum('amount', filter=Q(payment_type='transfer')),
            cash_total=Sum('amount', filter=Q(payment_type='cash')),
            total_payments=Sum('amount'),
        )
    )
    payment_totals = {
        'card_total': sum(row['card_total'] or 0 for row in payment_breakdown),
        'transfer_total': sum(row['transfer_total'] or 0 for row in payment_breakdown),
        'cash_total': sum(row['cash_total'] or 0 for row in payment_breakdown),
        'total_payments': sum((row['card_total'] or 0) + (row['transfer_total'] or 0) + (row['cash_total'] or 0) for row in payment_breakdown),
    }

    # Render template to HTML
    html_content = render_to_string('resturant/pdf_report.html', {
        'food_drink_sales': food_drink_sales,
        'food_drink_totals': food_drink_totals,
        'payment_breakdown': payment_breakdown,
        'payment_totals': payment_totals,
    })

    # Convert HTML to PDF
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="sales_report.pdf"'

    pisa_status = pisa.CreatePDF(html_content, dest=response)

    if pisa_status.err:
        return HttpResponse('An error occurred while generating the PDF.', status=500)

    return response

from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from users.models import CustomUser

from .forms import StaffForm

@login_required
def staff_management(request):
    if request.user.role != "Manager" and not request.user.is_superuser:  # Only managers can access
        return JsonResponse({"error": "Unauthorized access."}, status=403)

    # Fetch all users for testing (remove this line after debugging)
    staffs = CustomUser.objects.filter(section="restaurant")
    if request.user.tenant_id:
        staffs = staffs.filter(tenant=request.user.tenant)

    # Create a form instance for each staff
    staff_forms = []
    for staff in staffs:
        form = StaffForm(instance=staff)
        staff_forms.append((staff, form))
    
    return render(request, 'resturant/staff_management.html', {'staffs': staffs,'staff_forms': staff_forms})

@login_required
def get_staff_form(request, staff_id):
    if request.user.role != "Manager" and not request.user.is_superuser:
        return JsonResponse({"error": "Unauthorized access."}, status=403)
    
    try:
        staff_qs = CustomUser.objects.filter(id=staff_id, section="restaurant")
        if request.user.tenant_id:
            staff_qs = staff_qs.filter(tenant=request.user.tenant)
        staff = staff_qs.get()
        form = StaffForm(instance=staff)
        return render(request, 'resturant/partials/staff_form.html', {'form': form})
    except CustomUser.DoesNotExist:
        return JsonResponse({"error": "Staff not found."}, status=404)


@login_required
def edit_staff(request, staff_id):
    if request.method == "POST" and (request.user.role == "Manager" or request.user.is_superuser):
        try:
            staff_qs = CustomUser.objects.filter(id=staff_id, section="restaurant")
            if request.user.tenant_id:
                staff_qs = staff_qs.filter(tenant=request.user.tenant)
            staff = staff_qs.get()
            form = StaffForm(request.POST, instance=staff)
            if form.is_valid():
                form.save()
                return JsonResponse({"success": True, "message": "Staff details updated successfully."})
            else:
                return JsonResponse({"success": False, "message": "Invalid form data.", "errors": form.errors})
        except CustomUser.DoesNotExist:
            return JsonResponse({"success": False, "message": "Staff not found."}, status=404)
    return JsonResponse({"success": False, "message": "Unauthorized access."}, status=403)


from django.shortcuts import render, get_object_or_404, redirect
from django.forms import inlineformset_factory
from django.contrib import messages
from .models import Sale, SaleItem
from .forms import SaleForm, SaleItemForm


def edit_sale(request, sale_id):
    sale = get_object_or_404(Sale, id=sale_id)
    SaleItemFormSet = inlineformset_factory(Sale, SaleItem, form=SaleItemForm, extra=0, can_delete=True)

    if request.method == 'POST':
        sale_form = SaleForm(request.POST, instance=sale)
        formset = SaleItemFormSet(request.POST, instance=sale)

        if sale_form.is_valid() and formset.is_valid():
            sale_form.save()
            formset.save()
            messages.success(request, 'Sale updated successfully!')
            return redirect('edit_sale', sale_id=sale.id)
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        sale_form = SaleForm(instance=sale)
        formset = SaleItemFormSet(instance=sale)

    context = {
        'sale_form': sale_form,
        'formset': formset,
        'sale': sale
    }
    return render(request, 'resturant/sales/edit_sale.html', context)


from .models import Stock
from .forms import StockForm

@login_required
def stock_list(request):
    stocks = Stock.objects.all()
    return render(request, 'resturant/stock/list.html', {'stocks': stocks, 'name':'stock'})

@login_required
def add_stocks(request):
    if not is_manager(request):
        messages.error(request, "You don't have permission to upload stock.")
        return redirect('resturant_stock_list')

    user = request.user
    if request.method == "POST":
        form = StockForm(request.POST, request.FILES)
        if form.is_valid():
            # Save the form but don't commit to the database yet
            stock_item = form.save(commit=False)
            # Associate the logged-in staff and business with the stock
            stock_item.tenant = user.tenant
            stock_item.save()
            messages.success(request, "stock item added successfully!")
            return redirect('resturant_stock_list')
    else:
        form = StockForm()

    return render(request, 'resturant/stock/add.html', {'form': form, 'name':'stock'})

# Update Stock View
@login_required
def update_stock(request, pk):
    if not is_manager(request):
        return JsonResponse({"success": False, "message": "Not allowed."}, status=403)
    item = get_object_or_404(Stock, pk=pk)
    if request.method == "POST":
        form = StockForm(request.POST, instance=item)
        if form.is_valid():
            form.save()
            # Respond to AJAX request with success message
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({"success": True, "message": "stock item updated successfully!"})
            messages.success(request, "stock item updated successfully!")
            return redirect('resturant_stock_list')
        else:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({"success": False, "errors": form.errors})
    else:
        form = StockForm(instance=item)
    return render(request, 'resturant/stock/update_stock.html', {'form': form, 'item':item})


# Delete stock View
@login_required
def delete_stock(request, pk):
    if not is_manager(request):
        return JsonResponse({"success": False, "message": "Not allowed."}, status=403)
    item = get_object_or_404(Stock, pk=pk)
    if request.method == "POST":
        item.delete()
        # Respond to AJAX request with success message
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({"success": True, "message": "stock item deleted successfully!"})
        messages.success(request, "stock item deleted successfully!")
        return redirect('resturant_stock_list')
    return render(request, 'resturant/stock/delete_stock.html', {'item': item})




from .models import Recipe, RecipeIngredient
from .forms import RecipeForm, RecipeIngredientForm

@login_required
def recipe_list(request):
    recipes = Recipe.objects.all()
    return render(request, 'resturant/recipe/list.html', {'recipes': recipes, 'name':'recipe'})

@login_required
def add_recipes(request):
    if not is_manager(request):
        messages.error(request, "You don't have permission to upload recipes.")
        return redirect('resturant_recipe_list')

    user = request.user
    if request.method == "POST":
        form = RecipeForm(request.POST, request.FILES)
        if form.is_valid():
            # Save the form but don't commit to the database yet
            recipe_item = form.save(commit=False)
            # Associate the recipe with this business
            recipe_item.tenant = user.tenant
            recipe_item.save()
            messages.success(request, "recipe item added successfully!")
            return redirect('resturant_recipe_list')
    else:
        form = RecipeForm()

    return render(request, 'resturant/recipe/add.html', {'form': form, 'name':'recipe'})

def update_recipe(request, pk):
    recipe = get_object_or_404(Recipe, id=pk)
    RecipeIngredientFormSet = inlineformset_factory(Recipe, RecipeIngredient, form=RecipeIngredientForm, extra=1, can_delete=True)
    Ingredientform = RecipeIngredientForm(request.POST)

    if request.method == 'POST':
        recipe_form = RecipeForm(request.POST, instance=recipe)
        formset = RecipeIngredientFormSet(request.POST, instance=recipe)
        if formset.is_valid() and recipe_form.is_valid():
            recipe_form.save()
            formset.save()
            messages.success(request, 'Recipe updated successfully!')
            return redirect('resturant_update_recipe', pk=recipe.id)
        else:
            messages.error(request, 'Please correct the errors below.')

    recipe_form = RecipeForm(instance=recipe)
    formset = RecipeIngredientFormSet(instance=recipe)
    context = {
        'recipe_form': recipe_form,
        'formset': formset,
        'recipe': recipe,
        'Ingredientform': Ingredientform
    }
    return render(request, 'resturant/recipe/update_recipe.html', context)

# Delete recipe View
def delete_recipe(request, pk):
    item = get_object_or_404(Recipe, pk=pk)
    if request.method == "POST":
        item.delete()
        # Respond to AJAX request with success message
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({"success": True, "message": "recipe item deleted successfully!"})
        messages.success(request, "recipe item deleted successfully!")
        return redirect('resturant_recipe_list')
    return render(request, 'resturant/recipe/delete_recipe.html', {'item': item})


def add_recipe_ingredient(request, pk):
    if request.method == "POST" and request.headers.get('x-requested-with') == 'XMLHttpRequest':
        recipe = get_object_or_404(Recipe, pk=pk)
        ingredient_name = request.POST.get('new_ingredient')
        quantity = request.POST.get('new_quantity')
        unit = request.POST.get('unit')

        # Validate input
        if not ingredient_name or not quantity or not unit:
            return JsonResponse({'error': 'All fields are required.'}, status=400)

        # Check if the ingredient exists in Stock
        stock_item = Stock.objects.filter(name__iexact=ingredient_name).first()
        if not stock_item:
            return JsonResponse({'error': f"Ingredient '{ingredient_name}' does not exist in the inventory."}, status=404)

        # Create RecipeIngredient
        RecipeIngredient.objects.create(
            recipe=recipe,
            ingredient=stock_item,
            quantity=quantity
        )
        return JsonResponse({'message': f"Ingredient '{ingredient_name}' added successfully!"}, status=200)

    return JsonResponse({'error': 'Invalid request method or content type.'}, status=400)






from .models import Unit,IngredientUnitConvertion
from .forms import IngredientUnitConvertionForm, UnitForm

@login_required
def unit_list(request):
    units = Unit.objects.all()
    return render(request, 'resturant/unit/list.html', {'units': units, 'name':'unit'})

@login_required
def add_unit(request):
    # Check if the user has an associated staff profile
    try:
        user = request.user
    except AttributeError:
        messages.error(request, "You don't have permission to upload unit.")
        return redirect('resturant_unit_list')

    if request.method == "POST":
        form = UnitForm(request.POST, request.FILES)
        if form.is_valid():
            # Save the form but don't commit to the database yet
            unit_item = form.save(commit=False)
            # Associate the logged-in staff with the unit
            unit_item.staff = user
            unit_item.save()
            messages.success(request, "unit item added successfully!")
            return redirect('resturant_unit_list')
    else:
        form = UnitForm()

    return render(request, 'resturant/unit/add.html', {'form': form, 'name':'unit'})

def update_unit(request, pk):
    unit = get_object_or_404(Unit, id=pk)

    if request.method == 'POST':
        unit_form = UnitForm(request.POST, instance=unit)
        if unit_form.is_valid():
            unit_form.save()
            messages.success(request, 'Unit updated successfully!')
            return redirect('resturant_unit_list')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        unit_form = UnitForm(instance=unit)

    context = {
        'unit_form': unit_form,
        'unit': unit,
    }
    return render(request, 'resturant/unit/update_unit.html', context)

# Delete unit View
def delete_unit(request, pk):
    item = get_object_or_404(Unit, pk=pk)
    if request.method == "POST":
        item.delete()
        # Respond to AJAX request with success message
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({"success": True, "message": "unit item deleted successfully!"})
        messages.success(request, "unit item deleted successfully!")
        return redirect('resturant_unit_list')
    return render(request, 'resturant/unit/delete_unit.html', {'item': item})


def add_unit_ingredient(request, pk):
    if request.method == "POST" and request.headers.get('x-requested-with') == 'XMLHttpRequest':
        unit = get_object_or_404(Unit, pk=pk)
        ingredient_name = request.POST.get('new_ingredient')
        quantity = request.POST.get('new_quantity')
        unit = request.POST.get('unit')

        # Validate input
        if not ingredient_name or not quantity or not unit:
            return JsonResponse({'error': 'All fields are required.'}, status=400)

        # Check if the ingredient exists in Stock
        stock_item = Stock.objects.filter(name__iexact=ingredient_name).first()
        if not stock_item:
            return JsonResponse({'error': f"Ingredient '{ingredient_name}' does not exist in the inventory."}, status=404)

        # Create IngredientUnitConvertion
        IngredientUnitConvertion.objects.create(
            unit=unit,
            ingredient=stock_item,
            quantity=quantity
        )
        return JsonResponse({'message': f"Ingredient '{ingredient_name}' added successfully!"}, status=200)

    return JsonResponse({'error': 'Invalid request method or content type.'}, status=400)

from .models import Unit

def ingredient_unit_convertion_list(request, pk):
    units = Unit.objects.all()
    stock = get_object_or_404(Stock, pk=pk)
    convertions = IngredientUnitConvertion.objects.filter(ingredient=stock)
    if request.method == "POST":
        form = IngredientUnitConvertionForm(request.POST)
        if form.is_valid():
            unit2 = form.cleaned_data['unit2']
            quantity = form.cleaned_data['quantity']

            # Create IngredientUnitConvertion
            IngredientUnitConvertion.objects.create(
                ingredient=stock,
                unit1=stock.unit,
                unit2=unit2,
                quantity=quantity
            )
            return redirect('resturant_ingredient_unit_convertion_list', pk=pk)
        else:
            return JsonResponse({'error': 'Invalid form data.', 'errors': form.errors}, status=400)
    return render(request, 'resturant/unit/convert_unit.html', {'form': IngredientUnitConvertionForm(), 'stock': stock, 'convertions': convertions, 'units': units})


def update_ingredient_unit_convertion(request, pk):
    units = Unit.objects.all()
    convertion = get_object_or_404(IngredientUnitConvertion, pk=pk)
    stock = convertion.ingredient
    if request.method == "POST":
        form = IngredientUnitConvertionForm(request.POST, instance=convertion)
        if form.is_valid():
            form.save()
            return redirect('resturant_ingredient_unit_convertion_list', pk=convertion.ingredient.id)
        else:
            return JsonResponse({'error': 'Invalid form data.', 'errors': form.errors}, status=400)
    return render(request, 'resturant/unit/convert_unit.html', { 'stock': stock,'form': IngredientUnitConvertionForm(instance=convertion), 'convertion': convertion, 'units': units})

def delete_ingredient_unit_convertion(request, pk):
    convertion = get_object_or_404(IngredientUnitConvertion, pk=pk)
    ingredient_id = convertion.ingredient.id
    convertion.delete()
    return redirect('resturant_ingredient_unit_convertion_list', pk=ingredient_id)


from .models import Purchase
from .forms import PurchaseForm

def record_purchase(request):
    if request.method == 'POST':
        form = PurchaseForm(request.POST)
        if form.is_valid():
            purchase = form.save(commit=False)
            purchase.purchased_by = request.user  # Save the user who made the purchase
            purchase.save()
            
            # Update stock quantity
            stock_item = purchase.stock
            stock_item.quantity += purchase.quantity
            stock_item.save()

            messages.success(request, 'Purchase recorded successfully!')
            return redirect('record_purchase')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = PurchaseForm()

    purchases = Purchase.objects.all().order_by('-purchase_date')
    return render(request, 'resturant/purchase_form.html', {'form': form, 'purchases': purchases})

