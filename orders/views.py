from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from catalog.models import Category, ProductVariant
from .models import Order, SubOrder


def _parent_categories():
    return list(Category.objects.filter(parent__isnull=True).order_by('name'))


@login_required(login_url='buyer_login')
def my_orders(request):
    orders = list(
        Order.objects.filter(customer=request.user)
        .prefetch_related('suborders__vendor', 'suborders__items__product')
        .order_by('-created_at')
    )
    return render(
        request,
        'orders/my_orders.html',
        {
            'orders': orders,
            'parent_categories': _parent_categories(),
        },
    )


@login_required(login_url='buyer_login')
def order_detail(request, order_id):
    order = get_object_or_404(
        Order.objects.prefetch_related('suborders__vendor', 'suborders__items__product', 'suborders__items__variant'),
        pk=order_id,
        customer=request.user,
    )
    suborders = list(order.suborders.all())
    delivery_fee = max(Decimal('0.00'), order.total_amount - (order.subtotal - order.discount_amount))
    can_cancel = bool(suborders) and all(so.status == SubOrder.Status.PENDING for so in suborders)
    return render(
        request,
        'orders/order_detail.html',
        {
            'order': order,
            'suborders': suborders,
            'delivery_fee': delivery_fee,
            'can_cancel': can_cancel,
            'parent_categories': _parent_categories(),
        },
    )


@login_required(login_url='buyer_login')
@require_POST
def cancel_order(request, order_id):
    with transaction.atomic():
        order = get_object_or_404(Order, pk=order_id, customer=request.user)
        suborders = list(order.suborders.select_related('vendor').prefetch_related('items'))
        if not suborders or not all(so.status == SubOrder.Status.PENDING for so in suborders):
            messages.warning(request, "This order can no longer be cancelled because a seller has already processed it.")
            return redirect('order_detail', order_id=order.id)

        for so in suborders:
            for item in so.items.all():
                if item.variant_id:
                    ProductVariant.objects.filter(pk=item.variant_id).update(
                        stock=F('stock') + item.quantity
                    )
            so.status = SubOrder.Status.CANCELLED
            so.save(update_fields=['status'])

    messages.info(request, f"Order #{order.id} cancelled and stock restored.")
    return redirect('order_detail', order_id=order.id)
