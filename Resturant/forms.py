from django import forms
from .models import Menu, Category, Table, Stock, Recipe, RecipeIngredient, Unit, IngredientUnitConvertion, Purchase

class MenuForm(forms.ModelForm):
    class Meta:
        model = Menu
        fields = ['name','price','category','main_category', 'description']

from .models import Day
from users.models import CustomUser as User
class StartDayForm(forms.ModelForm):
    waiters = forms.ModelMultipleChoiceField(
        queryset=User.objects.filter(role='Waiter', section='restaurant'),
        widget=forms.CheckboxSelectMultiple,  # Use a checkbox for selecting multiple waiters
        label="Waiters"
    )

    class Meta:
        model = Day
        fields = ['start_amount', 'waiters']
class EndDayForm(forms.Form):
    end_amount = forms.DecimalField(max_digits=15, decimal_places=2, label="End Amount")

class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name']

from .models import Sale, SaleItem
from users.models import CustomUser


class SaleForm(forms.ModelForm):
    class Meta:
        model = Sale
        fields = ['completed', 'paid', 'total']


class SaleItemForm(forms.ModelForm):
    class Meta:
        model = SaleItem
        fields = ['product', 'quantity', 'price', 'total']

    def __init__(self, *args, **kwargs):
        super(SaleItemForm, self).__init__(*args, **kwargs)
        self.fields['product'].disabled = True
        self.fields['price'].disabled = True
        self.fields['quantity'].disabled = True
        self.fields['total'].disabled = True


class StaffForm(forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = ['avatar','username','phone' ,'email','role']


class StockForm(forms.ModelForm):
    class Meta:
        model = Stock
        fields = ['name', 'image' ,'quantity', 'unit', 'description', 'reorder_level']


class RecipeForm(forms.ModelForm):
    class Meta:
        model = Recipe
        fields = ['menu', 'description']

class RecipeIngredientForm(forms.ModelForm):
    class Meta:
        model = RecipeIngredient
        fields = ['ingredient', 'quantity', 'unit']


class UnitForm(forms.ModelForm):
    class Meta:
        model = Unit
        fields = ['name', 'abbreviation', 'description']

class IngredientUnitConvertionForm(forms.ModelForm):
    class Meta:
        model = IngredientUnitConvertion
        fields = ['unit2', 'quantity']


class PurchaseForm(forms.ModelForm):
    class Meta:
        model = Purchase
        fields = ['stock', 'quantity', 'unit_price', 'supplier_name']