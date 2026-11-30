from django import forms
from .models import CustomUser
from django.contrib.auth.forms import UserCreationForm
from tenants.models import Tenant

class UserRegistrationForm(UserCreationForm):

    class Meta:
        model = CustomUser
        fields = ['username', 'email', 'avatar', 'phone', 'role', 'section', 'description']

    def save(self, commit=True):
        user = super(UserRegistrationForm, self).save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        # Staff created inside a business automatically belong to that business.
        if not user.tenant_id and hasattr(self, 'tenant'):
            user.tenant = self.tenant
        if commit:
            user.save()
        return user


class UserUpdateForm(forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = ['email', 'avatar', 'phone', 'role', 'description']


class BusinessSignupForm(UserCreationForm):
    """Self-service signup: creates a new business (tenant) and its owner."""

    business_name = forms.CharField(
        max_length=120,
        label='Business name',
        help_text='The name of your restaurant, salon, shop or lounge',
    )

    class Meta:
        model = CustomUser
        fields = ['username', 'business_name']

    def clean_business_name(self):
        name = self.cleaned_data['business_name'].strip()
        if Tenant.objects.filter(name__iexact=name).exists():
            raise forms.ValidationError('A business with this name is already registered.')
        return name

    def save(self, commit=True):
        tenant = Tenant.objects.create(name=self.cleaned_data['business_name'])
        user = super(BusinessSignupForm, self).save(commit=False)
        user.set_password(self.cleaned_data['password1'])
        user.tenant = tenant
        user.role = 'Manager'
        user.section = 'restaurant'
        user.level = 3
        if commit:
            user.save()
        return user
