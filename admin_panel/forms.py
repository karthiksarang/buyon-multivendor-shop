from decimal import Decimal
from django import forms
from PIL import Image, UnidentifiedImageError

from accounts.models import VendorProfile
from catalog.models import Brand, Category
from orders.models import VendorPayout

MAX_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP', 'GIF'}


def validate_image_file(uploaded):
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
        raise forms.ValidationError("Please upload a valid image (JPG, PNG, WEBP, GIF).")
    finally:
        try:
            uploaded.seek(pos)
        except Exception:
            pass
    if fmt not in ALLOWED_IMAGE_FORMATS:
        raise forms.ValidationError("Supported image formats: JPG, PNG, WEBP, GIF.")
    return uploaded


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name', 'parent', 'image']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Footwear or Wireless Audio'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Category.objects.select_related('parent').order_by('parent__name', 'name')
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        self.fields['parent'].queryset = qs
        self.fields['parent'].empty_label = 'Top-level Category (no parent)'
        self.fields['parent'].required = False

    def clean_image(self):
        img = self.cleaned_data.get('image')
        if img and hasattr(img, 'content_type'):
            validate_image_file(img)
        return img


class BrandForm(forms.ModelForm):
    class Meta:
        model = Brand
        fields = ['name', 'logo']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Boat, Nike, Sony'}),
        }

    def clean_logo(self):
        logo = self.cleaned_data.get('logo')
        if logo and hasattr(logo, 'content_type'):
            validate_image_file(logo)
        return logo


class PayoutForm(forms.ModelForm):
    class Meta:
        model = VendorPayout
        fields = ['vendor', 'amount', 'status', 'reference_id']
        widgets = {
            'amount': forms.NumberInput(attrs={'step': '0.01', 'min': '0.01', 'placeholder': 'e.g. 2500.00'}),
            'reference_id': forms.TextInput(attrs={'placeholder': 'UTR / Bank ref (optional)'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['vendor'].queryset = VendorProfile.objects.order_by('store_name')
        self.fields['vendor'].empty_label = 'Select seller store'

    def clean_amount(self):
        amt = self.cleaned_data.get('amount')
        if amt is None or amt <= Decimal('0'):
            raise forms.ValidationError("Payout amount must be greater than zero.")
        return amt
