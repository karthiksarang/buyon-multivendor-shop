from decimal import Decimal
from django import forms
from PIL import Image, UnidentifiedImageError

from accounts.models import VendorProfile
from catalog.models import Brand, Category, Product, ProductVariant

MAX_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP', 'GIF'}


def validate_uploaded_image(uploaded):
    if not uploaded:
        return None
    if uploaded.size > MAX_IMAGE_BYTES:
        raise forms.ValidationError("Image size must be 5 MB or smaller.")
    try:
        pos = uploaded.tell()
    except Exception:
        pos = 0
    try:
        img = Image.open(uploaded)
        fmt = (img.format or '').upper()
        img.verify()
    except (UnidentifiedImageError, OSError, ValueError):
        raise forms.ValidationError("Please upload a valid image file (JPG, PNG, WEBP, or GIF).")
    finally:
        try:
            uploaded.seek(pos)
        except Exception:
            pass
    if fmt not in ALLOWED_IMAGE_FORMATS:
        raise forms.ValidationError("Supported image formats: JPG, PNG, WEBP, GIF.")
    return uploaded


class SellerProductForm(forms.ModelForm):
    new_brand = forms.CharField(
        required=False,
        max_length=100,
        label="Or Add New Brand",
        widget=forms.TextInput(attrs={'placeholder': 'Type new brand name (optional)'}),
    )

    class Meta:
        model = Product
        fields = [
            'name',
            'category',
            'brand',
            'description',
            'mrp',
            'selling_price',
            'low_stock_threshold',
            'is_active',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Wireless Noise-Canceling Earbuds'}),
            'description': forms.Textarea(attrs={'rows': 5, 'placeholder': 'Describe features, materials, warranty, and what is in the box...'}),
            'mrp': forms.NumberInput(attrs={'step': '0.01', 'min': '0', 'placeholder': 'e.g. 2999.00'}),
            'selling_price': forms.NumberInput(attrs={'step': '0.01', 'min': '1', 'placeholder': 'e.g. 1899.00'}),
            'low_stock_threshold': forms.NumberInput(attrs={'min': '1', 'max': '500'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].queryset = Category.objects.select_related('parent').order_by('parent__name', 'name')
        self.fields['category'].empty_label = 'Select category'
        self.fields['category'].required = True
        self.fields['brand'].queryset = Brand.objects.order_by('name')
        self.fields['brand'].empty_label = 'No brand / Generic'

    def clean_mrp(self):
        mrp = self.cleaned_data.get('mrp')
        if mrp is None or mrp <= Decimal('0'):
            raise forms.ValidationError("MRP must be greater than zero.")
        return mrp

    def clean_selling_price(self):
        sp = self.cleaned_data.get('selling_price')
        if sp is None or sp <= Decimal('0'):
            raise forms.ValidationError("Selling price must be greater than zero.")
        return sp

    def clean(self):
        cleaned = super().clean()
        mrp = cleaned.get('mrp')
        sp = cleaned.get('selling_price')
        if mrp is not None and sp is not None and sp > mrp:
            self.add_error('selling_price', "Selling price cannot be higher than MRP.")
        return cleaned


class ProductVariantForm(forms.ModelForm):
    class Meta:
        model = ProductVariant
        fields = ['size', 'color', 'sku', 'stock', 'price_override']
        widgets = {
            'size': forms.TextInput(attrs={'placeholder': 'Standard / M / UK 9'}),
            'color': forms.TextInput(attrs={'placeholder': 'Default / Black'}),
            'sku': forms.TextInput(attrs={'placeholder': 'Optional unique SKU'}),
            'stock': forms.NumberInput(attrs={'min': '0'}),
            'price_override': forms.NumberInput(attrs={'step': '0.01', 'min': '1', 'placeholder': 'Optional'}),
        }

    def clean_size(self):
        val = (self.cleaned_data.get('size') or '').strip()
        return val or 'Standard'

    def clean_color(self):
        val = (self.cleaned_data.get('color') or '').strip()
        return val or 'Default'

    def clean_sku(self):
        val = (self.cleaned_data.get('sku') or '').strip()
        return val or None

    def clean_price_override(self):
        val = self.cleaned_data.get('price_override')
        if val is not None and val <= Decimal('0'):
            raise forms.ValidationError("Override price must be greater than zero.")
        return val


class VendorProfileForm(forms.ModelForm):
    remove_logo = forms.BooleanField(required=False, label="Remove current store logo")

    class Meta:
        model = VendorProfile
        fields = [
            'store_name',
            'description',
            'store_address',
            'city',
            'state',
            'pincode',
            'contact_email',
            'contact_phone',
            'logo',
        ]
        widgets = {
            'store_address': forms.Textarea(attrs={'rows': 3}),
            'description': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Tell buyers about your store and products...'}),
        }

    def clean_logo(self):
        logo = self.cleaned_data.get('logo')
        if logo and hasattr(logo, 'content_type'):
            validate_uploaded_image(logo)
        return logo
