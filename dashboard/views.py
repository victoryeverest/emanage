from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required



# Create your views here.
@login_required
def index(request):
    user = request.user
    if user.is_superuser:
        return redirect('resturant_dashboard')
    if user.role == 'Cashier':
        if user.section == 'arcade':
            return redirect('arcade_cashier')
        elif user.section.title() == 'Restaurant':
            return redirect('resturant_cashier')
        elif user.section.lower() == 'cosmetic_store':
            return redirect('beauty_cashier')
        elif user.section.lower() == 'salon':
            return redirect('salon_cashier')
        elif user.section.lower() == 'fashion':
            return redirect('fashion_cashier')
        elif user.section.lower() == 'lounge':
            return redirect('lounge_cashier')
        elif user.section.lower() == 'spa':
            return redirect('spa_cashier')
    elif user.role == "Manager":
        if user.section == 'arcade':
            return redirect('arcade_manager')
        elif user.section.title() == 'Restaurant':
            return redirect('resturant_dashboard')
        elif user.section.lower() == 'cosmetic_store':
            return redirect('beauty_manager')
        # elif user.section.lower() == 'salon':
        #     return redirect('salon_manager')
        # elif user.section.lower() == 'fashion':
        #     return redirect('fashion_manager')
        # elif user.section.lower() == 'lounge':
        #     return redirect('lounge_manager')
        # elif user.section.lower() == 'spa':
        #     return redirect('spa_manager')
    elif user.role == 'Waiter':
        if user.section.title() == 'Restaurant':
            return redirect('resturant_waiter')
    return render(request, 'index.html')

from django.shortcuts import render

def custom_404(request, exception):
    return render(request, '404.html', status=404)

def custom_500(request):
    return render(request, '500.html', status=500)

def custom_403(request, exception):
    return render(request, '403.html', status=403)

def custom_400(request, exception):
    return render(request, '400.html', status=400)

