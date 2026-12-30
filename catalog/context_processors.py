from django.db.models import Sum
from django.db.utils import OperationalError, ProgrammingError


def buyer_bag_counts(request):
    cart_count = 0
    like_count = 0
    try:
        if request.user.is_authenticated:
            from .models import CartItem, WishlistItem
            cart_count = CartItem.objects.filter(user=request.user).aggregate(total=Sum('quantity'))['total'] or 0
            like_count = WishlistItem.objects.filter(user=request.user).count()
        else:
            sess_cart = request.session.get('bh_cart', {})
            if isinstance(sess_cart, dict):
                cart_count = sum(int(v.get('quantity', 0)) for v in sess_cart.values() if isinstance(v, dict))
            sess_wish = request.session.get('bh_wishlist', [])
            if isinstance(sess_wish, list):
                like_count = len(set(sess_wish))
    except (OperationalError, ProgrammingError):
        pass
    return {
        'nav_cart_count': cart_count,
        'nav_like_count': like_count,
    }
