from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.utils.text import slugify
from .models import Address, VendorProfile

User = get_user_model()

INPUT_CSS = (
    'w-full border border-gray-300 rounded-md px-3 py-2 text-sm '
    'bg-white focus:outline-none focus:ring-2 focus:ring-amber-500'
)
CHECKBOX_CSS = 'h-4 w-4 text-amber-500 border-gray-300 rounded'


class TailwindFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', CHECKBOX_CSS)
            else:
                field.widget.attrs.setdefault('class', INPUT_CSS)


class RoleLoginForm(TailwindFormMixin, forms.Form):
    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'placeholder': 'Enter username'}),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': 'Enter password'}),
    )


class BuyerRegistrationForm(TailwindFormMixin, UserCreationForm):
    email = forms.EmailField(required=True)
    first_name = forms.CharField(max_length=100, required=True)
    last_name = forms.CharField(max_length=100, required=False)
    phone = forms.CharField(max_length=15, required=True)

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'phone')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('This email is already registered.')
        return email


class BuyerProfileForm(TailwindFormMixin, forms.ModelForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email', 'phone')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Another account uses this email.')
        return email


class AddressForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = Address
        fields = (
            'full_name',
            'phone',
            'address_line',
            'city',
            'state',
            'pincode',
            'label',
            'is_default',
        )
        widgets = {
            'address_line': forms.Textarea(attrs={'rows': 2}),
        }


class SellerRegistrationForm(TailwindFormMixin, UserCreationForm):
    email = forms.EmailField(required=True, label='Login Email')
    phone = forms.CharField(max_length=15, required=True, label='Owner Phone')

    store_name = forms.CharField(max_length=120)
    store_address = forms.CharField(widget=forms.Textarea(attrs={'rows': 2}))
    city = forms.CharField(max_length=100)
    state = forms.CharField(max_length=100)
    pincode = forms.CharField(max_length=10)
    contact_email = forms.EmailField(label='Store Contact Email (private)')
    contact_phone = forms.CharField(max_length=15, label='Store Contact Phone (private)')
    description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 2}),
    )

    class Meta:
        model = User
        fields = ('username', 'email', 'phone')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('This email is already registered.')
        return email

    def clean_store_name(self):
        name = self.cleaned_data['store_name'].strip()
        if VendorProfile.objects.filter(store_name__iexact=name).exists():
            raise forms.ValidationError('A store with this name already exists.')
        return name

    def create_vendor(self):
        user = self.save(commit=False)
        user.role = User.Role.VENDOR
        user.email = self.cleaned_data['email']
        user.phone = self.cleaned_data['phone']
        user.save()

        base_slug = slugify(self.cleaned_data['store_name']) or 'store'
        slug = base_slug
        counter = 1
        while VendorProfile.objects.filter(slug=slug).exists():
            counter += 1
            slug = f'{base_slug}-{counter}'

        VendorProfile.objects.create(
            user=user,
            store_name=self.cleaned_data['store_name'],
            slug=slug,
            store_address=self.cleaned_data['store_address'],
            city=self.cleaned_data['city'],
            state=self.cleaned_data['state'],
            pincode=self.cleaned_data['pincode'],
            contact_email=self.cleaned_data['contact_email'],
            contact_phone=self.cleaned_data['contact_phone'],
            description=self.cleaned_data['description'],
            is_approved=False,
        )
        return user
