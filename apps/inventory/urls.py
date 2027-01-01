from django.urls import path

from . import views as v

urlpatterns = [
    path('products/', v.ProductListCreateView.as_view()),
    path('products/<int:pk>/', v.ProductDetailView.as_view()),
    path('products/<int:pk>/delete/', v.product_delete),
    path('suppliers/debt/', v.SupplierDebtView.as_view()),
    path('suppliers/', v.SupplierListCreateView.as_view()),
    path('suppliers/<int:pk>/', v.SupplierDetailView.as_view()),
    path('stock-entries/', v.StockEntryListCreateView.as_view()),
    path('supplier-payments/', v.SupplierPaymentListCreateView.as_view()),
    path('me/', v.me),
    path('stock/', v.stock_list),
    path('lots/', v.lot_trace),
    path('movements/', v.movements),
    path('docs/', v.doc_list),
    path('docs/<int:pk>/', v.doc_detail),
    path('docs/<int:pk>/<str:action>/', v.doc_action),
    path('counts/', v.count_list),
    path('counts/<int:pk>/', v.count_detail),
    path('counts/<int:pk>/<str:action>/', v.count_detail),
    path('norms/', v.norms),
    path('norms/<int:pk>/', v.norm_save),
    path('shorts/', v.short_list),
    path('shorts/<int:pk>/', v.short_fix),
    path('buy/', v.buy),
]
