from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required
from accounts.models import VendorProfile
from catalog.models import Brand, Category, Product, Review
from orders.models import Order, SubOrder, VendorPayout
from .forms import BrandForm, CategoryForm, PayoutForm

User = get_user_model()


def _safe_next(request, fallback='admin_dashboard'):
    candidate = request.POST.get('next') or request.META.get('HTTP_REFERER') or ''
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return reverse(fallback)


def _admin_ctx(active_nav, **extra):
    pending_vendors = VendorProfile.objects.filter(
        is_approved=False,
        user__is_active=True,
    ).count()
    hidden_products = Product.objects.filter(is_approved=False).count()
    ctx = {
        'admin_nav': active_nav,
        'admin_pending_vendors': pending_vendors,
        'admin_hidden_products': hidden_products,
    }
    ctx.update(extra)
    return ctx


def _unique_slug(model_cls, raw_name, exclude_pk=None):
    base = slugify(raw_name)[:105] or 'item'
    slug = base
    idx = 2
    while True:
        qs = model_cls.objects.filter(slug=slug)
        if exclude_pk:
            qs = qs.exclude(pk=exclude_pk)
        if not qs.exists():
            return slug
        slug = f'{base}-{idx}'
        idx += 1


def _creates_category_cycle(cat, candidate_parent):
    cur = candidate_parent
    visited = {cat.pk}
    while cur is not None:
        if cur.pk in visited:
            return True
        visited.add(cur.pk)
        cur = cur.parent
    return False


def _vendor_ledger_rows():
    delivered_stats = {
        r['vendor_id']: r
        for r in SubOrder.objects.filter(status=SubOrder.Status.DELIVERED)
        .values('vendor_id')
        .annotate(
            gross=Sum('subtotal'),
            comm=Sum('commission_amount'),
            net=Sum('vendor_earning'),
            cnt=Count('id'),
        )
    }
    payout_stats = {}
    for row in VendorPayout.objects.values('vendor_id', 'status').annotate(total=Sum('amount')):
        d = payout_stats.setdefault(row['vendor_id'], {'paid': Decimal('0.00'), 'pending': Decimal('0.00')})
        d[row['status']] = row['total'] or Decimal('0.00')

    rows = []
    for v in VendorProfile.objects.select_related('user').order_by('store_name'):
        ds = delivered_stats.get(v.id, {})
        ps = payout_stats.get(v.id, {})
        delivered_net = ds.get('net') or Decimal('0.00')
        paid_out = ps.get('paid') or Decimal('0.00')
        pending_out = ps.get('pending') or Decimal('0.00')
        available = max(Decimal('0.00'), delivered_net - paid_out - pending_out)
        rows.append({
            'vendor': v,
            'delivered_orders': ds.get('cnt') or 0,
            'delivered_gross': ds.get('gross') or Decimal('0.00'),
            'commission_earned': ds.get('comm') or Decimal('0.00'),
            'delivered_net': delivered_net,
            'paid_out': paid_out,
            'pending_out': pending_out,
            'available_balance': available,
        })
    return rows


@admin_required
def admin_dashboard(request):
    pending_vendors = list(
        VendorProfile.objects.filter(is_approved=False, user__is_active=True)
        .select_related('user')
        .order_by('-created_at')
    )
    approved_vendors = list(
        VendorProfile.objects.filter(is_approved=True, user__is_active=True)
        .select_related('user')
        .order_by('store_name')
    )
    rejected_vendors = list(
        VendorProfile.objects.filter(user__is_active=False)
        .select_related('user')
        .order_by('-created_at')
    )

    all_products = list(
        Product.objects.select_related('vendor', 'vendor__user', 'category', 'category__parent', 'brand')
        .prefetch_related('images')
        .order_by('category__parent__name', 'category__name', 'name')
    )
    category_map = {}
    for prod in all_products:
        cat = prod.category
        key = cat.id if cat else 0
        if key not in category_map:
            category_map[key] = {
                'category': cat,
                'category_name': cat.name if cat else 'Uncategorised',
                'parent_name': cat.parent.name if (cat and cat.parent) else 'General',
                'products': [],
            }
        category_map[key]['products'].append(prod)

    gross_gmv = Order.objects.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
    platform_commission = (
        SubOrder.objects.filter(status=SubOrder.Status.DELIVERED)
        .aggregate(total=Sum('commission_amount'))['total'] or Decimal('0.00')
    )
    recent_orders = list(
        Order.objects.select_related('customer')
        .prefetch_related('suborders')
        .order_by('-created_at')[:6]
    )

    context = _admin_ctx(
        'dashboard',
        total_buyers=User.objects.filter(role=User.Role.CUSTOMER).count(),
        total_vendors=VendorProfile.objects.count(),
        pending_vendors_count=len(pending_vendors),
        approved_vendors_count=len(approved_vendors),
        rejected_vendors_count=len(rejected_vendors),
        total_products=len(all_products),
        total_orders=Order.objects.count(),
        gross_gmv=gross_gmv,
        platform_commission=platform_commission,
        pending_vendors=pending_vendors,
        approved_vendors=approved_vendors,
        rejected_vendors=rejected_vendors,
        recent_orders=recent_orders,
        products_by_category=list(category_map.values()),
        total_reviews=Review.objects.count(),
    )
    return render(request, 'admin_panel/dashboard.html', context)


# -------------------- SELLERS & BUYERS --------------------

@admin_required
def admin_users(request):
    tab = request.GET.get('tab', 'sellers').strip() or 'sellers'
    status_filter = request.GET.get('status', 'all').strip() or 'all'
    q = request.GET.get('q', '').strip()

    vendors_qs = VendorProfile.objects.select_related('user').order_by('-created_at')
    if tab == 'sellers':
        if status_filter == 'pending':
            vendors_qs = vendors_qs.filter(is_approved=False, user__is_active=True)
        elif status_filter == 'approved':
            vendors_qs = vendors_qs.filter(is_approved=True, user__is_active=True)
        elif status_filter == 'disabled':
            vendors_qs = vendors_qs.filter(user__is_active=False)
        if q:
            vendors_qs = vendors_qs.filter(
                Q(store_name__icontains=q)
                | Q(user__username__icontains=q)
                | Q(city__icontains=q)
                | Q(contact_email__icontains=q)
            )

    product_counts = {
        r['vendor_id']: r['cnt']
        for r in Product.objects.values('vendor_id').annotate(cnt=Count('id'))
    }
    vendor_rows = [
        {
            'vendor': v,
            'product_count': product_counts.get(v.id, 0),
        }
        for v in vendors_qs
    ]

    user_fields = {f.name for f in User._meta.fields}
    order_field = '-date_joined' if 'date_joined' in user_fields else '-id'
    buyers_qs = User.objects.filter(role=User.Role.CUSTOMER).order_by(order_field)
    if tab == 'buyers':
        if status_filter == 'active':
            buyers_qs = buyers_qs.filter(is_active=True)
        elif status_filter == 'disabled':
            buyers_qs = buyers_qs.filter(is_active=False)
        if q:
            buyers_qs = buyers_qs.filter(
                Q(username__icontains=q)
                | Q(email__icontains=q)
                | Q(first_name__icontains=q)
                | Q(last_name__icontains=q)
            )

    order_stats = {
        r['customer_id']: r
        for r in Order.objects.values('customer_id').annotate(cnt=Count('id'), spent=Sum('total_amount'))
    }
    buyer_rows = [
        {
            'buyer': b,
            'order_count': order_stats.get(b.id, {}).get('cnt', 0),
            'total_spent': order_stats.get(b.id, {}).get('spent') or Decimal('0.00'),
        }
        for b in buyers_qs
    ]

    return render(
        request,
        'admin_panel/users.html',
        _admin_ctx(
            'users',
            tab=tab,
            status_filter=status_filter,
            query=q,
            vendor_rows=vendor_rows,
            buyer_rows=buyer_rows,
            sellers_count=VendorProfile.objects.count(),
            buyers_count=User.objects.filter(role=User.Role.CUSTOMER).count(),
        ),
    )


@admin_required
@require_POST
def approve_vendor(request, pk):
    vendor = get_object_or_404(VendorProfile, pk=pk)
    vendor.is_approved = True
    vendor.save(update_fields=['is_approved'])
    if not vendor.user.is_active:
        vendor.user.is_active = True
        vendor.user.save(update_fields=['is_active'])
    messages.success(request, f"Approved seller '{vendor.store_name}'. Their active products are now live.")
    return redirect(_safe_next(request))


@admin_required
@require_POST
def reject_vendor(request, pk):
    vendor = get_object_or_404(VendorProfile, pk=pk)
    vendor.is_approved = False
    vendor.save(update_fields=['is_approved'])
    vendor.user.is_active = False
    vendor.user.save(update_fields=['is_active'])
    messages.warning(request, f"Rejected/disabled seller '{vendor.store_name}'. Their products are hidden from buyers.")
    return redirect(_safe_next(request))


@admin_required
@require_POST
def update_vendor_commission(request, pk):
    vendor = get_object_or_404(VendorProfile, pk=pk)
    raw = request.POST.get('commission_percent', '').strip()
    try:
        val = Decimal(raw)
    except (InvalidOperation, ValueError):
        messages.error(request, "Enter a valid commission percentage (0 to 100).")
        return redirect(_safe_next(request, 'admin_users'))
    if val < Decimal('0') or val > Decimal('100'):
        messages.error(request, "Commission percentage must be between 0% and 100%.")
        return redirect(_safe_next(request, 'admin_users'))
    vendor.commission_percent = val.quantize(Decimal('0.01'))
    vendor.save(update_fields=['commission_percent'])
    messages.success(request, f"Updated commission for '{vendor.store_name}' to {vendor.commission_percent}%.")
    return redirect(_safe_next(request, 'admin_users'))


@admin_required
@require_POST
def toggle_buyer_status(request, pk):
    buyer = get_object_or_404(User, pk=pk, role=User.Role.CUSTOMER)
    if buyer.is_superuser or buyer.pk == request.user.pk:
        messages.error(request, "Cannot disable this account.")
        return redirect(_safe_next(request, 'admin_users'))
    buyer.is_active = not buyer.is_active
    buyer.save(update_fields=['is_active'])
    label = 'enabled' if buyer.is_active else 'disabled'
    messages.success(request, f"Buyer account '{buyer.username}' {label}.")
    return redirect(_safe_next(request, 'admin_users'))


# -------------------- CATEGORIES & BRANDS --------------------

@admin_required
def admin_catalog_meta(request):
    cat_form = CategoryForm()
    brand_form = BrandForm()

    if request.method == 'POST':
        action = request.POST.get('form_type', '').strip()
        if action == 'add_category':
            cat_form = CategoryForm(request.POST, request.FILES)
            if cat_form.is_valid():
                cat = cat_form.save(commit=False)
                cat.slug = _unique_slug(Category, cat.name)
                cat.save()
                messages.success(request, f"Category '{cat.name}' created.")
                return redirect('admin_catalog_meta')
            messages.error(request, "Could not create category ? check the highlighted fields.")
        elif action == 'add_brand':
            brand_form = BrandForm(request.POST, request.FILES)
            if brand_form.is_valid():
                br = brand_form.save(commit=False)
                br.slug = _unique_slug(Brand, br.name)
                br.save()
                messages.success(request, f"Brand '{br.name}' created.")
                return redirect('admin_catalog_meta')
            messages.error(request, "Could not create brand ? check the highlighted fields.")

    categories = list(
        Category.objects.select_related('parent')
        .annotate(product_count=Count('products'), sub_count=Count('subcategories'))
        .order_by('parent__name', 'name')
    )
    brands = list(
        Brand.objects.annotate(product_count=Count('products')).order_by('name')
    )
    top_categories = [c for c in categories if c.parent_id is None]

    return render(
        request,
        'admin_panel/catalog_meta.html',
        _admin_ctx(
            'catalog',
            categories=categories,
            top_categories=top_categories,
            brands=brands,
            cat_form=cat_form,
            brand_form=brand_form,
        ),
    )


@admin_required
@require_POST
def edit_category(request, pk):
    cat = get_object_or_404(Category, pk=pk)
    form = CategoryForm(request.POST, request.FILES, instance=cat)
    if form.is_valid():
        parent = form.cleaned_data.get('parent')
        if parent and _creates_category_cycle(cat, parent):
            messages.error(request, "Invalid parent category (would create a circular loop).")
            return redirect('admin_catalog_meta')
        updated = form.save(commit=False)
        updated.slug = _unique_slug(Category, updated.name, exclude_pk=cat.pk)
        updated.save()
        messages.success(request, f"Updated category '{updated.name}'.")
    else:
        err = next(iter(form.errors.values()))[0]
        messages.error(request, f"Category update failed: {err}")
    return redirect('admin_catalog_meta')


@admin_required
@require_POST
def delete_category(request, pk):
    cat = get_object_or_404(Category, pk=pk)
    if cat.subcategories.exists():
        messages.error(request, f"Cannot delete '{cat.name}' while it still has subcategories. Move or delete them first.")
        return redirect('admin_catalog_meta')
    prod_cnt = cat.products.count()
    name = cat.name
    img_field = cat.image
    cat.delete()
    if img_field:
        try:
            img_field.delete(save=False)
        except Exception:
            pass
    extra = f" ({prod_cnt} product(s) moved to Uncategorised)" if prod_cnt else ""
    messages.info(request, f"Deleted category '{name}'{extra}.")
    return redirect('admin_catalog_meta')


@admin_required
@require_POST
def edit_brand(request, pk):
    brand = get_object_or_404(Brand, pk=pk)
    form = BrandForm(request.POST, request.FILES, instance=brand)
    if form.is_valid():
        updated = form.save(commit=False)
        updated.slug = _unique_slug(Brand, updated.name, exclude_pk=brand.pk)
        updated.save()
        messages.success(request, f"Updated brand '{updated.name}'.")
    else:
        err = next(iter(form.errors.values()))[0]
        messages.error(request, f"Brand update failed: {err}")
    return redirect('admin_catalog_meta')


@admin_required
@require_POST
def delete_brand(request, pk):
    brand = get_object_or_404(Brand, pk=pk)
    name = brand.name
    logo_field = brand.logo
    brand.delete()
    if logo_field:
        try:
            logo_field.delete(save=False)
        except Exception:
            pass
    messages.info(request, f"Deleted brand '{name}'.")
    return redirect('admin_catalog_meta')


# -------------------- PRODUCT MODERATION --------------------

@admin_required
def admin_products(request):
    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', 'all').strip() or 'all'
    cat_id = request.GET.get('category', '').strip()

    qs = (
        Product.objects.select_related('vendor', 'vendor__user', 'category', 'category__parent', 'brand')
        .prefetch_related('images', 'variants')
        .order_by('-created_at')
    )
    if status_filter == 'approved':
        qs = qs.filter(is_approved=True)
    elif status_filter == 'hidden':
        qs = qs.filter(is_approved=False)
    elif status_filter == 'paused':
        qs = qs.filter(is_active=False)
    elif status_filter == 'seller_inactive':
        qs = qs.filter(Q(vendor__is_approved=False) | Q(vendor__user__is_active=False))

    if cat_id.isdigit():
        qs = qs.filter(Q(category_id=int(cat_id)) | Q(category__parent_id=int(cat_id)))

    if q:
        qs = qs.filter(
            Q(name__icontains=q)
            | Q(vendor__store_name__icontains=q)
            | Q(brand__name__icontains=q)
            | Q(category__name__icontains=q)
        )

    categories = list(Category.objects.select_related('parent').order_by('parent__name', 'name'))
    return render(
        request,
        'admin_panel/products.html',
        _admin_ctx(
            'products',
            products=list(qs),
            categories=categories,
            selected_cat=cat_id,
            status_filter=status_filter,
            query=q,
        ),
    )


@admin_required
@require_POST
def approve_product(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.is_approved = True
    product.save(update_fields=['is_approved'])
    messages.success(request, f"Approved product '{product.name}'.")
    return redirect(_safe_next(request))


@admin_required
@require_POST
def reject_product(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.is_approved = False
    product.save(update_fields=['is_approved'])
    messages.warning(request, f"Rejected/hidden product '{product.name}'.")
    return redirect(_safe_next(request))


@admin_required
@require_POST
def delete_product(request, pk):
    product = get_object_or_404(Product, pk=pk)
    name = product.name
    image_fields = [img.image for img in product.images.all() if img.image]
    product.delete()
    for field in image_fields:
        try:
            field.delete(save=False)
        except Exception:
            pass
    messages.info(request, f"Deleted product '{name}' permanently.")
    return redirect(_safe_next(request, 'admin_products'))


# -------------------- ORDERS --------------------

@admin_required
def admin_orders(request):
    pay_status = request.GET.get('payment_status', 'all').strip() or 'all'
    pay_method = request.GET.get('method', 'all').strip() or 'all'
    q = request.GET.get('q', '').strip()

    qs = (
        Order.objects.select_related('customer')
        .prefetch_related('suborders__vendor', 'suborders__items')
        .order_by('-created_at')
    )
    if pay_status != 'all':
        qs = qs.filter(payment_status=pay_status)
    if pay_method != 'all':
        qs = qs.filter(payment_method=pay_method)
    if q:
        filt = (
            Q(customer__username__icontains=q)
            | Q(shipping_full_name__icontains=q)
            | Q(shipping_city__icontains=q)
            | Q(suborders__vendor__store_name__icontains=q)
        )
        if q.isdigit():
            filt |= Q(id=int(q))
        qs = qs.filter(filt).distinct()

    return render(
        request,
        'admin_panel/orders.html',
        _admin_ctx(
            'orders',
            orders=list(qs),
            pay_status=pay_status,
            pay_method=pay_method,
            query=q,
            payment_status_choices=Order.PaymentStatus.choices,
            payment_method_choices=Order.PaymentMethod.choices,
        ),
    )


@admin_required
def admin_order_detail(request, order_id):
    order = get_object_or_404(
        Order.objects.select_related('customer').prefetch_related('suborders__vendor', 'suborders__items__product'),
        pk=order_id,
    )
    suborders = list(order.suborders.all())
    delivery_fee = max(Decimal('0.00'), order.total_amount - (order.subtotal - order.discount_amount))
    return render(
        request,
        'admin_panel/order_detail.html',
        _admin_ctx(
            'orders',
            order=order,
            suborders=suborders,
            delivery_fee=delivery_fee,
            payment_status_choices=Order.PaymentStatus.choices,
        ),
    )


@admin_required
@require_POST
def update_payment_status(request, order_id):
    order = get_object_or_404(Order, pk=order_id)
    new_status = request.POST.get('payment_status', '').strip()
    valid = {choice[0] for choice in Order.PaymentStatus.choices}
    if new_status not in valid:
        messages.error(request, "Invalid payment status selected.")
        return redirect(_safe_next(request, 'admin_orders'))
    order.payment_status = new_status
    order.save(update_fields=['payment_status'])
    messages.success(request, f"Order #{order.id} payment status updated to '{order.get_payment_status_display()}'.")
    return redirect(_safe_next(request, 'admin_orders'))


# -------------------- VENDOR PAYOUTS --------------------

@admin_required
def admin_payouts(request):
    status_filter = request.GET.get('status', 'all').strip() or 'all'
    payouts_qs = VendorPayout.objects.select_related('vendor').order_by('-created_at')
    if status_filter != 'all':
        payouts_qs = payouts_qs.filter(status=status_filter)

    ledger = _vendor_ledger_rows()
    total_commission = sum((r['commission_earned'] for r in ledger), Decimal('0.00'))
    total_available = sum((r['available_balance'] for r in ledger), Decimal('0.00'))
    total_paid = sum((r['paid_out'] for r in ledger), Decimal('0.00'))

    return render(
        request,
        'admin_panel/payouts.html',
        _admin_ctx(
            'payouts',
            ledger=ledger,
            payouts=list(payouts_qs),
            status_filter=status_filter,
            payout_form=PayoutForm(),
            total_commission=total_commission,
            total_available=total_available,
            total_paid=total_paid,
        ),
    )


@admin_required
@require_POST
def create_payout(request):
    form = PayoutForm(request.POST)
    if form.is_valid():
        payout = form.save(commit=False)
        if payout.status == VendorPayout.Status.PAID:
            payout.paid_at = timezone.now()
        payout.save()
        messages.success(
            request,
            f"Recorded Rs.{payout.amount} payout ({payout.get_status_display()}) for '{payout.vendor.store_name}'."
        )
    else:
        err = next(iter(form.errors.values()))[0]
        messages.error(request, f"Could not create payout: {err}")
    return redirect('admin_payouts')


@admin_required
@require_POST
def mark_payout_paid(request, pk):
    payout = get_object_or_404(VendorPayout, pk=pk)
    ref = request.POST.get('reference_id', '').strip()
    payout.status = VendorPayout.Status.PAID
    payout.paid_at = timezone.now()
    if ref:
        payout.reference_id = ref[:100]
    payout.save(update_fields=['status', 'paid_at', 'reference_id'])
    messages.success(request, f"Payout #{payout.id} marked as Paid.")
    return redirect('admin_payouts')


@admin_required
@require_POST
def delete_payout(request, pk):
    payout = get_object_or_404(VendorPayout, pk=pk)
    if payout.status == VendorPayout.Status.PAID:
        messages.error(request, "Cannot delete an already paid payout record.")
        return redirect('admin_payouts')
    payout.delete()
    messages.info(request, f"Deleted pending payout #{pk}.")
    return redirect('admin_payouts')


# -------------------- REVIEW MODERATION --------------------

@admin_required
def admin_reviews(request):
    filt = request.GET.get('filter', 'all').strip() or 'all'
    q = request.GET.get('q', '').strip()

    qs = Review.objects.select_related('product', 'product__vendor', 'buyer').order_by('-created_at')
    if filt == 'visible':
        qs = qs.filter(is_hidden=False)
    elif filt == 'hidden':
        qs = qs.filter(is_hidden=True)
    if q:
        qs = qs.filter(
            Q(product__name__icontains=q)
            | Q(buyer__username__icontains=q)
            | Q(comment__icontains=q)
        )

    return render(
        request,
        'admin_panel/reviews.html',
        _admin_ctx(
            'reviews',
            reviews=list(qs),
            filter_mode=filt,
            query=q,
        ),
    )


@admin_required
@require_POST
def toggle_review(request, pk):
    rev = get_object_or_404(Review, pk=pk)
    rev.is_hidden = not rev.is_hidden
    rev.save(update_fields=['is_hidden'])
    label = 'hidden from buyers' if rev.is_hidden else 'visible to buyers'
    messages.success(request, f"Review #{rev.id} is now {label}.")
    return redirect(_safe_next(request, 'admin_reviews'))


@admin_required
@require_POST
def delete_review(request, pk):
    rev = get_object_or_404(Review, pk=pk)
    rev.delete()
    messages.info(request, f"Deleted review #{pk}.")
    return redirect(_safe_next(request, 'admin_reviews'))
