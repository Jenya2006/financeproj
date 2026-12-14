from django.contrib import admin

from .models import Account, Category, Counterparty, Document, Transaction


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "kind")
    list_filter = ("kind",)
    search_fields = ("name",)


@admin.register(Counterparty)
class CounterpartyAdmin(admin.ModelAdmin):
    list_display = ("name", "inn", "phone", "email")
    search_fields = ("name", "inn")


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = ("name", "initial_balance")


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("number", "date", "counterparty", "amount", "status", "author")
    list_filter = ("status",)
    search_fields = ("number", "counterparty__name")
    readonly_fields = ("author",)

    def save_model(self, request, obj, form, change):
        if not change:
            obj.author = request.user
        super().save_model(request, obj, form, change)


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("date", "kind", "amount", "category", "counterparty", "account", "created_by")
    list_filter = ("kind", "category", "account")
    search_fields = ("description", "counterparty__name")
    date_hierarchy = "date"
    readonly_fields = ("created_by",)

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
