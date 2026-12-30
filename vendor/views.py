from decimal import Decimal
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import F, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from accounts.decorators import seller_required
from catalog.models import (
    Brand,
    PriceHistory,
    Product,
    ProductImage,
    ProductVariant,
    Review,
)
from orders.models import SubOrder, VendorPayout
from .forms import ProductVariantForm, SellerProductForm, VendorProfileForm, validate_uploaded_image


ALLOWED_STATUS_TRANSITIONS = {
    SubOrder.Status.PENDING: [
        (SubOrder.Status.ACCEPTED, 'Accept Order', 'bh-btn-sm-primary'),
        (SubOrder.Status.REJECTED, 'Reject Order', 'bh-btn-sm-danger'),
    ],
    SubOrder.Status.ACCEPTED: [
        (SubOrder.Status.PACKED, 'Mark Packed', 'bh-btn-sm-primary'),
        (SubOrder.Status.CANCELLED, 'Cancel Order', 'bh-btn-sm-danger'),
    ],
    SubOrder.Status.PACKED: [
        (SubOrder.Status.SHIPPED, 'Mark Shipped', 'bh-btn-sm-primary'),
    ],
    SubOrder.Status.SHIPPED: [
        (SubOrder.Status.DELIVERED, 'Mark Delivered', 'bh-btn-sm-primary'),
    ],
    SubOrder.Status.RETURN_REQUESTED: [
        (SubOrder.Status.REFUNDED, 'Approve Refund', 'bh-btn-sm-peach'),
    ],
}

RESTORE_STOCK_TARGETS = {
    SubOrder.Status.REJECTED,
    SubOrder.Status.CANCELLED,
    SubOrder.Status.REFUNDED,
}

STATUS_TIMESTAMP_FIELD = {
    SubOrder.Status.ACCEPTED: 'accepted_at',
    SubOrder.Status.PACKED: 'packed_at',
    SubOrder.Status.SHIPPED: 'shipped_at',
    SubOrder.Status.DELIVERED: 'delivered_at',
}


def _seller_ctx(profile, active_nav, **extra):
    pending_count = SubOrder.objects.filter(
        vendor=profile,
        status=SubOrder.Status.PENDING,
    ).count()
    ctx = {
        'seller_profile': profile,
        'profile': profile,
        'seller_nav': active_nav,
        'seller_pending_count': pending_count,
    }
    ctx.update(extra)
    return ctx


def _unique_product_slug(name):
    base = slugify(name)[:200] or 'product'
    slug = base
    idx = 2
    while Product.objects.filter(slug=slug).exists():
        suffix = f'-{idx}'
        slug = f'{base[:220 - len(suffix)]}{suffix}'
        idx += 1
    return slug


def _unique_brand(new_brand_name):
    clean = new_brand_name.strip()
    if not clean:
        return None
    existing = Brand.objects.filter(name__iexact=clean).first()
    if existing:
        return existing
    base = slugify(clean)[:105] or 'brand'
    slug = base
    idx = 2
    while Brand.objects.filter(slug=slug).exists():
        slug = f'{base}-{idx}'
        idx += 1
    return Brand.objects.create(name=clean[:100], slug=slug)


def _extract_specs(post_data):
    keys = post_data.getlist('spec_key')
    vals = post_data.getlist('spec_val')
    specs = {}
    for k, v in zip(keys, vals):
        kc = k.strip()
        vc = v.strip()
        if kc and vc:
            specs[kc[:60]] = vc[:200]
    return specs


def _save_uploaded_images(request, product):
    files = request.FILES.getlist('images')
    saved = 0
    errors = []
    has_primary = product.images.filter(is_primary=True).exists()
    for f in files:
        try:
            validate_uploaded_image(f)
        except Exception as exc:
            err_msg = getattr(exc, 'messages', [str(exc)])[0]
            errors.append(f"{f.name}: {err_msg}")
            continue
        is_prim = not has_primary
        ProductImage.objects.create(product=product, image=f, is_primary=is_prim)
        if is_prim:
            has_primary = True
        saved += 1
    return saved, errors


def _attach_stock_meta(products):
    items = []
    for p in products:
        vars_list = list(p.variants.all())
        stock = sum(v.stock for v in vars_list)
        is_low = stock <= p.low_stock_threshold
        is_live = bool(p.is_active and p.is_approved)
        items.append({
            'obj': p,
            'variant_count': len(vars_list),
            'total_stock': stock,
            'is_low': is_low,
            'is_live': is_live,
            'price_index': p.get_price_index(),
        })
    return items


@seller_required()
def seller_dashboard(request):
    profile = request.user.vendor_profile
    products_qs = Product.objects.filter(vendor=profile).select_related('category', 'brand').prefetch_related('variants', 'images')
    all_products = list(products_qs)
    enriched = _attach_stock_meta(all_products)

    low_stock_items = [x for x in enriched if x['is_low']]
    suborders_qs = (
        SubOrder.objects.filter(vendor=profile)
        .select_related('order')
        .prefetch_related('items')
    )
    total_earnings = (
        suborders_qs.filter(status=SubOrder.Status.DELIVERED)
        .aggregate(total=Sum('vendor_earning'))['total'] or Decimal('0.00')
    )
    pending_orders = suborders_qs.filter(status=SubOrder.Status.PENDING).count()
    active_products = sum(1 for x in enriched if x['is_live'])
    recent_suborders = list(suborders_qs.order_by('-created_at')[:6])

    return render(
        request,
        'vendor/dashboard.html',
        _seller_ctx(
            profile,
            'dashboard',
            total_products=len(all_products),
            active_products=active_products,
            low_stock_count=len(low_stock_items),
            pending_orders=pending_orders,
            total_earnings=total_earnings,
            recent_suborders=recent_suborders,
            low_stock_items=low_stock_items[:5],
            unreplied_reviews=Review.objects.filter(
                product__vendor=profile,
                is_hidden=False,
                seller_reply='',
            ).count(),
        ),
    )


@seller_required()
def seller_products(request):
    profile = request.user.vendor_profile
    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', 'all').strip() or 'all'

    qs = (
        Product.objects.filter(vendor=profile)
        .select_related('category', 'category__parent', 'brand')
        .prefetch_related('variants', 'images')
        .order_by('-updated_at')
    )

    if q:
        qs = qs.filter(
            Q(name__icontains=q)
            | Q(description__icontains=q)
            | Q(brand__name__icontains=q)
            | Q(category__name__icontains=q)
            | Q(variants__sku__icontains=q)
        ).distinct()

    if status_filter == 'live':
        qs = qs.filter(is_active=True, is_approved=True)
    elif status_filter == 'paused':
        qs = qs.filter(is_active=False)
    elif status_filter == 'hidden':
        qs = qs.filter(is_approved=False)

    enriched = _attach_stock_meta(list(qs))
    if status_filter == 'low_stock':
        enriched = [x for x in enriched if x['is_low']]

    return render(
        request,
        'vendor/products.html',
        _seller_ctx(
            profile,
            'products',
            product_rows=enriched,
            query=q,
            status_filter=status_filter,
        ),
    )


@seller_required()
def seller_product_add(request):
    profile = request.user.vendor_profile
    spec_pairs = [('Brand Warranty', ''), ('Material', '')]

    if request.method == 'POST':
        form = SellerProductForm(request.POST)
        specs_dict = _extract_specs(request.POST)
        spec_pairs = list(specs_dict.items()) if specs_dict else [('', '')]

        init_size = request.POST.get('init_size', '').strip() or 'Standard'
        init_color = request.POST.get('init_color', '').strip() or 'Default'
        init_sku = request.POST.get('init_sku', '').strip() or None
        raw_stock = request.POST.get('init_stock', '10').strip()
        try:
            init_stock = max(0, int(raw_stock))
        except ValueError:
            init_stock = 0

        if form.is_valid():
            if init_sku and ProductVariant.objects.filter(sku=init_sku).exists():
                form.add_error(None, f"SKU '{init_sku}' is already in use. Please enter a unique SKU or leave it blank.")
            else:
                try:
                    with transaction.atomic():
                        product = form.save(commit=False)
                        product.vendor = profile
                        product.slug = _unique_product_slug(product.name)
                        new_brand_name = form.cleaned_data.get('new_brand', '').strip()
                        if new_brand_name:
                            product.brand = _unique_brand(new_brand_name)
                        product.specifications = specs_dict
                        product.is_approved = True
                        product.save()

                        ProductVariant.objects.create(
                            product=product,
                            size=init_size[:30],
                            color=init_color[:40],
                            sku=init_sku[:60] if init_sku else None,
                            stock=init_stock,
                        )
                        saved_imgs, img_errs = _save_uploaded_images(request, product)

                    if img_errs:
                        messages.warning(request, "Some images were skipped: " + " | ".join(img_errs))
                    msg = f"Product '{product.name}' created with {init_stock} stock"
                    if saved_imgs:
                        msg += f" and {saved_imgs} photo(s)"
                    messages.success(request, msg + "!")
                    return redirect('seller_product_edit', pk=product.id)
                except IntegrityError:
                    form.add_error(None, "Could not save product due to a duplicate slug or SKU. Please try again.")
    else:
        form = SellerProductForm(initial={'is_active': True, 'low_stock_threshold': 5})

    return render(
        request,
        'vendor/product_form.html',
        _seller_ctx(
            profile,
            'add_product',
            is_edit=False,
            form=form,
            spec_pairs=spec_pairs,
        ),
    )


@seller_required()
def seller_product_edit(request, pk):
    profile = request.user.vendor_profile
    product = get_object_or_404(
        Product.objects.select_related('category', 'brand'),
        pk=pk,
        vendor=profile,
    )

    if request.method == 'POST':
        form = SellerProductForm(request.POST, instance=product)
        specs_dict = _extract_specs(request.POST)
        spec_pairs = list(specs_dict.items()) if specs_dict else []
        if form.is_valid():
            old_price = product.selling_price
            updated = form.save(commit=False)
            new_brand_name = form.cleaned_data.get('new_brand', '').strip()
            if new_brand_name:
                updated.brand = _unique_brand(new_brand_name)
            updated.specifications = specs_dict
            # Preserve existing slug & admin approval flag
            updated.slug = product.slug
            updated.is_approved = Product.objects.values_list('is_approved', flat=True).get(pk=product.pk)
            updated.save()

            saved_imgs, img_errs = _save_uploaded_images(request, updated)
            if img_errs:
                messages.warning(request, "Some images were skipped: " + " | ".join(img_errs))
            extra = " (Price history updated)" if Decimal(str(old_price)) != Decimal(str(updated.selling_price)) else ""
            if saved_imgs:
                extra += f" + {saved_imgs} new photo(s) uploaded"
            messages.success(request, f"Saved changes to '{updated.name}'{extra}.")
            return redirect('seller_product_edit', pk=product.id)
    else:
        form = SellerProductForm(instance=product)
        specs = product.specifications if isinstance(product.specifications, dict) else {}
        spec_pairs = list(specs.items())

    images = list(product.images.order_by('-is_primary', 'id'))
    variants = list(product.variants.order_by('size', 'color'))
    price_history = list(PriceHistory.objects.filter(product=product).order_by('-recorded_at')[:12])
    total_stock = sum(v.stock for v in variants)

    return render(
        request,
        'vendor/product_form.html',
        _seller_ctx(
            profile,
            'products',
            is_edit=True,
            product=product,
            form=form,
            spec_pairs=spec_pairs,
            images=images,
            variants=variants,
            variant_form=ProductVariantForm(),
            price_history=price_history,
            price_index=product.get_price_index(),
            total_stock=total_stock,
            is_live_to_buyers=bool(product.is_active and product.is_approved and profile.is_approved),
        ),
    )


@seller_required()
@require_POST
def seller_product_toggle(request, pk):
    profile = request.user.vendor_profile
    product = get_object_or_404(Product, pk=pk, vendor=profile)
    product.is_active = not product.is_active
    product.save(update_fields=['is_active', 'updated_at'])
    state_label = 'Active (Live)' if product.is_active else 'Paused'
    messages.success(request, f"'{product.name}' is now {state_label}.")
    return redirect(request.POST.get('next') or 'seller_products')


@seller_required()
@require_POST
def seller_product_delete(request, pk):
    profile = request.user.vendor_profile
    product = get_object_or_404(Product, pk=pk, vendor=profile)
    name = product.name
    image_fields = [img.image for img in product.images.all() if img.image]
    product.delete()
    for field in image_fields:
        try:
            field.delete(save=False)
        except Exception:
            pass
    messages.info(request, f"Deleted product '{name}'.")
    return redirect('seller_products')


@seller_required()
@require_POST
def seller_image_upload(request, pk):
    profile = request.user.vendor_profile
    product = get_object_or_404(Product, pk=pk, vendor=profile)
    saved, errors = _save_uploaded_images(request, product)
    if saved:
        messages.success(request, f"Uploaded {saved} photo(s) for '{product.name}'.")
    if errors:
        messages.warning(request, "Skipped invalid image(s): " + " | ".join(errors))
    if not saved and not errors:
        messages.info(request, "Please select at least one image file to upload.")
    return redirect('seller_product_edit', pk=product.id)


@seller_required()
@require_POST
def seller_image_primary(request, pk, img_id):
    profile = request.user.vendor_profile
    product = get_object_or_404(Product, pk=pk, vendor=profile)
    target = get_object_or_404(ProductImage, pk=img_id, product=product)
    with transaction.atomic():
        ProductImage.objects.filter(product=product).update(is_primary=False)
        target.is_primary = True
        target.save(update_fields=['is_primary'])
    messages.success(request, "Primary display photo updated.")
    return redirect('seller_product_edit', pk=product.id)


@seller_required()
@require_POST
def seller_image_delete(request, pk, img_id):
    profile = request.user.vendor_profile
    product = get_object_or_404(Product, pk=pk, vendor=profile)
    target = get_object_or_404(ProductImage, pk=img_id, product=product)
    was_primary = target.is_primary
    img_field = target.image
    target.delete()
    if img_field:
        try:
            img_field.delete(save=False)
        except Exception:
            pass
    if was_primary:
        nxt = ProductImage.objects.filter(product=product).order_by('id').first()
        if nxt:
            nxt.is_primary = True
            nxt.save(update_fields=['is_primary'])
    messages.info(request, "Photo removed.")
    return redirect('seller_product_edit', pk=product.id)


@seller_required()
@require_POST
def seller_variant_add(request, pk):
    profile = request.user.vendor_profile
    product = get_object_or_404(Product, pk=pk, vendor=profile)
    vform = ProductVariantForm(request.POST)
    if vform.is_valid():
        try:
            var = vform.save(commit=False)
            var.product = product
            var.save()
            messages.success(request, f"Added variant '{var.size} / {var.color}' (Stock: {var.stock}).")
        except IntegrityError:
            messages.error(request, "Variant already exists with that Size/Color combination or SKU.")
    else:
        first_err = next(iter(vform.errors.values()))[0]
        messages.error(request, f"Could not add variant: {first_err}")
    return redirect('seller_product_edit', pk=product.id)


@seller_required()
@require_POST
def seller_variant_update(request, pk, var_id):
    profile = request.user.vendor_profile
    product = get_object_or_404(Product, pk=pk, vendor=profile)
    var = get_object_or_404(ProductVariant, pk=var_id, product=product)
    vform = ProductVariantForm(request.POST, instance=var)
    if vform.is_valid():
        try:
            updated = vform.save()
            messages.success(request, f"Updated '{updated.size} / {updated.color}' (Stock: {updated.stock}).")
        except IntegrityError:
            messages.error(request, "Update failed: duplicate Size/Color or SKU.")
    else:
        first_err = next(iter(vform.errors.values()))[0]
        messages.error(request, f"Variant error: {first_err}")
    return redirect('seller_product_edit', pk=product.id)


@seller_required()
@require_POST
def seller_variant_delete(request, pk, var_id):
    profile = request.user.vendor_profile
    product = get_object_or_404(Product, pk=pk, vendor=profile)
    var = get_object_or_404(ProductVariant, pk=var_id, product=product)
    label = f"{var.size} / {var.color}"
    var.delete()
    messages.info(request, f"Removed variant '{label}'.")
    return redirect('seller_product_edit', pk=product.id)


@seller_required()
def seller_orders(request):
    profile = request.user.vendor_profile
    status_filter = request.GET.get('status', 'all').strip() or 'all'
    q = request.GET.get('q', '').strip()

    qs = (
        SubOrder.objects.filter(vendor=profile)
        .select_related('order', 'order__customer')
        .prefetch_related('items')
        .order_by('-created_at')
    )
    if status_filter != 'all':
        qs = qs.filter(status=status_filter)
    if q:
        q_filter = Q(order__shipping_full_name__icontains=q) | Q(items__product_name__icontains=q)
        if q.isdigit():
            q_filter |= Q(id=int(q)) | Q(order_id=int(q))
        qs = qs.filter(q_filter).distinct()

    rows = []
    for so in qs:
        rows.append({
            'so': so,
            'item_count': sum(it.quantity for it in so.items.all()),
            'actions': ALLOWED_STATUS_TRANSITIONS.get(so.status, []),
        })

    status_choices = [('all', 'All Orders')] + list(SubOrder.Status.choices)

    return render(
        request,
        'vendor/orders.html',
        _seller_ctx(
            profile,
            'orders',
            order_rows=rows,
            status_filter=status_filter,
            status_choices=status_choices,
            query=q,
        ),
    )


@seller_required()
def seller_order_detail(request, suborder_id):
    profile = request.user.vendor_profile
    so = get_object_or_404(
        SubOrder.objects.select_related('order', 'order__customer').prefetch_related('items__product', 'items__variant'),
        pk=suborder_id,
        vendor=profile,
    )
    return render(
        request,
        'vendor/order_detail.html',
        _seller_ctx(
            profile,
            'orders',
            so=so,
            order=so.order,
            items=list(so.items.all()),
            actions=ALLOWED_STATUS_TRANSITIONS.get(so.status, []),
        ),
    )


@seller_required()
@require_POST
def seller_order_status(request, suborder_id):
    profile = request.user.vendor_profile
    target = request.POST.get('status', '').strip()
    next_url = request.POST.get('next', '').strip()

    with transaction.atomic():
        so = get_object_or_404(
            SubOrder.objects.select_for_update().prefetch_related('items'),
            pk=suborder_id,
            vendor=profile,
        )
        allowed = {st for st, _, _ in ALLOWED_STATUS_TRANSITIONS.get(so.status, [])}
        if target not in allowed:
            messages.warning(request, f"Cannot change status from '{so.get_status_display()}' to '{target}'.")
            return redirect(next_url or 'seller_order_detail', suborder_id=so.id) if not next_url else redirect(next_url)

        if target in RESTORE_STOCK_TARGETS:
            for item in so.items.all():
                if item.variant_id:
                    ProductVariant.objects.filter(pk=item.variant_id).update(
                        stock=F('stock') + item.quantity
                    )

        so.status = target
        update_fields = ['status']
        ts_field = STATUS_TIMESTAMP_FIELD.get(target)
        if ts_field:
            setattr(so, ts_field, timezone.now())
            update_fields.append(ts_field)
        so.save(update_fields=update_fields)

    extra = " and stock restored" if target in RESTORE_STOCK_TARGETS else ""
    messages.success(request, f"Shipment #{so.id} updated to '{so.get_status_display()}'{extra}.")
    if next_url:
        return redirect(next_url)
    return redirect('seller_order_detail', suborder_id=so.id)


@seller_required()
def seller_reviews(request):
    profile = request.user.vendor_profile
    if request.method == 'POST':
        review_id = request.POST.get('review_id', '').strip()
        reply_text = request.POST.get('seller_reply', '').strip()
        if review_id.isdigit():
            rev = get_object_or_404(Review, pk=int(review_id), product__vendor=profile)
            rev.seller_reply = reply_text
            rev.seller_replied_at = timezone.now() if reply_text else None
            rev.save(update_fields=['seller_reply', 'seller_replied_at'])
            messages.success(request, "Reply saved!" if reply_text else "Reply cleared.")
        return redirect('seller_reviews')

    filt = request.GET.get('filter', 'all').strip() or 'all'
    qs = Review.objects.filter(product__vendor=profile).select_related('product', 'buyer').order_by('-created_at')
    if filt == 'unreplied':
        qs = qs.filter(seller_reply='')
    elif filt == 'replied':
        qs = qs.exclude(seller_reply='')

    return render(
        request,
        'vendor/reviews.html',
        _seller_ctx(
            profile,
            'reviews',
            reviews=list(qs),
            filter_mode=filt,
        ),
    )


@seller_required()
def seller_payouts(request):
    profile = request.user.vendor_profile
    delivered_qs = SubOrder.objects.filter(vendor=profile, status=SubOrder.Status.DELIVERED)
    pipeline_qs = SubOrder.objects.filter(
        vendor=profile,
        status__in=[SubOrder.Status.ACCEPTED, SubOrder.Status.PACKED, SubOrder.Status.SHIPPED],
    )

    gross_delivered = delivered_qs.aggregate(total=Sum('subtotal'))['total'] or Decimal('0.00')
    comm_delivered = delivered_qs.aggregate(total=Sum('commission_amount'))['total'] or Decimal('0.00')
    net_delivered = delivered_qs.aggregate(total=Sum('vendor_earning'))['total'] or Decimal('0.00')
    pipeline_net = pipeline_qs.aggregate(total=Sum('vendor_earning'))['total'] or Decimal('0.00')

    payouts = list(VendorPayout.objects.filter(vendor=profile).order_by('-created_at'))
    paid_total = sum((p.amount for p in payouts if p.status == VendorPayout.Status.PAID), Decimal('0.00'))
    pending_payout_total = sum((p.amount for p in payouts if p.status == VendorPayout.Status.PENDING), Decimal('0.00'))
    available_balance = max(Decimal('0.00'), net_delivered - paid_total - pending_payout_total)

    return render(
        request,
        'vendor/payouts.html',
        _seller_ctx(
            profile,
            'payouts',
            gross_delivered=gross_delivered,
            comm_delivered=comm_delivered,
            net_delivered=net_delivered,
            pipeline_net=pipeline_net,
            paid_total=paid_total,
            pending_payout_total=pending_payout_total,
            available_balance=available_balance,
            payouts=payouts,
            delivered_orders=list(delivered_qs.select_related('order').order_by('-delivered_at', '-created_at')[:15]),
        ),
    )


@seller_required()
def seller_settings(request):
    profile = request.user.vendor_profile
    if request.method == 'POST':
        form = VendorProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            old_logo = profile.logo
            obj = form.save(commit=False)
            if form.cleaned_data.get('remove_logo'):
                obj.logo = None
                if old_logo:
                    try:
                        old_logo.delete(save=False)
                    except Exception:
                        pass
            obj.save()
            messages.success(request, "Store profile updated successfully.")
            return redirect('seller_settings')
    else:
        form = VendorProfileForm(instance=profile)

    return render(
        request,
        'vendor/settings.html',
        _seller_ctx(profile, 'settings', form=form),
    )
