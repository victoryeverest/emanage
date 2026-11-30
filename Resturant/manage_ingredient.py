from django.db import transaction
from django.core.exceptions import ValidationError
from django.db.models import F
from decimal import Decimal
from .models import RecipeIngredient, IngredientUnitConvertion, Purchase

def calculate_menu_cost(menu):
    total_cost = Decimal(0)

    # Get all ingredients for the menu item
    recipe_ingredients = RecipeIngredient.objects.filter(recipe__menu=menu)

    for ingredient in recipe_ingredients:
        stock_item = ingredient.ingredient  # Get the stock item
        required_quantity = ingredient.quantity  # Get the quantity required in the recipe
        required_unit = ingredient.unit  # Get the unit of measure for the recipe

        # Check if units match, if not, perform unit conversion
        if stock_item.unit != required_unit:
            try:
                conversion = IngredientUnitConvertion.objects.get(
                    ingredient=stock_item, unit2=required_unit, unit1=stock_item.unit
                )
                converted_quantity = required_quantity * conversion.quantity  # Convert to stock unit
            except IngredientUnitConvertion.DoesNotExist:
                raise ValueError(f"Unit conversion not available for {stock_item.name}")
        else:
            converted_quantity = required_quantity  # Use quantity directly if units match

        # Calculate the cost: converted quantity * unit cost
        purchase = Purchase.objects.filter(stock=stock_item).order_by('-purchase_date').first()
        if purchase is None:
            # No purchase history for this ingredient - it contributes no known cost
            continue
        ingredient_cost = converted_quantity * purchase.unit_price

        # Add to total menu cost
        total_cost += ingredient_cost

    return total_cost


def subtract_ingredients_for_menu(menu_id, quantity):
    """
    Subtract ingredients used in the recipe of a menu based on the quantity prepared.

    Args:
        menu_id (int): The ID of the menu item.
        quantity (int): The quantity of the menu item prepared.

    Raises:
        ValidationError: If any ingredient stock is insufficient.
    """
    from .models import Menu, RecipeIngredient, IngredientUnitConvertion

    # Get the menu item using the provided menu_id
    menu = Menu.objects.select_related('category').get(id=menu_id)

    # Fetch the first recipe associated with the menu item
    # Assuming one recipe per menu
    recipe = menu.restaurant_recipes.first()

    # Menu items without a linked recipe do not track stock; skip deduction
    if not recipe:
        return f"No recipe linked for menu: {menu.name}; skipped stock deduction."

    # Fetch all the ingredients required in the recipe
    recipe_ingredients = RecipeIngredient.objects.filter(recipe=recipe)

    # Start a database transaction to ensure atomicity
    with transaction.atomic():
        for recipe_ingredient in recipe_ingredients:
            stock = recipe_ingredient.ingredient  # Get the stock item (ingredient)
            required_quantity = recipe_ingredient.quantity * quantity  # Calculate total required quantity

            # Check if the recipe ingredient's unit is different from the stock's unit
            if recipe_ingredient.unit != stock.unit:
                # Find the conversion rate between the recipe unit and the stock unit
                conversion = IngredientUnitConvertion.objects.filter(
                    ingredient=stock,
                    unit2=recipe_ingredient.unit,
                    unit1=stock.unit
                ).first()
                
                # If no conversion is found, raise an error
                if not conversion:
                    raise ValidationError(
                        f"No unit conversion found for {stock.name} from {recipe_ingredient.unit.name} to {stock.unit.name}"
                    )
                # Convert the required quantity to the stock's unit
                required_quantity *= conversion.quantity

            # Check if there is enough stock available
            if stock.quantity < required_quantity:
                raise ValidationError(f"Insufficient stock for {stock.name}. Required: {required_quantity}, Available: {stock.quantity}")

            # Subtract the required quantity from the stock's available quantity
            stock.quantity -= required_quantity
            stock.save()  # Save the updated stock quantity to the database
            print(f"Subtracted {required_quantity} {stock.unit.name} of {stock.name}")

    # Return a success message indicating the operation was completed
    return f"Ingredients subtracted successfully for {quantity} {menu.name}(s)."
