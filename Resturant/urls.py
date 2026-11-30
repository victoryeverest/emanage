from django.urls import path
from . import views

urlpatterns = [
    path('waiter/', views.waiter, name='resturant_waiter'),
    path('cashier/', views.cashier, name='resturant_cashier'),
    path('start_day/', views.start_day, name='resturant_start_day'),
    path('end_day/', views.end_day, name='resturant_end_day'),
    path('dashboard/', views.dashboard, name='resturant_dashboard'),

     path('report/export-word/', views. export_report_word_DOC, name='export_word_report'),

 


    path('end_of_day_report/', views.end_of_day_report, name='resturant_end_of_day_report'),


    #menu
    path('menu/', views.menu_list, name='resturant_menu_list'),
    path('menu/category', views.create_category, name='resturant_menu_categorry'),
    path('menu/add/', views.add_menu, name='resturant_add_menu'),
    path('menu/update/<int:pk>/', views.update_menu, name='resturant_update_menu'),
    path('menu/delete/<int:pk>/', views.delete_menu, name='resturant_delete_menu'),

    #sales
    path('create-sale/', views.create_sale, name='resturant_create_sale'),
    path('increase-sale-item/', views.increase_sale_item, name='resturant_increase_sale_item'),
    path('decrease-sale-item/', views.decrease_sale_item, name='resturant_decrease_sale_item'),
    path('set-sale-type/', views.set_sale_type, name='resturant_link_sale_type'),
    path('add-sale-item/', views.add_sale_item, name='resturant_add_sale_item'),
    path('delete-sale-item/', views.delete_sale_item, name='resturant_add_sale_item'),
    path('complete-sale/', views.complete_sale, name='resturant_complete_sale'),
    path('Pay-for-sale/', views.pay_for_sale, name='resturant_pay_for_sale'),
    path('sale/<int:sale_id>/receipt/', views.sale_receipt, name='resturant_sale_receipt'),
    path('update-item-quantity/<int:item_id>/', views.update_item_quantity, name='resturant_update_item_quantity'),
    path('update-table-number/', views.set_sale_table, name='resturant_link_sale_type'),
    path('manager-approve-day/<int:day_id>/', views.manager_approve_day, name='manager_resturant_approve_day'),

    #discount
    path('apply-sale-item-discount/', views.apply_sale_item_discount, name='resturant_apply_sale_item_discount'),
    path('create-sale-discount/', views.apply_sale_discount, name='resturant_apply_sale_discount'),

    # edit sale
    path('get-order-details/<int:sale_id>/', views.get_order_details, name='get_order_details'),
    path('get-menu-items/', views.get_menu_items, name='get_menu_items'),
    path('edit-order/<int:sale_id>/', views.edit_order, name='edit_order'),
    path('delete-order/<int:order_id>/', views.delete_order, name='delete_order'),
    path('send-to-cashier/', views.send_to_cashier, name='send_to_cashier'),
    path('waiter/order-details/<int:order_id>/', views.waiter_order_details, name='waiter_order_details'),
    
    path('report/', views.report_view, name='resturant_report'),
    # path('report/export-excel/', views.export_excel_report, name='export_excel_report'),
    # path('report/export-pdf/', views.export_pdf_report, name='export_pdf_report'),
    path('report/export-food-drink/', views.export_excel_food_drink, name='export_excel_food_drink'),
    path('report/export-payment/', views.export_excel_payment, name='export_excel_payment'),
    path('restaurant/report/export-pdf/',views.export_report_pdf, name='export_pdf_report'),

    path("manager/add-table/", views.add_table, name="add_table"),
    path("apply-discount/", views.apply_discount, name="apply_discount"),
    path("set-complimentary/", views.set_complimentary, name="set_complimentary"),
    path('sale/<int:sale_id>/edit/', views.edit_sale, name='edit_sale'),

    #history 
    path('sales-history/', views.sales_history, name='resturant_sales_history'),
    path('fetch-sales-data/', views.fetch_sales_data, name='resturant_fetch_sales_data'),

    path('daily-sales/', views.daily_sales, name='daily_sales'),  # For fetching daily sales
    path('monthly-sales/', views.monthly_sales, name='monthly_sales'), 

    # Other URL patterns...
    path('waiter/order-history/', views.waiter_order_history, name='resturant_waiter_order_history'),


    # Manage Appproval
    path('manage-approvals/', views.manage_approvals, name='resturant_manage_approvals'),
    path('approve-day/<int:day_id>/', views.approve_day, name='resturant_approve_day'),
    path('approve-discount/<int:discount_id>/', views.approve_discount, name='resturant_approve_discount'),
    path('accounts/', views. accounts_view, name='resturant_account'),    


    #Report
    path('audit-report/', views.audit_report, name='resturant_audit_report'),
    path('end-of-day-report/', views.end_of_day_report, name='resturant_end_of_day_report'),
    path('api/sales/', views.fetch_eod_sales_data, name='resturant_fetch_sales_data'),

    path('make-payment/', views.make_payment, name='resturant_make_payment'),
    path('send-cashier/', views.complete_sale, name='send_to_cashier'),
    path('process-payment/', views.process_payment, name='resturant_process_payment'),
    path('approve-order/', views.approve_order, name='resturant_approve_order'),
    path('get-order-details/<int:sale_id>/', views.get_order_details, name='get_order_details'),
    path('get-drink-order-details/<int:sale_id>/', views.get_drinks_order_details, name='get_drinks_order_details'),
    path('get-receipt-details/<int:sale_id>/', views.get_receipt_details, name='get_receipt_details'),
    
    path('table/', views.view_table, name='view_table'),
    path('waiter/edit-table/<int:order_id>/', views.edit_table, name='edit_table'),
    path('waiter/table-orders/<int:tableId>/', views.table_orders, name='table_orders'),

    path('waiter/order-items/<int:order_id>/', views.order_items_view, name='order-items'),
    path('waiter/table_done/<int:tableId>/', views.table_done, name='table_done'),
    path('get-table-receipt/<int:table_code>/', views.get_table_receipt, name='get_table_receipt'),
    path('waiter/sale_done/', views.sale_done, name='sale_done'),

    path('get-table/<int:table_id>/', views.get_table, name='get_table'),  # Fetch table data
    path('delete-table/<int:table_id>/', views.delete_table, name='delete_table'),  # Delete a table
    path('update-table/', views.update_table, name='update_table'),
    
    path('staff-management/', views.staff_management, name='staff_management'),
    path('edit-staff/<int:staff_id>/', views.edit_staff, name='edit_staff'),
    path('get-staff-form/<int:staff_id>/', views.get_staff_form, name='get_staff_form'),


    path('stock/', views.stock_list, name='resturant_stock_list'),
    path('stock/add/', views.add_stocks, name='resturant_add_stock'),
    path('stock/update/<int:pk>/', views.update_stock, name='resturant_update_stock'),
    path('stock/delete/<int:pk>/', views.delete_stock, name='resturant_delete_stock'),


    path('recipe/', views.recipe_list, name='resturant_recipe_list'),
    path('recipe/add/', views.add_recipes, name='resturant_add_recipe'),
    path('recipe/update/<int:pk>/', views.update_recipe, name='resturant_update_recipe'),
    path('recipe/delete/<int:pk>/', views.delete_recipe, name='resturant_delete_recipe'),

    # path('recipe-ingredient/', views.recipe_ingredient_list, name='resturant_recipe_ingredient_list'),
    path('<int:pk>/recipe-ingredient/add/', views.add_recipe_ingredient, name='resturant_add_recipe_ingredient'),
    # path('recipe-ingredient/update/<int:pk>/', views.update_recipe_ingredient, name='resturant_update_recipe_ingredient'),
    # path('recipe-ingredient/delete/<int:pk>/', views.delete_recipe_ingredient, name='resturant_delete_recipe_ingredient'),

    path('unit/', views.unit_list, name='resturant_unit_list'),
    path('unit/add/', views.add_unit, name='resturant_add_unit'),
    path('unit/update/<int:pk>/', views.update_unit, name='resturant_update_unit'),
    path('unit/delete/<int:pk>/', views.delete_unit, name='resturant_delete_unit'),

    path('ingredient-unit-convertion/<int:pk>', views.ingredient_unit_convertion_list, name='resturant_ingredient_unit_convertion_list'),
    path('ingredient-unit-convertion/update/<int:pk>/', views.update_ingredient_unit_convertion, name='resturant_update_ingredient_unit_convertion'),
    path('ingredient-unit-convertion/delete/<int:pk>/', views.delete_ingredient_unit_convertion, name='resturant_delete_ingredient_unit_convertion'),

    path('api/stock-data/', views.stock_data_api, name='stock_data_api'),
    path('purchase/', views.record_purchase, name='record_purchase'),

]


