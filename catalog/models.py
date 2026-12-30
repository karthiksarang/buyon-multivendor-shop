from decimal import Decimal
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Min
from accounts.models import VendorProfile


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='subcategories',
    )
    image = models.ImageField(upload_to='categories/', blank=True, null=True)

    class Meta:
        verbose_name_plural = 'Categories'

    def __str__(self):
        return f"{self.parent.name} > {self.name}" if self.parent else self.name


class Brand(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    logo = models.ImageField(upload_to='brands/', blank=True, null=True)

    def __str__(self):
        return self.name


class Product(models.Model):
    vendor = models.ForeignKey(
        VendorProfile,
        on_delete=models.CASCADE,
        related_name='products',
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        related_name='products',
    )
    brand = models.ForeignKey(
        Brand,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='products',
    )
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    description = models.TextField()
    specifications = models.JSONField(default=dict, blank=True)

    mrp = models.DecimalField(max_digits=10, decimal_places=2)
    selling_price = models.DecimalField(max_digits=10, decimal_places=2)
    low_stock_threshold = models.PositiveIntegerField(default=5)

    is_active = models.BooleanField(default=True)
    is_approved = models.BooleanField(default=True)
    views_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        price_changed = True
        if self.pk:
            old = Product.objects.filter(pk=self.pk).values('selling_price').first()
            if old and Decimal(str(old['selling_price'])) == Decimal(str(self.selling_price)):
                price_changed = False
        super().save(*args, **kwargs)
        if price_changed and self.selling_price is not None:
            PriceHistory.objects.create(product=self, price=self.selling_price)

    @property
    def discount_percent(self):
        if self.mrp and self.mrp > 0 and self.selling_price < self.mrp:
            return int(((self.mrp - self.selling_price) / self.mrp) * 100)
        return 0

    @property
    def primary_image(self):
        img = self.images.filter(is_primary=True).first()
        return img or self.images.first()

    @property
    def total_stock(self):
        return sum(v.stock for v in self.variants.all())

    @property
    def avg_rating(self):
        val = self.reviews.filter(is_hidden=False).aggregate(avg=Avg('rating'))['avg']
        return round(float(val), 1) if val else 0.0

    def get_price_index(self):
        if not self.category_id:
            return None
        stats = Product.objects.filter(
            category_id=self.category_id,
            is_active=True,
            is_approved=True,
        ).aggregate(avg_price=Avg('selling_price'), min_price=Min('selling_price'))
        avg_price = stats['avg_price']
        if not avg_price or avg_price <= 0:
            return None
        avg_float = float(avg_price)
        current_float = float(self.selling_price)
        index_value = round((current_float / avg_float) * 100, 1)
        diff_amount = round(current_float - avg_float, 2)
        return {
            'index': index_value,
            'category_avg': round(avg_float, 2),
            'category_min': float(stats['min_price']),
            'diff_amount': abs(diff_amount),
            'diff_percent': round(abs(index_value - 100), 1),
            'is_cheaper': index_value < 100,
        }

    def __str__(self):
        return f"{self.name} - {self.vendor.store_name}"


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='products/')
    is_primary = models.BooleanField(default=False)

    def __str__(self):
        return f"Image for {self.product.name}"


class ProductVariant(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='variants')
    size = models.CharField(max_length=30, blank=True, default='Standard')
    color = models.CharField(max_length=40, blank=True, default='Default')
    sku = models.CharField(max_length=60, unique=True, null=True, blank=True)
    stock = models.PositiveIntegerField(default=0)
    price_override = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['product', 'size', 'color'],
                name='unique_product_size_color',
            )
        ]

    @property
    def effective_price(self):
        return self.price_override if self.price_override is not None else self.product.selling_price

    @property
    def label(self):
        parts = [p for p in [self.size, self.color] if p and p not in ('Standard', 'Default')]
        return ' / '.join(parts) if parts else 'Standard'

    def __str__(self):
        return f"{self.product.name} ({self.label}) - Stock: {self.stock}"


class PriceHistory(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='price_history')
    price = models.DecimalField(max_digits=10, decimal_places=2)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['recorded_at']

    def __str__(self):
        return f"{self.product.name} - Rs.{self.price} ({self.recorded_at:%Y-%m-%d})"


class Review(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews')
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True)
    is_verified_buyer = models.BooleanField(default=False)
    seller_reply = models.TextField(blank=True)
    seller_replied_at = models.DateTimeField(null=True, blank=True)
    helpful_count = models.PositiveIntegerField(default=0)
    is_hidden = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['product', 'buyer'],
                name='unique_review_per_buyer',
            )
        ]
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.rating}-star by {self.buyer.username} on {self.product.name}"


class ReviewMedia(models.Model):
    class MediaType(models.TextChoices):
        IMAGE = 'image', 'Image'
        VIDEO = 'video', 'Video'

    review = models.ForeignKey(Review, on_delete=models.CASCADE, related_name='media')
    file = models.FileField(upload_to='reviews/media/')
    media_type = models.CharField(max_length=10, choices=MediaType.choices, default=MediaType.IMAGE)

    def __str__(self):
        return f"{self.media_type} for Review #{self.review_id}"


from django.conf import settings as _bh_settings


class WishlistItem(models.Model):
    user = models.ForeignKey(
        _bh_settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='wishlist_items',
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='catalog_wishlisted_by',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'product'],
                name='unique_user_product_wishlist',
            )
        ]
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user} liked {self.product}"


class CartItem(models.Model):
    user = models.ForeignKey(
        _bh_settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='cart_items',
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='cart_entries',
    )
    variant = models.ForeignKey(
        ProductVariant,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='cart_entries',
    )
    quantity = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    @property
    def unit_price(self):
        if self.variant and self.variant.price_override is not None:
            return self.variant.price_override
        return self.product.selling_price

    @property
    def line_total(self):
        return self.unit_price * self.quantity

    def __str__(self):
        return f"{self.user} - {self.product} x {self.quantity}"
