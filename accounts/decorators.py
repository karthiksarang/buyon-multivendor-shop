from functools import wraps
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def buyer_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('buyer_login')
        if request.user.role != 'customer' or not request.user.is_active:
            raise PermissionDenied("Buyer access only.")
        return view_func(request, *args, **kwargs)
    return wrapper


def seller_required(require_approved=True):
    # Usage: @seller_required()
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('seller_login')
            if request.user.role != 'vendor' or not request.user.is_active:
                raise PermissionDenied("Seller access only.")
            profile = getattr(request.user, 'vendor_profile', None)
            if not profile:
                raise PermissionDenied("Vendor profile missing.")
            if require_approved and not profile.is_approved:
                return redirect('seller_pending_approval')
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator


def admin_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('admin_login')
        if not request.user.is_active or (
            request.user.role != 'admin' and not request.user.is_superuser
        ):
            raise PermissionDenied("Admin access only.")
        return view_func(request, *args, **kwargs)
    return wrapper
