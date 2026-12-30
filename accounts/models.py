from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        CUSTOMER = 'customer', 'Customer'
        VENDOR = 'vendor', 'Vendor'
        ADMIN = 'admin', 'Admin'

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.CUSTOMER,
    )
    phone = models.CharField(max_length=15, blank=True)

    def __str__(self):
        return f"{self.username} ({self.role})"


class Address(models.Model):
    class Label(models.TextChoices):
        HOME = 'home', 'Home'
        WORK = 'work', 'Work'
        OTHER = 'other', 'Other'

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='addresses',
    )
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=15)
    address_line = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    pincode = models.CharField(max_length=10)
    label = models.CharField(
        max_length=10,
        choices=Label.choices,
        default=Label.HOME,
    )
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if self.is_default:
            Address.objects.filter(
                user=self.user,
                is_default=True,
            ).exclude(pk=self.pk).update(is_default=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.full_name} - {self.city} ({self.label})"


class VendorProfile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='vendor_profile',
    )
    store_name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)

    # Buyer-nu kaanikkunnathu store_name + ee address maathram
    store_address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    pincode = models.CharField(max_length=10)

    # Private fields (Seller & Admin only - Buyer templates-il render cheyyaruthu)
    contact_email = models.EmailField()
    contact_phone = models.CharField(max_length=15)

    logo = models.ImageField(upload_to='vendors/logos/', blank=True, null=True)
    description = models.TextField(blank=True)
    is_approved = models.BooleanField(default=False)
    commission_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=10.00,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def public_address(self):
        return f"{self.store_address}, {self.city}, {self.state} - {self.pincode}"

    def __str__(self):
        return self.store_name
