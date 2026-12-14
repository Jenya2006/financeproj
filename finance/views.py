from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import (
    CreateView, DeleteView, DetailView, ListView, TemplateView, UpdateView,
)

from . import permissions, services
from .aggregates import total
from .forms import (
    AccountForm, CategoryForm, CounterpartyFilterForm, CounterpartyForm,
    DocumentFilterForm, DocumentForm, RegisterForm, ReportForm,
    TransactionFilterForm, TransactionForm,
)
from .models import Account, Category, Counterparty, Document, Kind, Transaction


# ------------------------------------------------------------- миксины доступа
class ManagerRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Только сотрудник (is_staff) или суперпользователь."""

    def test_func(self):
        return permissions.is_manager(self.request.user)


class OwnerCheckMixin:
    """Защита чужих данных: обычный пользователь меняет только свои записи."""

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if not permissions.can_modify_object(self.request.user, obj):
            raise PermissionDenied("Нельзя изменять чужие записи.")
        return obj


class FormPageMixin:
    template_name = "form.html"
    success_message = ""

    def form_valid(self, form):
        response = super().form_valid(form)
        if self.success_message:
            messages.success(self.request, self.success_message)
        return response


class SafeDeleteMixin:
    template_name = "confirm_delete.html"
    success_message = "Запись удалена."

    def form_valid(self, form):
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, "Удаление невозможно: есть связанные записи.")
            return redirect(self.get_success_url())
        messages.success(self.request, self.success_message)
        return response


# ------------------------------------------------------------------ общие
class RegisterView(CreateView):
    form_class = RegisterForm
    template_name = "registration/register.html"
    success_url = reverse_lazy("home")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("home")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(self.request, "Регистрация прошла успешно.")
        return response


class HomeView(LoginRequiredMixin, TemplateView):
    template_name = "home.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        start, end = services.current_month_bounds()
        month_qs = Transaction.objects.filter(date__range=(start, end))
        ctx["month_totals"] = services.totals(month_qs)
        ctx["accounts"] = services.accounts_with_balance()
        ctx["recent"] = Transaction.objects.select_related("category", "counterparty", "account")[:8]
        if permissions.is_manager(self.request.user):
            ctx["pending_docs"] = Document.objects.filter(
                status=Document.Status.SUBMITTED
            ).select_related("counterparty", "author")[:5]
        return ctx


# --------------------------------------------------------------- операции
class TransactionListView(LoginRequiredMixin, ListView):
    model = Transaction
    template_name = "transactions/list.html"
    paginate_by = 15

    def get_queryset(self):
        self.filter_form = TransactionFilterForm(self.request.GET or None)
        qs = Transaction.objects.select_related("category", "counterparty", "account", "document")
        if self.filter_form.is_bound and self.filter_form.is_valid():
            qs = services.filter_transactions(qs, self.filter_form.cleaned_data)
        elif self.filter_form.is_bound:
            qs = qs.none()
        self.sort = self.request.GET.get("sort", "-date")
        qs = qs.order_by(*services.SORTS.get(self.sort, services.SORTS["-date"]))
        self.filtered = qs
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["filter_form"] = self.filter_form
        ctx["totals"] = services.totals(self.filtered)
        return ctx


class TransactionDetailView(LoginRequiredMixin, DetailView):
    model = Transaction
    template_name = "transactions/detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["can_modify"] = permissions.can_modify_object(self.request.user, self.object)
        return ctx


class TransactionCreateView(FormPageMixin, LoginRequiredMixin, CreateView):
    model = Transaction
    form_class = TransactionForm
    extra_context = {"title": "Новая операция"}
    success_message = "Операция сохранена."

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        return super().form_valid(form)


class TransactionUpdateView(FormPageMixin, LoginRequiredMixin, OwnerCheckMixin, UpdateView):
    model = Transaction
    form_class = TransactionForm
    extra_context = {"title": "Редактирование операции"}
    success_message = "Изменения сохранены."


class TransactionDeleteView(SafeDeleteMixin, LoginRequiredMixin, OwnerCheckMixin, DeleteView):
    model = Transaction
    success_url = reverse_lazy("transaction_list")
    success_message = "Операция удалена."

    def form_valid(self, form):
        tx = self.object
        # правило целостности: удаление дохода не должно сделать остаток отрицательным
        if tx.kind == Kind.INCOME and tx.account.balance() - tx.amount < 0:
            messages.error(self.request, "Удаление невозможно: остаток на счёте стал бы отрицательным.")
            return redirect(tx.get_absolute_url())
        return super().form_valid(form)


# -------------------------------------------------------------- документы
class DocumentListView(LoginRequiredMixin, ListView):
    model = Document
    template_name = "documents/list.html"
    paginate_by = 15

    def get_queryset(self):
        self.filter_form = DocumentFilterForm(self.request.GET or None)
        qs = Document.objects.select_related("counterparty", "author")
        if self.filter_form.is_bound and self.filter_form.is_valid():
            d = self.filter_form.cleaned_data
            q = (d.get("q") or "").strip()
            if q:
                qs = qs.filter(
                    Q(number__icontains=q) | Q(description__icontains=q)
                    | Q(counterparty__name__icontains=q)
                )
            if d.get("status"):
                qs = qs.filter(status=d["status"])
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["filter_form"] = self.filter_form
        return ctx


class DocumentDetailView(LoginRequiredMixin, DetailView):
    model = Document
    template_name = "documents/detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        doc, user = self.object, self.request.user
        can_modify = permissions.can_modify_object(user, doc)
        ctx["can_edit"] = can_modify and doc.is_editable
        ctx["can_delete"] = can_modify and doc.status == Document.Status.DRAFT
        ctx["can_submit"] = can_modify and doc.is_editable
        ctx["can_decide"] = (
            permissions.is_manager(user)
            and doc.status == Document.Status.SUBMITTED
            and (doc.author_id != user.id or user.is_superuser)
        )
        ctx["linked"] = doc.transactions.select_related("category", "account")
        ctx["linked_total"] = doc.linked_total()
        ctx["rest"] = doc.amount - ctx["linked_total"]
        return ctx


class DocumentCreateView(FormPageMixin, LoginRequiredMixin, CreateView):
    model = Document
    form_class = DocumentForm
    extra_context = {"title": "Новый документ"}
    success_message = "Документ создан (черновик)."

    def form_valid(self, form):
        form.instance.author = self.request.user
        return super().form_valid(form)


class DocumentUpdateView(FormPageMixin, LoginRequiredMixin, OwnerCheckMixin, UpdateView):
    model = Document
    form_class = DocumentForm
    extra_context = {"title": "Редактирование документа"}
    success_message = "Документ обновлён."

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if not obj.is_editable:
            raise PermissionDenied("Документ на согласовании или согласован — изменение запрещено.")
        return obj


class DocumentDeleteView(SafeDeleteMixin, LoginRequiredMixin, OwnerCheckMixin, DeleteView):
    model = Document
    success_url = reverse_lazy("document_list")
    success_message = "Документ удалён."

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if obj.status != Document.Status.DRAFT:
            raise PermissionDenied("Удалять можно только черновики.")
        return obj


class DocumentStatusView(LoginRequiredMixin, View):
    """POST: submit / approve / reject."""

    http_method_names = ["post"]

    def post(self, request, pk, action):
        document = get_object_or_404(Document, pk=pk)
        try:
            services.change_document_status(document, action, request.user)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            messages.success(request, f"Статус документа: «{document.get_status_display()}».")
        return redirect(document)


# ------------------------------------------------------------ контрагенты
class CounterpartyListView(LoginRequiredMixin, ListView):
    model = Counterparty
    template_name = "counterparties/list.html"
    paginate_by = 15

    def get_queryset(self):
        self.filter_form = CounterpartyFilterForm(self.request.GET or None)
        qs = Counterparty.objects.annotate(
            income=total("transactions__amount", Q(transactions__kind=Kind.INCOME)),
            expense=total("transactions__amount", Q(transactions__kind=Kind.EXPENSE)),
            ops=Count("transactions"),
        )
        if self.filter_form.is_bound and self.filter_form.is_valid():
            q = (self.filter_form.cleaned_data.get("q") or "").strip()
            if q:
                qs = qs.filter(Q(name__icontains=q) | Q(inn__icontains=q))
        return qs.order_by("name")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["filter_form"] = self.filter_form
        return ctx


class CounterpartyDetailView(LoginRequiredMixin, DetailView):
    model = Counterparty
    template_name = "counterparties/detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        txs = self.object.transactions.select_related("category", "account")
        ctx["totals"] = services.totals(txs)
        ctx["transactions"] = txs[:15]
        ctx["documents"] = self.object.documents.all()[:10]
        return ctx


class CounterpartyCreateView(FormPageMixin, LoginRequiredMixin, CreateView):
    model = Counterparty
    form_class = CounterpartyForm
    extra_context = {"title": "Новый контрагент"}
    success_message = "Контрагент добавлен."


class CounterpartyUpdateView(FormPageMixin, LoginRequiredMixin, UpdateView):
    model = Counterparty
    form_class = CounterpartyForm
    extra_context = {"title": "Редактирование контрагента"}
    success_message = "Данные контрагента обновлены."


class CounterpartyDeleteView(SafeDeleteMixin, ManagerRequiredMixin, DeleteView):
    model = Counterparty
    success_url = reverse_lazy("counterparty_list")
    success_message = "Контрагент удалён."


# --------------------------------------------------------------- категории
class CategoryListView(LoginRequiredMixin, ListView):
    model = Category
    template_name = "categories/list.html"

    def get_queryset(self):
        return Category.objects.annotate(
            ops=Count("transactions"), amount=total("transactions__amount")
        ).order_by("kind", "name")


class CategoryCreateView(FormPageMixin, LoginRequiredMixin, CreateView):
    model = Category
    form_class = CategoryForm
    success_url = reverse_lazy("category_list")
    extra_context = {"title": "Новая категория"}
    success_message = "Категория добавлена."


class CategoryUpdateView(FormPageMixin, LoginRequiredMixin, UpdateView):
    model = Category
    form_class = CategoryForm
    success_url = reverse_lazy("category_list")
    extra_context = {"title": "Редактирование категории"}
    success_message = "Категория обновлена."


class CategoryDeleteView(SafeDeleteMixin, ManagerRequiredMixin, DeleteView):
    model = Category
    success_url = reverse_lazy("category_list")
    success_message = "Категория удалена."


# ------------------------------------------------------------------ счета
class AccountListView(LoginRequiredMixin, ListView):
    template_name = "accounts/list.html"
    context_object_name = "accounts"

    def get_queryset(self):
        return services.accounts_with_balance()


class AccountCreateView(FormPageMixin, ManagerRequiredMixin, CreateView):
    model = Account
    form_class = AccountForm
    success_url = reverse_lazy("account_list")
    extra_context = {"title": "Новый счёт / касса"}
    success_message = "Счёт добавлен."


class AccountUpdateView(FormPageMixin, ManagerRequiredMixin, UpdateView):
    model = Account
    form_class = AccountForm
    success_url = reverse_lazy("account_list")
    extra_context = {"title": "Редактирование счёта"}
    success_message = "Счёт обновлён."


class AccountDeleteView(SafeDeleteMixin, ManagerRequiredMixin, DeleteView):
    model = Account
    success_url = reverse_lazy("account_list")
    success_message = "Счёт удалён."


# ------------------------------------------------------------------ отчёт
class ReportView(LoginRequiredMixin, TemplateView):
    template_name = "reports/period.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        start, end = services.current_month_bounds()
        form = ReportForm(self.request.GET or None, initial={"date_from": start, "date_to": end})
        ctx["form"] = form
        if form.is_bound:
            data = form.cleaned_data if form.is_valid() else None
        else:
            data = {"date_from": start, "date_to": end}
        if data:
            ctx["report"] = services.period_report(data["date_from"], data["date_to"])
        return ctx
