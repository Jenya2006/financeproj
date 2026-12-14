from django.urls import path

from . import views

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("register/", views.RegisterView.as_view(), name="register"),

    path("transactions/", views.TransactionListView.as_view(), name="transaction_list"),
    path("transactions/new/", views.TransactionCreateView.as_view(), name="transaction_create"),
    path("transactions/<int:pk>/", views.TransactionDetailView.as_view(), name="transaction_detail"),
    path("transactions/<int:pk>/edit/", views.TransactionUpdateView.as_view(), name="transaction_update"),
    path("transactions/<int:pk>/delete/", views.TransactionDeleteView.as_view(), name="transaction_delete"),

    path("documents/", views.DocumentListView.as_view(), name="document_list"),
    path("documents/new/", views.DocumentCreateView.as_view(), name="document_create"),
    path("documents/<int:pk>/", views.DocumentDetailView.as_view(), name="document_detail"),
    path("documents/<int:pk>/edit/", views.DocumentUpdateView.as_view(), name="document_update"),
    path("documents/<int:pk>/delete/", views.DocumentDeleteView.as_view(), name="document_delete"),
    path("documents/<int:pk>/<slug:action>/", views.DocumentStatusView.as_view(), name="document_status"),

    path("counterparties/", views.CounterpartyListView.as_view(), name="counterparty_list"),
    path("counterparties/new/", views.CounterpartyCreateView.as_view(), name="counterparty_create"),
    path("counterparties/<int:pk>/", views.CounterpartyDetailView.as_view(), name="counterparty_detail"),
    path("counterparties/<int:pk>/edit/", views.CounterpartyUpdateView.as_view(), name="counterparty_update"),
    path("counterparties/<int:pk>/delete/", views.CounterpartyDeleteView.as_view(), name="counterparty_delete"),

    path("categories/", views.CategoryListView.as_view(), name="category_list"),
    path("categories/new/", views.CategoryCreateView.as_view(), name="category_create"),
    path("categories/<int:pk>/edit/", views.CategoryUpdateView.as_view(), name="category_update"),
    path("categories/<int:pk>/delete/", views.CategoryDeleteView.as_view(), name="category_delete"),

    path("bank-accounts/", views.AccountListView.as_view(), name="account_list"),
    path("bank-accounts/new/", views.AccountCreateView.as_view(), name="account_create"),
    path("bank-accounts/<int:pk>/edit/", views.AccountUpdateView.as_view(), name="account_update"),
    path("bank-accounts/<int:pk>/delete/", views.AccountDeleteView.as_view(), name="account_delete"),

    path("reports/", views.ReportView.as_view(), name="report"),
]
