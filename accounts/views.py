from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from .decorators import buyer_required, seller_required
from .forms import (
    AddressForm,
    BuyerProfileForm,
    BuyerRegistrationForm,
    RoleLoginForm,
    SellerRegistrationForm,
)
from .models import Address

User = get_user_model()


# -------------------- BUYER AUTH & ACCOUNT --------------------

def buyer_register(request):
    if request.user.is_authenticated and request.user.role == User.Role.CUSTOMER:
        return redirect('home')
    if request.method == 'POST':
        form = BuyerRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.role = User.Role.CUSTOMER
            user.email = form.cleaned_data['email']
            user.save()
            login(request, user)
            messages.success(request, 'Account created successfully! Welcome to BazaarHub.')
            return redirect('home')
    else:
        form = BuyerRegistrationForm()
    return render(request, 'accounts/buyer_register.html', {'form': form})


def buyer_login(request):
    if request.user.is_authenticated and request.user.role == User.Role.CUSTOMER:
        return redirect('home')
    if request.method == 'POST':
        form = RoleLoginForm(request.POST)
        if form.is_valid():
            user = authenticate(
                request,
                username=form.cleaned_data['username'],
                password=form.cleaned_data['password'],
            )
            if user is None:
                messages.error(request, 'Invalid username or password, or account is blocked.')
            elif user.role != User.Role.CUSTOMER:
                messages.error(request, 'Please use a Buyer account to sign in here.')
            else:
                login(request, user)
                messages.success(request, f'Welcome back, {user.username}!')
                return redirect('home')
    else:
        form = RoleLoginForm()
    return render(request, 'accounts/buyer_login.html', {'form': form})


@require_POST
def buyer_logout(request):
    logout(request)
    messages.info(request, 'You have been logged out.')
    return redirect('home')


@buyer_required
def buyer_profile(request):
    if request.method == 'POST':
        form = BuyerProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Profile updated successfully.')
            return redirect('buyer_profile')
    else:
        form = BuyerProfileForm(instance=request.user)
    return render(request, 'accounts/buyer_profile.html', {'form': form})


@buyer_required
def buyer_addresses(request):
    addresses = Address.objects.filter(user=request.user).order_by('-is_default', '-created_at')
    return render(request, 'accounts/buyer_addresses.html', {'addresses': addresses})


@buyer_required
def address_add(request):
    if request.method == 'POST':
        form = AddressForm(request.POST)
        if form.is_valid():
            addr = form.save(commit=False)
            addr.user = request.user
            if not Address.objects.filter(user=request.user).exists():
                addr.is_default = True
            addr.save()
            messages.success(request, 'Delivery address added.')
            return redirect('buyer_addresses')
    else:
        form = AddressForm()
    return render(request, 'accounts/address_form.html', {'form': form, 'mode': 'Add'})


@buyer_required
def address_edit(request, pk):
    addr = get_object_or_404(Address, pk=pk, user=request.user)
    if request.method == 'POST':
        form = AddressForm(request.POST, instance=addr)
        if form.is_valid():
            form.save()
            messages.success(request, 'Delivery address updated.')
            return redirect('buyer_addresses')
    else:
        form = AddressForm(instance=addr)
    return render(request, 'accounts/address_form.html', {'form': form, 'mode': 'Edit'})


@buyer_required
@require_POST
def address_delete(request, pk):
    addr = get_object_or_404(Address, pk=pk, user=request.user)
    addr.delete()
    messages.info(request, 'Address removed.')
    return redirect('buyer_addresses')


@buyer_required
@require_POST
def address_set_default(request, pk):
    addr = get_object_or_404(Address, pk=pk, user=request.user)
    addr.is_default = True
    addr.save()
    messages.success(request, 'Default delivery address updated.')
    return redirect('buyer_addresses')


# -------------------- SELLER AUTH --------------------

def seller_register(request):
    if request.user.is_authenticated and request.user.role == User.Role.VENDOR:
        return redirect('seller_dashboard')
    if request.method == 'POST':
        form = SellerRegistrationForm(request.POST)
        if form.is_valid():
            form.create_vendor()
            messages.success(
                request,
                'Seller account registered! You can access the dashboard after Admin approval.',
            )
            return redirect('seller_login')
    else:
        form = SellerRegistrationForm()
    return render(request, 'vendor/seller_register.html', {'form': form})


def seller_login(request):
    if request.user.is_authenticated and request.user.role == User.Role.VENDOR:
        profile = getattr(request.user, 'vendor_profile', None)
        if profile and profile.is_approved:
            return redirect('seller_dashboard')
        return redirect('seller_pending_approval')
    if request.method == 'POST':
        form = RoleLoginForm(request.POST)
        if form.is_valid():
            user = authenticate(
                request,
                username=form.cleaned_data['username'],
                password=form.cleaned_data['password'],
            )
            if user is None:
                messages.error(request, 'Invalid credentials or account is blocked.')
            elif user.role != User.Role.VENDOR or not hasattr(user, 'vendor_profile'):
                messages.error(request, 'This is not a valid Seller account.')
            else:
                login(request, user)
                if user.vendor_profile.is_approved:
                    return redirect('seller_dashboard')
                return redirect('seller_pending_approval')
    else:
        form = RoleLoginForm()
    return render(request, 'vendor/seller_login.html', {'form': form})


@seller_required(require_approved=False)
def seller_pending_approval(request):
    if request.user.vendor_profile.is_approved:
        return redirect('seller_dashboard')
    return render(request, 'vendor/pending_approval.html')


@require_POST
def seller_logout(request):
    logout(request)
    messages.info(request, 'Logged out from Seller Hub.')
    return redirect('seller_login')


# -------------------- ADMIN AUTH --------------------

def admin_login(request):
    if request.user.is_authenticated and (
        request.user.role == User.Role.ADMIN or request.user.is_superuser
    ):
        return redirect('admin_dashboard')
    if request.method == 'POST':
        form = RoleLoginForm(request.POST)
        if form.is_valid():
            user = authenticate(
                request,
                username=form.cleaned_data['username'],
                password=form.cleaned_data['password'],
            )
            if user is None:
                messages.error(request, 'Invalid credentials or account is disabled.')
            elif user.role != User.Role.ADMIN and not user.is_superuser:
                messages.error(request, 'Admin access only.')
            else:
                login(request, user)
                return redirect('admin_dashboard')
    else:
        form = RoleLoginForm()
    return render(request, 'admin_panel/admin_login.html', {'form': form})


@require_POST
def admin_logout(request):
    logout(request)
    messages.info(request, 'Logged out from HQ Admin.')
    return redirect('admin_login')
