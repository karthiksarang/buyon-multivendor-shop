import json
import re
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import quote

from django.contrib import messages
from django.db import transaction
from django.db.models import Avg, F, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.models import Address
from orders.models import Order, OrderItem, SubOrder
from .models import (
    CartItem,
    Category,
    PriceHistory,
    Product,
    ProductImage,
    ProductVariant,
    Review,
    WishlistItem,
)

FREE_DELIVERY_THRESHOLD = Decimal('999.00')
FLAT_DELIVERY_FEE = Decimal('49.00')


def _live_products_qs():
    return Product.objects.filter(
        is_active=True,
        is_approved=True,
        vendor__is_approved=True,
        vendor__user__is_active=True,
    ).select_related('vendor', 'category', 'category__parent', 'brand')


def _safe_next_url(request, fallback='home'):
    candidate = request.POST.get('next') or request.META.get('HTTP_REFERER') or ''
    if candidate and url_has_allowed_host_and_scheme(candidate, allowed_hosts={request.get_host()}):
        return candidate
    return reverse(fallback)


def _parse_qty(raw, default=1):
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return default
    return max(1, min(val, 20))


def _merge_session_to_user(request):
    if not request.user.is_authenticated:
        return

    sess_wish = request.session.get('bh_wishlist')
    if isinstance(sess_wish, list) and sess_wish:
        valid_ids = _live_products_qs().filter(pk__in=[int(x) for x in sess_wish if str(x).isdigit()]).values_list('id', flat=True)
        for pid in valid_ids:
            WishlistItem.objects.get_or_create(user=request.user, product_id=pid)
        request.session.pop('bh_wishlist', None)
        request.session.modified = True

    sess_cart = request.session.get('bh_cart')
    if isinstance(sess_cart, dict) and sess_cart:
        for entry in sess_cart.values():
            if not isinstance(entry, dict):
                continue
            prod = _live_products_qs().filter(pk=entry.get('product_id')).first()
            if not prod:
                continue
            variant = _resolve_variant(prod, entry.get('variant_id'))
            qty = _parse_qty(entry.get('quantity', 1))
            if variant and variant.stock == 0:
                continue
            ci = CartItem.objects.filter(user=request.user, product=prod, variant=variant).first()
            if ci:
                new_qty = min(ci.quantity + qty, 20)
                if variant:
                    new_qty = min(new_qty, variant.stock)
                ci.quantity = new_qty
                ci.save(update_fields=['quantity', 'updated_at'])
            else:
                if variant:
                    qty = min(qty, variant.stock)
                CartItem.objects.create(user=request.user, product=prod, variant=variant, quantity=qty)
        request.session.pop('bh_cart', None)
        request.session.modified = True


def _liked_ids(request):
    if request.user.is_authenticated:
        _merge_session_to_user(request)
        return set(WishlistItem.objects.filter(user=request.user).values_list('product_id', flat=True))
    sess = request.session.get('bh_wishlist', [])
    return {int(x) for x in sess if str(x).isdigit()} if isinstance(sess, list) else set()


def _cart_count(request):
    if request.user.is_authenticated:
        return CartItem.objects.filter(user=request.user).aggregate(total=Sum('quantity'))['total'] or 0
    sess = request.session.get('bh_cart', {})
    if isinstance(sess, dict):
        return sum(int(v.get('quantity', 0)) for v in sess.values() if isinstance(v, dict))
    return 0


def _resolve_variant(product, raw_variant_id):
    if not raw_variant_id:
        return None
    try:
        vid = int(raw_variant_id)
    except (TypeError, ValueError):
        return None
    return ProductVariant.objects.filter(product=product, pk=vid).first()


def _unit_price_for(product, variant):
    if variant and variant.price_override is not None:
        return variant.price_override
    return product.selling_price


def _calc_totals(items):
    subtotal = sum((it['line_total'] for it in items), Decimal('0.00'))
    delivery_fee = Decimal('0.00') if (subtotal == 0 or subtotal >= FREE_DELIVERY_THRESHOLD) else FLAT_DELIVERY_FEE
    grand_total = subtotal + delivery_fee
    total_qty = sum(it['quantity'] for it in items)
    return subtotal, delivery_fee, grand_total, total_qty


def _build_cart_summary(request):
    items = []
    if request.user.is_authenticated:
        _merge_session_to_user(request)
        qs = (
            CartItem.objects.filter(user=request.user)
            .select_related('product', 'product__brand', 'product__vendor', 'variant')
        )
        for ci in qs:
            if not (
                ci.product.is_active
                and ci.product.is_approved
                and ci.product.vendor.is_approved
                and ci.product.vendor.user.is_active
            ):
                continue
            unit = _unit_price_for(ci.product, ci.variant)
            items.append({
                'key': str(ci.id),
                'product': ci.product,
                'variant': ci.variant,
                'unit_price': unit,
                'quantity': ci.quantity,
                'line_total': unit * ci.quantity,
                'max_stock': ci.variant.stock if ci.variant else None,
            })
    else:
        sess_cart = request.session.get('bh_cart', {})
        if isinstance(sess_cart, dict):
            dirty = False
            for key, entry in list(sess_cart.items()):
                if not isinstance(entry, dict):
                    continue
                prod = _live_products_qs().filter(pk=entry.get('product_id')).first()
                if not prod:
                    sess_cart.pop(key, None)
                    dirty = True
                    continue
                variant = _resolve_variant(prod, entry.get('variant_id'))
                qty = _parse_qty(entry.get('quantity', 1))
                unit = _unit_price_for(prod, variant)
                items.append({
                    'key': key,
                    'product': prod,
                    'variant': variant,
                    'unit_price': unit,
                    'quantity': qty,
                    'line_total': unit * qty,
                    'max_stock': variant.stock if variant else None,
                })
            if dirty:
                request.session['bh_cart'] = sess_cart
                request.session.modified = True

    subtotal, delivery_fee, grand_total, total_qty = _calc_totals(items)
    return items, subtotal, delivery_fee, grand_total, total_qty


def _get_parent_categories():
    return list(Category.objects.filter(parent__isnull=True).order_by('name'))


# ===== BUYON_HERO_ALGO_START =====
_SEARCH_STOP_WORDS = {
    'the', 'and', 'for', 'with', 'from', 'best', 'new', 'buy', 'under', 'above', 'for', 'all', 'item', 'items',
}
_HERO_MAX_SLIDES = 6


def _push_recent(sess_list, value, max_len):
    cleaned = [x for x in (sess_list or []) if x != value]
    cleaned.insert(0, value)
    return cleaned[:max_len]


def _record_search(request, raw_query):
    clean = ' '.join((raw_query or '').split()).strip()[:60]
    if len(clean) < 2:
        return
    cur = request.session.get('bh_recent_searches', [])
    if not isinstance(cur, list):
        cur = []
    low = clean.lower()
    updated = [t for t in cur if isinstance(t, str) and t.strip().lower() != low]
    updated.insert(0, clean)
    request.session['bh_recent_searches'] = updated[:8]
    request.session.modified = True


def _record_category_browse(request, category_id):
    if not category_id:
        return
    cur = request.session.get('bh_recent_cats', [])
    if not isinstance(cur, list):
        cur = []
    clean_ids = [int(x) for x in cur if str(x).isdigit()]
    request.session['bh_recent_cats'] = _push_recent(clean_ids, int(category_id), 6)
    request.session.modified = True


def _record_product_view(request, product):
    cur = request.session.get('bh_recent_products', [])
    if not isinstance(cur, list):
        cur = []
    clean_ids = [int(x) for x in cur if str(x).isdigit()]
    request.session['bh_recent_products'] = _push_recent(clean_ids, int(product.id), 10)
    if product.category_id:
        _record_category_browse(request, product.category_id)
    request.session.modified = True


def _build_hero_slides(request, all_live, all_categories):
    if not all_live:
        return [], []

    raw_searches = request.session.get('bh_recent_searches', [])
    recent_searches = [
        t.strip() for t in (raw_searches if isinstance(raw_searches, list) else [])
        if isinstance(t, str) and t.strip()
    ][:8]

    raw_cats = request.session.get('bh_recent_cats', [])
    recent_cat_ids = [int(x) for x in (raw_cats if isinstance(raw_cats, list) else []) if str(x).isdigit()]

    raw_prods = request.session.get('bh_recent_products', [])
    recent_prod_ids = [int(x) for x in (raw_prods if isinstance(raw_prods, list) else []) if str(x).isdigit()]

    cat_parent_map = {c.id: c.parent_id for c in all_categories}
    recent_parent_ids = set()
    for cid in recent_cat_ids:
        pid = cat_parent_map.get(cid)
        recent_parent_ids.add(pid if pid else cid)

    prod_by_id = {p.id: p for p in all_live}
    viewed_cat_ids = set()
    viewed_brand_ids = set()
    for pid in recent_prod_ids[:6]:
        vp = prod_by_id.get(pid)
        if vp:
            if vp.category_id:
                viewed_cat_ids.add(vp.category_id)
            if vp.brand_id:
                viewed_brand_ids.add(vp.brand_id)

    db_cat_ids = set()
    db_brand_ids = set()
    if request.user.is_authenticated:
        for row in WishlistItem.objects.filter(user=request.user).values('product__category_id', 'product__brand_id'):
            if row['product__category_id']:
                db_cat_ids.add(row['product__category_id'])
            if row['product__brand_id']:
                db_brand_ids.add(row['product__brand_id'])
        for row in CartItem.objects.filter(user=request.user).values('product__category_id', 'product__brand_id'):
            if row['product__category_id']:
                db_cat_ids.add(row['product__category_id'])
            if row['product__brand_id']:
                db_brand_ids.add(row['product__brand_id'])
        for row in (
            OrderItem.objects.filter(suborder__order__customer=request.user)
            .values('product__category_id', 'product__brand_id')
            .distinct()[:30]
        ):
            if row['product__category_id']:
                db_cat_ids.add(row['product__category_id'])
            if row['product__brand_id']:
                db_brand_ids.add(row['product__brand_id'])

    # Precompute freshness rank across live products
    ts_list = [p.created_at.timestamp() if getattr(p, 'created_at', None) else 0 for p in all_live]
    min_ts, max_ts = (min(ts_list), max(ts_list)) if ts_list else (0, 0)
    ts_span = max(max_ts - min_ts, 1.0)

    # Rotate non-search discovery order on each fresh homepage visit
    try:
        offset = int(request.session.get('bh_hero_offset', 0))
    except (TypeError, ValueError):
        offset = 0
    if request.method == 'GET' and not request.GET.get('q'):
        request.session['bh_hero_offset'] = (offset + 1) % 1000
        request.session.modified = True

    scored = []
    for p in all_live:
        name_l = (p.name or '').lower()
        brand_l = (p.brand.name if p.brand else '').lower()
        cat_l = (p.category.name if p.category else '').lower()
        parent_l = (p.category.parent.name if (p.category and p.category.parent) else '').lower()
        desc_l = (p.description or '').lower()

        best_search_idx = 999
        best_search_term = ''
        search_score = 0.0

        for idx, term in enumerate(recent_searches):
            term_l = term.lower()
            weight = max(140.0 - idx * 22.0, 30.0)
            term_pts = 0.0

            if term_l in name_l:
                term_pts += weight * 1.65
            if brand_l and term_l in brand_l:
                term_pts += weight * 1.35
            if cat_l and term_l in cat_l:
                term_pts += weight * 1.25
            if parent_l and term_l in parent_l:
                term_pts += weight * 1.05
            if desc_l and term_l in desc_l:
                term_pts += weight * 0.60

            tokens = [t for t in re.split(r'\W+', term_l) if len(t) >= 2 and t not in _SEARCH_STOP_WORDS]
            if tokens:
                tok_pts = 0.0
                for tok in tokens:
                    variants = [tok]
                    if len(tok) >= 4 and tok.endswith('s'):
                        variants.append(tok[:-1])
                    if any(v in name_l for v in variants):
                        tok_pts += weight * 0.65
                    elif any((brand_l and v in brand_l) or (cat_l and v in cat_l) or (parent_l and v in parent_l) for v in variants):
                        tok_pts += weight * 0.50
                    elif any(v in desc_l for v in variants):
                        tok_pts += weight * 0.22
                term_pts = max(term_pts, tok_pts) if term_pts == 0 else term_pts + tok_pts * 0.25

            if term_pts > 0:
                search_score += term_pts
                if idx < best_search_idx:
                    best_search_idx = idx
                    best_search_term = term

        affinity_score = 0.0
        affinity_reason = ''

        if p.category_id in recent_cat_ids:
            c_idx = recent_cat_ids.index(p.category_id)
            affinity_score += max(42.0 - c_idx * 6.0, 12.0)
            affinity_reason = f"In {p.category.name}" if p.category else "Picked for you"
        elif (p.category and (p.category.parent_id in recent_parent_ids or p.category_id in recent_parent_ids)):
            affinity_score += 14.0
            affinity_reason = f"In {p.category.parent.name}" if (p.category and p.category.parent) else "Picked for you"

        if p.id in recent_prod_ids:
            r_idx = recent_prod_ids.index(p.id)
            affinity_score += max(26.0 - r_idx * 3.0, 8.0)
            affinity_reason = "Recently viewed"
        elif p.category_id in viewed_cat_ids:
            affinity_score += 28.0
            if not affinity_reason:
                affinity_reason = "Based on your views"

        if p.brand_id and p.brand_id in viewed_brand_ids:
            affinity_score += 20.0
            if not affinity_reason:
                affinity_reason = f"More from {p.brand.name}"

        if p.category_id in db_cat_ids:
            affinity_score += 20.0
            if not affinity_reason:
                affinity_reason = "Matches your favorites"
        if p.brand_id and p.brand_id in db_brand_ids:
            affinity_score += 15.0
            if not affinity_reason:
                affinity_reason = "Matches your favorites"

        has_img = bool(getattr(p, 'primary_image', None))
        disc = getattr(p, 'discount_percent', 0) or 0
        fn = getattr(p, 'get_price_index', None)
        pi = fn() if callable(fn) else fn
        ts_val = p.created_at.timestamp() if getattr(p, 'created_at', None) else min_ts
        fresh_bonus = ((ts_val - min_ts) / ts_span) * 12.0
        pi_bonus = 12.0 if (isinstance(pi, dict) and pi.get('is_cheaper')) else 0.0
        quality_score = (25.0 if has_img else 0.0) + min(disc, 65) * 0.35 + pi_bonus + fresh_bonus

        if best_search_idx < 999:
            tier = 0 if best_search_idx == 0 else 1
            short_q = best_search_term if len(best_search_term) <= 22 else best_search_term[:20] + '..'
            reason_label = f'Searched: "{short_q}"'
            reason_icon = 'bi-search'
            reason_tone = 'search'
        elif affinity_score >= 16.0:
            tier = 2
            reason_label = affinity_reason or 'Picked for you'
            reason_icon = 'bi-stars'
            reason_tone = 'view'
        else:
            tier = 3
            if isinstance(pi, dict) and pi.get('is_cheaper') and pi.get('index', 100) <= 95:
                reason_label = 'Top Value Deal'
                reason_icon = 'bi-graph-down-arrow'
                reason_tone = 'view'
            elif fresh_bonus >= 8.0:
                reason_label = 'New Arrival'
                reason_icon = 'bi-lightning-charge-fill'
                reason_tone = 'default'
            elif disc >= 25:
                reason_label = f'Save {disc}% Today'
                reason_icon = 'bi-percent'
                reason_tone = 'search'
            else:
                reason_label = 'Fresh Pick'
                reason_icon = 'bi-stars'
                reason_tone = 'default'

        scored.append({
            'product': p,
            'pi': pi,
            'tier': tier,
            'has_img': has_img,
            'best_search_idx': best_search_idx,
            'total_score': search_score + affinity_score + quality_score,
            'reason_label': reason_label,
            'reason_icon': reason_icon,
            'reason_tone': reason_tone,
        })

    # Partition into tiers so recent searches stay strictly first, while discovery rotates fresh items
    tier0 = sorted(
        [x for x in scored if x['tier'] == 0],
        key=lambda x: (not x['has_img'], -x['total_score']),
    )
    tier1 = sorted(
        [x for x in scored if x['tier'] == 1],
        key=lambda x: (x['best_search_idx'], not x['has_img'], -x['total_score']),
    )
    tier2 = sorted(
        [x for x in scored if x['tier'] == 2],
        key=lambda x: (not x['has_img'], -x['total_score']),
    )
    tier3_base = sorted(
        [x for x in scored if x['tier'] == 3],
        key=lambda x: (not x['has_img'], -x['total_score']),
    )

    # Diversity rotation on tier3 (one item per category first, shifted by session offset)
    tier3_img = [x for x in tier3_base if x['has_img']]
    tier3_no_img = [x for x in tier3_base if not x['has_img']]
    if len(tier3_img) > 1:
        rot = offset % len(tier3_img)
        tier3_img = tier3_img[rot:] + tier3_img[:rot]
    tier3 = tier3_img + tier3_no_img

    # If buyer has NO searches/views yet, rotate across distinct categories first
    selected = []
    seen_ids = set()

    def _add(item):
        pid = item['product'].id
        if pid not in seen_ids and len(selected) < _HERO_MAX_SLIDES:
            seen_ids.add(pid)
            selected.append(item)

    # 1. Most recent search hits first (up to 3 so fresh variety still follows)
    for item in tier0[:3]:
        _add(item)

    # 2. Older recent search hits (up to 2)
    for item in tier1[:2]:
        _add(item)

    # 3. Affinity / viewed picks (prefer distinct categories)
    used_cats = {s['product'].category_id for s in selected}
    for item in tier2:
        if item['product'].category_id not in used_cats:
            _add(item)
            used_cats.add(item['product'].category_id)
    for item in tier2:
        _add(item)

    # 4. Rotating discovery items (distinct categories first for maximum freshness)
    for item in tier3:
        if item['product'].category_id not in used_cats:
            _add(item)
            used_cats.add(item['product'].category_id)
    for item in tier3:
        _add(item)

    # 5. If still under max slides, fill with remaining search hits
    for item in tier0[3:] + tier1[2:]:
        _add(item)

    return selected, recent_searches


@require_POST
def clear_search_history(request):
    for key in ('bh_recent_searches', 'bh_recent_cats', 'bh_recent_products'):
        request.session.pop(key, None)
    request.session.modified = True
    messages.info(request, "Recent search history cleared ? showing fresh picks now.")
    return redirect(_safe_next_url(request))
# ===== BUYON_HERO_ALGO_END =====


def home(request):
    q = request.GET.get('q', '').strip()
    cat_slug = request.GET.get('category', '').strip()
    price_range = request.GET.get('price', '').strip()
    sort_by = request.GET.get('sort', 'featured').strip() or 'featured'

    all_categories = list(Category.objects.select_related('parent').order_by('name'))
    parent_categories = [c for c in all_categories if c.parent_id is None]

    selected_category = None
    if cat_slug:
        selected_category = next((c for c in all_categories if c.slug == cat_slug), None)

    if q:
        _record_search(request, q)
    if selected_category:
        _record_category_browse(request, selected_category.id)

    all_live = list(_live_products_qs())
    total_live_count = len(all_live)

    products_qs = _live_products_qs()
    subcategories_for_pills = []
    if selected_category:
        if selected_category.parent_id is None:
            products_qs = products_qs.filter(
                Q(category=selected_category) | Q(category__parent=selected_category)
            )
            subcategories_for_pills = [c for c in all_categories if c.parent_id == selected_category.id]
        else:
            products_qs = products_qs.filter(category=selected_category)
            subcategories_for_pills = [c for c in all_categories if c.parent_id == selected_category.parent_id]

    if q:
        products_qs = products_qs.filter(
            Q(name__icontains=q)
            | Q(description__icontains=q)
            | Q(brand__name__icontains=q)
            | Q(category__name__icontains=q)
            | Q(category__parent__name__icontains=q)
        )

    if price_range == 'under-1000':
        products_qs = products_qs.filter(selling_price__lt=1000)
    elif price_range == '1000-3000':
        products_qs = products_qs.filter(selling_price__gte=1000, selling_price__lte=3000)
    elif price_range == 'above-3000':
        products_qs = products_qs.filter(selling_price__gt=3000)

    products = list(products_qs.order_by('category__parent__name', 'category__name', 'selling_price'))

    if sort_by == 'price_asc':
        products.sort(key=lambda p: p.selling_price)
    elif sort_by == 'price_desc':
        products.sort(key=lambda p: p.selling_price, reverse=True)
    elif sort_by == 'discount':
        products.sort(key=lambda p: (getattr(p, 'discount_percent', 0) or 0), reverse=True)
    elif sort_by == 'best_deal':
        def _pi_val(p):
            fn = getattr(p, 'get_price_index', None)
            pi = fn() if callable(fn) else fn
            return pi['index'] if isinstance(pi, dict) and 'index' in pi else 999
        products.sort(key=_pi_val)

    hero_slides, recent_searches = _build_hero_slides(request, all_live, all_categories)
    featured_product = hero_slides[0]['product'] if hero_slides else None
    featured_pi = hero_slides[0]['pi'] if hero_slides else None

    preview_thumbs = []
    for s in hero_slides:
        img = getattr(s['product'], 'primary_image', None)
        if img and getattr(img, 'image', None):
            preview_thumbs.append({'url': img.image.url, 'alt': s['product'].name})
        if len(preview_thumbs) == 3:
            break
    if len(preview_thumbs) < 3:
        seen_urls = {t['url'] for t in preview_thumbs}
        for p in all_live:
            img = getattr(p, 'primary_image', None)
            if img and getattr(img, 'image', None) and img.image.url not in seen_urls:
                preview_thumbs.append({'url': img.image.url, 'alt': p.name})
                seen_urls.add(img.image.url)
            if len(preview_thumbs) == 3:
                break

    grouped_map = {}
    for prod in products:
        subcat = prod.category
        parent = subcat.parent if subcat.parent else subcat
        p_key = parent.id
        if p_key not in grouped_map:
            grouped_map[p_key] = {'parent': parent, 'total': 0, 'subgroups': {}}
        grouped_map[p_key]['total'] += 1
        s_key = subcat.id
        if s_key not in grouped_map[p_key]['subgroups']:
            grouped_map[p_key]['subgroups'][s_key] = {'category': subcat, 'products': []}
        grouped_map[p_key]['subgroups'][s_key]['products'].append(prod)

    grouped_categories = [
        {
            'parent': entry['parent'],
            'total': entry['total'],
            'subgroups': list(entry['subgroups'].values()),
        }
        for entry in grouped_map.values()
    ]

    return render(
        request,
        'catalog/home.html',
        {
            'products': products,
            'grouped_categories': grouped_categories,
            'parent_categories': parent_categories,
            'subcategories_for_pills': subcategories_for_pills,
            'selected_category': selected_category,
            'query': q,
            'price_range': price_range,
            'sort_by': sort_by,
            'total_live_count': total_live_count,
            'hero_slides': hero_slides,
            'recent_searches': recent_searches,
            'featured_product': featured_product,
            'featured_pi': featured_pi,
            'preview_thumbs': preview_thumbs,
            'liked_ids': _liked_ids(request),
        },
    )


def product_detail(request, slug):
    base_qs = Product.objects.select_related('vendor', 'category', 'category__parent', 'brand')
    is_admin = request.user.is_authenticated and (
        request.user.is_superuser
        or request.user.is_staff
        or getattr(request.user, 'role', '') == 'admin'
    )

    is_vendor_user = request.user.is_authenticated and getattr(request.user, 'role', '') == 'vendor'
    if is_admin:
        product = get_object_or_404(base_qs, slug=slug)
    elif is_vendor_user:
        cand = get_object_or_404(base_qs, slug=slug)
        if cand.vendor.user_id == request.user.id or (
            cand.is_active and cand.is_approved and cand.vendor.is_approved and cand.vendor.user.is_active
        ):
            product = cand
        else:
            product = get_object_or_404(
                base_qs,
                slug=slug,
                is_active=True,
                is_approved=True,
                vendor__is_approved=True,
                vendor__user__is_active=True,
            )
    else:
        product = get_object_or_404(
            base_qs,
            slug=slug,
            is_active=True,
            is_approved=True,
            vendor__is_approved=True,
            vendor__user__is_active=True,
        )

    is_live_to_buyers = bool(
        product.is_active
        and product.is_approved
        and product.vendor.is_approved
        and product.vendor.user.is_active
    )

    raw_images = ProductImage.objects.filter(product=product).order_by('-is_primary', 'id')
    images = [
        {'url': img.image.url, 'alt': product.name, 'is_primary': bool(img.is_primary)}
        for img in raw_images
        if img.image
    ]

    variants = []
    total_stock = 0
    for v in ProductVariant.objects.filter(product=product).order_by('size', 'color'):
        eff_price = v.price_override if v.price_override is not None else product.selling_price
        total_stock += v.stock
        variants.append({
            'id': v.id,
            'size': v.size,
            'color': v.color,
            'sku': v.sku,
            'stock': v.stock,
            'effective_price': eff_price,
            'has_override': v.price_override is not None,
        })

    raw_specs = product.specifications
    if isinstance(raw_specs, str) and raw_specs.strip():
        try:
            raw_specs = json.loads(raw_specs)
        except ValueError:
            raw_specs = {}
    spec_items = list(raw_specs.items()) if isinstance(raw_specs, dict) else []

    pi_attr = getattr(product, 'get_price_index', None)
    price_index = pi_attr() if callable(pi_attr) else pi_attr

    category_avg = (
        _live_products_qs()
        .filter(category=product.category)
        .aggregate(avg=Avg('selling_price'))['avg']
    )

    price_history = list(PriceHistory.objects.filter(product=product).order_by('-recorded_at'))

    review_fields = {f.name for f in Review._meta.fields}
    order_field = '-created_at' if 'created_at' in review_fields else '-id'
    reviews_qs = Review.objects.filter(product=product).select_related('buyer').order_by(order_field)
    review_stats = reviews_qs.aggregate(avg_rating=Avg('rating'))

    related_products = list(
        _live_products_qs()
        .filter(category=product.category)
        .exclude(pk=product.pk)[:4]
    )

    if is_live_to_buyers:
        _record_product_view(request, product)

    liked = _liked_ids(request)

    return render(
        request,
        'catalog/product_detail.html',
        {
            'product': product,
            'is_admin_preview': (is_admin or (is_vendor_user and product.vendor.user_id == request.user.id)) and not is_live_to_buyers,
            'images': images,
            'primary_image_url': images[0]['url'] if images else '',
            'variants': variants,
            'total_stock': total_stock,
            'spec_items': spec_items,
            'price_index': price_index,
            'category_avg': round(category_avg, 2) if category_avg is not None else None,
            'price_history': price_history,
            'reviews': list(reviews_qs),
            'review_count': reviews_qs.count(),
            'avg_rating': round(review_stats['avg_rating'], 1) if review_stats['avg_rating'] else None,
            'related_products': related_products,
            'parent_categories': _get_parent_categories(),
            'liked_ids': liked,
            'is_liked': product.id in liked,
        },
    )


@require_POST
def toggle_wishlist(request, product_id):
    product = get_object_or_404(_live_products_qs(), pk=product_id)

    if request.user.is_authenticated:
        _merge_session_to_user(request)
        existing = WishlistItem.objects.filter(user=request.user, product=product).first()
        if existing:
            existing.delete()
            liked = False
            msg = f"Removed '{product.name}' from Liked Items."
        else:
            WishlistItem.objects.create(user=request.user, product=product)
            liked = True
            msg = f"Saved '{product.name}' to Liked Items."
        like_count = WishlistItem.objects.filter(user=request.user).count()
    else:
        sess = list(request.session.get('bh_wishlist', []))
        if product.id in sess:
            sess = [x for x in sess if x != product.id]
            liked = False
            msg = f"Removed '{product.name}' from Liked Items."
        else:
            sess.append(product.id)
            liked = True
            msg = f"Saved '{product.name}' to Liked Items."
        request.session['bh_wishlist'] = sess
        request.session.modified = True
        like_count = len(set(sess))

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({
            'ok': True,
            'product_id': product.id,
            'liked': liked,
            'like_count': like_count,
            'message': msg,
        })

    messages.success(request, msg)
    return redirect(_safe_next_url(request))


def wishlist_view(request):
    liked = _liked_ids(request)
    products = list(_live_products_qs().filter(pk__in=liked)) if liked else []
    return render(
        request,
        'catalog/wishlist.html',
        {
            'products': products,
            'liked_ids': liked,
            'parent_categories': _get_parent_categories(),
        },
    )


@require_POST
def add_to_cart(request, product_id):
    product = get_object_or_404(_live_products_qs(), pk=product_id)
    variant = _resolve_variant(product, request.POST.get('variant_id'))
    if not variant:
        in_stock_var = ProductVariant.objects.filter(product=product, stock__gt=0).order_by('id').first()
        any_var = ProductVariant.objects.filter(product=product).exists()
        if any_var and not in_stock_var:
            msg = f"'{product.name}' is currently out of stock."
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'ok': False, 'message': msg, 'cart_count': _cart_count(request)}, status=400)
            messages.warning(request, msg)
            return redirect(_safe_next_url(request))
        variant = in_stock_var

    if variant and variant.stock == 0:
        msg = "Selected variant is out of stock."
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'ok': False, 'message': msg, 'cart_count': _cart_count(request)}, status=400)
        messages.warning(request, msg)
        return redirect(_safe_next_url(request))

    qty = _parse_qty(request.POST.get('quantity', 1))
    capped_note = ""

    if request.user.is_authenticated:
        _merge_session_to_user(request)
        ci = CartItem.objects.filter(user=request.user, product=product, variant=variant).first()
        if ci:
            new_qty = ci.quantity + qty
            if variant and new_qty > variant.stock:
                new_qty = variant.stock
                capped_note = f" (capped to available stock: {variant.stock})"
            ci.quantity = min(new_qty, 20)
            ci.save(update_fields=['quantity', 'updated_at'])
        else:
            if variant and qty > variant.stock:
                qty = variant.stock
                capped_note = f" (capped to available stock: {variant.stock})"
            CartItem.objects.create(user=request.user, product=product, variant=variant, quantity=qty)
    else:
        sess_cart = dict(request.session.get('bh_cart', {}))
        key = f"{product.id}_{variant.id if variant else 0}"
        existing = sess_cart.get(key)
        new_qty = (int(existing['quantity']) + qty) if existing else qty
        if variant and new_qty > variant.stock:
            new_qty = variant.stock
            capped_note = f" (capped to available stock: {variant.stock})"
        sess_cart[key] = {
            'product_id': product.id,
            'variant_id': variant.id if variant else None,
            'quantity': min(new_qty, 20),
        }
        request.session['bh_cart'] = sess_cart
        request.session.modified = True

    msg = f"Added '{product.name}' to your cart{capped_note}."
    count = _cart_count(request)

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({
            'ok': True,
            'message': msg,
            'cart_count': count,
            'cart_url': reverse('cart'),
        })

    messages.success(request, msg)
    return redirect(_safe_next_url(request))


def cart_view(request):
    items, subtotal, delivery_fee, grand_total, total_qty = _build_cart_summary(request)
    free_delivery_gap = max(Decimal('0.00'), FREE_DELIVERY_THRESHOLD - subtotal) if subtotal > 0 else Decimal('0.00')
    return render(
        request,
        'catalog/cart.html',
        {
            'items': items,
            'subtotal': subtotal,
            'delivery_fee': delivery_fee,
            'grand_total': grand_total,
            'total_qty': total_qty,
            'free_delivery_threshold': FREE_DELIVERY_THRESHOLD,
            'free_delivery_gap': free_delivery_gap,
            'parent_categories': _get_parent_categories(),
        },
    )


@require_POST
def update_cart_item(request, item_key):
    action = request.POST.get('action', '').strip()
    if request.user.is_authenticated:
        if not item_key.isdigit():
            return redirect('cart')
        ci = CartItem.objects.filter(user=request.user, pk=int(item_key)).select_related('variant').first()
        if not ci:
            return redirect('cart')
        if action == 'inc':
            target = ci.quantity + 1
        elif action == 'dec':
            target = ci.quantity - 1
        else:
            target = _parse_qty(request.POST.get('quantity', ci.quantity))

        if target <= 0:
            ci.delete()
            messages.info(request, "Item removed from cart.")
        else:
            if ci.variant and target > ci.variant.stock:
                target = ci.variant.stock
                messages.warning(request, f"Only {ci.variant.stock} left in stock for this variant.")
            ci.quantity = min(target, 20)
            ci.save(update_fields=['quantity', 'updated_at'])
    else:
        sess_cart = dict(request.session.get('bh_cart', {}))
        entry = sess_cart.get(item_key)
        if not entry:
            return redirect('cart')
        cur = int(entry.get('quantity', 1))
        if action == 'inc':
            target = cur + 1
        elif action == 'dec':
            target = cur - 1
        else:
            target = _parse_qty(request.POST.get('quantity', cur))
        if target <= 0:
            sess_cart.pop(item_key, None)
            messages.info(request, "Item removed from cart.")
        else:
            var = ProductVariant.objects.filter(pk=entry.get('variant_id')).first() if entry.get('variant_id') else None
            if var and target > var.stock:
                target = var.stock
                messages.warning(request, f"Only {var.stock} left in stock for this variant.")
            entry['quantity'] = min(target, 20)
            sess_cart[item_key] = entry
        request.session['bh_cart'] = sess_cart
        request.session.modified = True
    return redirect('cart')


@require_POST
def remove_cart_item(request, item_key):
    if request.user.is_authenticated:
        if item_key.isdigit():
            CartItem.objects.filter(user=request.user, pk=int(item_key)).delete()
    else:
        sess_cart = dict(request.session.get('bh_cart', {}))
        sess_cart.pop(item_key, None)
        request.session['bh_cart'] = sess_cart
        request.session.modified = True
    messages.info(request, "Item removed from cart.")
    return redirect('cart')


@require_POST
def buy_now(request, product_id):
    product = get_object_or_404(_live_products_qs(), pk=product_id)
    variant = _resolve_variant(product, request.POST.get('variant_id'))
    if not variant:
        in_stock_var = ProductVariant.objects.filter(product=product, stock__gt=0).order_by('id').first()
        any_var = ProductVariant.objects.filter(product=product).exists()
        if any_var and not in_stock_var:
            messages.warning(request, f"'{product.name}' is currently out of stock.")
            return redirect(_safe_next_url(request))
        variant = in_stock_var

    if variant and variant.stock == 0:
        messages.warning(request, "Selected variant is out of stock.")
        return redirect(_safe_next_url(request))

    qty = _parse_qty(request.POST.get('quantity', 1))
    if variant and qty > variant.stock:
        qty = variant.stock

    request.session['bh_buy_now'] = {
        'product_id': product.id,
        'variant_id': variant.id if variant else None,
        'quantity': qty,
    }
    request.session.modified = True
    return redirect(f"{reverse('checkout')}?mode=buy_now")


def checkout_view(request):
    mode = request.POST.get('mode') or request.GET.get('mode', 'cart')
    items = []
    subtotal = Decimal('0.00')
    delivery_fee = Decimal('0.00')
    grand_total = Decimal('0.00')
    total_qty = 0

    if mode == 'buy_now':
        data = request.session.get('bh_buy_now')
        if isinstance(data, dict):
            prod = _live_products_qs().filter(pk=data.get('product_id')).first()
            if prod:
                variant = _resolve_variant(prod, data.get('variant_id'))
                qty = _parse_qty(data.get('quantity', 1))
                unit = _unit_price_for(prod, variant)
                items = [{
                    'key': 'buy_now',
                    'product': prod,
                    'variant': variant,
                    'unit_price': unit,
                    'quantity': qty,
                    'line_total': unit * qty,
                    'max_stock': variant.stock if variant else None,
                }]
                subtotal, delivery_fee, grand_total, total_qty = _calc_totals(items)
    else:
        mode = 'cart'
        items, subtotal, delivery_fee, grand_total, total_qty = _build_cart_summary(request)

    if not items:
        messages.info(request, "No items selected for checkout yet.")
        return redirect('cart')

    saved_addresses = []
    if request.user.is_authenticated:
        saved_addresses = list(
            Address.objects.filter(user=request.user).order_by('-is_default', '-created_at')
        )

    login_next = f"{reverse('checkout')}?mode={mode}"
    form_vals = {}
    selected_addr_id = str(saved_addresses[0].id) if saved_addresses else 'new'
    payment_method = Order.PaymentMethod.COD

    if request.method == 'POST':
        if not request.user.is_authenticated:
            messages.info(request, "Order place cheyyaan aadyam Sign In cheyyuka ? ningalude selected items safe aayi irikkum.")
            return redirect(f"{reverse('buyer_login')}?next={quote(login_next, safe='/?=&')}")

        payment_method = request.POST.get('payment_method', Order.PaymentMethod.COD).strip()
        if payment_method not in (Order.PaymentMethod.COD, Order.PaymentMethod.ONLINE):
            payment_method = Order.PaymentMethod.COD

        selected_addr_id = request.POST.get('address_id', 'new').strip() or 'new'
        shipping = None

        if saved_addresses and selected_addr_id != 'new':
            if selected_addr_id.isdigit():
                addr = Address.objects.filter(user=request.user, pk=int(selected_addr_id)).first()
                if addr:
                    shipping = {
                        'full_name': addr.full_name,
                        'phone': addr.phone,
                        'address_text': addr.address_line,
                        'city': addr.city,
                        'state': addr.state,
                        'pincode': addr.pincode,
                    }
        else:
            form_vals = {
                'full_name': request.POST.get('full_name', '').strip(),
                'phone': request.POST.get('phone', '').strip(),
                'address_line': request.POST.get('address_line', '').strip(),
                'city': request.POST.get('city', '').strip(),
                'state': request.POST.get('state', '').strip(),
                'pincode': request.POST.get('pincode', '').strip(),
            }
            if not all(form_vals.values()):
                messages.error(request, "Please fill all delivery address fields (including State & PIN code).")
            elif len(form_vals['phone']) > 15 or len(form_vals['pincode']) > 10:
                messages.error(request, "Please enter a valid Phone number (max 15 chars) and PIN code (max 10 chars).")
            else:
                shipping = {
                    'full_name': form_vals['full_name'][:120],
                    'phone': form_vals['phone'][:15],
                    'address_text': form_vals['address_line'],
                    'city': form_vals['city'][:100],
                    'state': form_vals['state'][:100],
                    'pincode': form_vals['pincode'][:10],
                }

        if shipping:
            try:
                with transaction.atomic():
                    locked_items = []
                    vendor_buckets = defaultdict(list)

                    for it in items:
                        prod = _live_products_qs().filter(pk=it['product'].id).first()
                        if not prod:
                            raise ValueError(f"'{it['product'].name}' is no longer available.")
                        qty = _parse_qty(it['quantity'])
                        variant = None
                        if it['variant']:
                            updated = ProductVariant.objects.filter(
                                pk=it['variant'].id,
                                product=prod,
                                stock__gte=qty,
                            ).update(stock=F('stock') - qty)
                            if updated == 0:
                                raise ValueError(
                                    f"Insufficient stock for '{prod.name}' ({it['variant'].size} / {it['variant'].color})."
                                )
                            variant = ProductVariant.objects.get(pk=it['variant'].id)
                        unit = _unit_price_for(prod, variant)
                        line_total = unit * qty
                        entry = {
                            'product': prod,
                            'variant': variant,
                            'unit_price': unit,
                            'quantity': qty,
                            'line_total': line_total,
                        }
                        locked_items.append(entry)
                        vendor_buckets[prod.vendor_id].append(entry)

                    order_subtotal, order_delivery, order_total, _ = _calc_totals(locked_items)

                    order = Order.objects.create(
                        customer=request.user,
                        shipping_full_name=shipping['full_name'],
                        shipping_phone=shipping['phone'],
                        shipping_address_text=shipping['address_text'],
                        shipping_city=shipping['city'],
                        shipping_state=shipping['state'],
                        shipping_pincode=shipping['pincode'],
                        subtotal=order_subtotal,
                        discount_amount=Decimal('0.00'),
                        total_amount=order_total,
                        coupon_code='',
                        payment_method=payment_method,
                        payment_status=Order.PaymentStatus.PENDING,
                    )

                    for bucket in vendor_buckets.values():
                        vendor = bucket[0]['product'].vendor
                        v_subtotal = sum((x['line_total'] for x in bucket), Decimal('0.00'))
                        comm_pct = Decimal(str(getattr(vendor, 'commission_percent', '10.00')))
                        comm_amt = (v_subtotal * comm_pct / Decimal('100')).quantize(
                            Decimal('0.01'), rounding=ROUND_HALF_UP
                        )
                        v_earning = v_subtotal - comm_amt

                        suborder = SubOrder.objects.create(
                            order=order,
                            vendor=vendor,
                            subtotal=v_subtotal,
                            commission_percent_snapshot=comm_pct,
                            commission_amount=comm_amt,
                            vendor_earning=v_earning,
                            status=SubOrder.Status.PENDING,
                        )

                        for x in bucket:
                            var = x['variant']
                            var_label = f"{var.size} / {var.color}"[:80] if var else ''
                            OrderItem.objects.create(
                                suborder=suborder,
                                product=x['product'],
                                variant=var,
                                product_name=x['product'].name[:200],
                                variant_label=var_label,
                                unit_price=x['unit_price'],
                                quantity=x['quantity'],
                            )

                if mode == 'buy_now':
                    request.session.pop('bh_buy_now', None)
                    request.session.modified = True
                else:
                    CartItem.objects.filter(user=request.user).delete()
                    request.session.pop('bh_cart', None)
                    request.session.modified = True

                if payment_method == Order.PaymentMethod.ONLINE:
                    messages.success(
                        request,
                        f"Order #{order.id} placed! (Online payment ippo demo/pending status-il aanu.)"
                    )
                else:
                    messages.success(request, f"Order #{order.id} placed successfully with Cash on Delivery!")
                return redirect('order_detail', order_id=order.id)

            except ValueError as exc:
                messages.error(request, str(exc))

    return render(
        request,
        'catalog/checkout.html',
        {
            'mode': mode,
            'items': items,
            'subtotal': subtotal,
            'delivery_fee': delivery_fee,
            'grand_total': grand_total,
            'total_qty': total_qty,
            'saved_addresses': saved_addresses,
            'selected_addr_id': selected_addr_id,
            'form_vals': form_vals,
            'payment_method': payment_method,
            'login_next': login_next,
            'parent_categories': _get_parent_categories(),
        },
    )
