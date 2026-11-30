import base64
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate, logout
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.http import HttpResponseForbidden
import json
from .models import CustomUser
from .forms import UserRegistrationForm, UserUpdateForm

@login_required
def users(request):
    if not request.user.is_staff and request.user.role != 'IT Manager':
        return HttpResponseForbidden("You do not have permission to create a user.")
    custom_user = CustomUser.objects.exclude(is_staff=True)
    # Tenant users only see staff of their own business
    if request.user.tenant_id:
        custom_user = custom_user.filter(tenant=request.user.tenant)
    form = UserRegistrationForm()
    return render(request, 'users/index.html', {'custom_user': custom_user, 'form':form})

# User registration view
@login_required
def add_user(request):
    if not request.user.is_staff and request.user.role != 'IT Manager':
        return HttpResponseForbidden("You do not have permission to create a user.")
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            f = form.save(commit=False)
            f.created_by = request.user
            # Staff created inside a business belong to that business
            f.tenant = request.user.tenant
            form.save()
    return redirect('customusers')  # Redirect to the dashboard

def choose_section(request):
    user = request.user
    if user.is_superuser:
        # Platform admin has no business role: show the real
        # manager dashboard (across all businesses) instead of
        # the unpopulated theme landing page.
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

    return redirect('dashboard')

# User login view
def login_user(request):
    from django.conf import settings as dj_settings
    ctx = {'single_mode': dj_settings.EMANAGE_MODE == 'single'}
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect('choose_section')  # Redirect to the dashboard
        else:
            return render(request, 'users/signin-2.html', {**ctx, 'error': 'Invalid credentials'})
    return render(request, 'users/signin-2.html', ctx)


# Business signup view: creates a new tenant and its owner account
def signup(request):
    from django.conf import settings as dj_settings
    if dj_settings.EMANAGE_MODE == 'single':
        # Local single-business edition: there is no public self-service
        # sign-up. The manager creates staff accounts inside the app.
        return redirect('login')
    if request.user.is_authenticated:
        return redirect('choose_section')
    from .forms import BusinessSignupForm
    if request.method == 'POST':
        form = BusinessSignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('choose_section')
    else:
        form = BusinessSignupForm()
    return render(request, 'users/signup.html', {'form': form})

# User logout view
def logout_user(request):
    logout(request)
    return redirect('login')  # Redirect to the login page

# User profile view
@login_required
def profile(request):
    user = request.user
    if request.method == 'POST':
        form = UserUpdateForm(request.POST, request.FILES, instance=user)
        if form.is_valid():
            form.save()
            return redirect('profile')  # Reload the profile page
    else:
        form = UserUpdateForm(instance=user)
    return render(request, 'users/profile.html', {'form': form})

# Dashboard view
@login_required
def dashboard(request):
    return redirect('choose_section')


@login_required
def face_auth(request):
    # Face recognition login was disabled during the security hardening:
    # the route stays so old links do not break, but it can never grant a
    # session. Password sign-in is the only way into the system.
    return redirect('choose_section')

# The experimental face-authentication implementation (OpenCV /
# face_recognition) was removed: the view above intentionally does nothing.
