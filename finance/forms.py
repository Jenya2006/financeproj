from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import Account, Category, Counterparty, Document, Kind, Transaction

User = get_user_model()


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self, **kwargs):
        kwargs.setdefault("format", "%Y-%m-%d")
        super().__init__(**kwargs)


class StyledMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if not isinstance(field.widget, forms.CheckboxInput):
                css = field.widget.attrs.get("class", "")
                field.widget.attrs["class"] = f"{css} form-control".strip()


class CategoryChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.name} ({obj.get_kind_display().lower()})"


class RegisterForm(StyledMixin, UserCreationForm):
    first_name = forms.CharField(label="Имя", max_length=150)
    last_name = forms.CharField(label="Фамилия", max_length=150)
    email = forms.EmailField(label="E-mail")

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Пользователь с таким e-mail уже зарегистрирован.")
        return email


class TransactionForm(StyledMixin, forms.ModelForm):
    category = CategoryChoiceField(queryset=Category.objects.all(), label="Категория")

    class Meta:
        model = Transaction
        fields = ("date", "kind", "amount", "category", "account", "counterparty", "document", "description")
        widgets = {"date": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["document"].queryset = Document.objects.filter(status=Document.Status.APPROVED)
        self.fields["document"].help_text = "Только согласованные документы."
        self.fields["amount"].widget.attrs.update({"step": "0.01", "min": "0.01"})


class TransactionFilterForm(StyledMixin, forms.Form):
    q = forms.CharField(label="Поиск", required=False)
    date_from = forms.DateField(label="С даты", required=False, widget=DateInput())
    date_to = forms.DateField(label="По дату", required=False, widget=DateInput())
    kind = forms.ChoiceField(label="Тип", required=False, choices=[("", "Все")] + list(Kind.choices))
    category = CategoryChoiceField(queryset=Category.objects.all(), label="Категория", required=False)
    account = forms.ModelChoiceField(queryset=Account.objects.all(), label="Счёт / касса", required=False)

    def clean(self):
        data = super().clean()
        d1, d2 = data.get("date_from"), data.get("date_to")
        if d1 and d2 and d1 > d2:
            raise forms.ValidationError("Дата «с» не может быть позже даты «по».")
        return data


class DocumentForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Document
        fields = ("number", "date", "counterparty", "amount", "description")
        widgets = {"date": DateInput()}

    def clean_number(self):
        return self.cleaned_data["number"].strip()


class DocumentFilterForm(StyledMixin, forms.Form):
    q = forms.CharField(label="Поиск", required=False)
    status = forms.ChoiceField(label="Статус", required=False, choices=[("", "Все")] + list(Document.Status.choices))


class CategoryForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ("name", "kind")


class CounterpartyForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Counterparty
        fields = ("name", "inn", "phone", "email")


class CounterpartyFilterForm(StyledMixin, forms.Form):
    q = forms.CharField(label="Поиск (название / ИНН)", required=False)


class AccountForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Account
        fields = ("name", "initial_balance")


class ReportForm(StyledMixin, forms.Form):
    date_from = forms.DateField(label="С даты", widget=DateInput())
    date_to = forms.DateField(label="По дату", widget=DateInput())

    def clean(self):
        data = super().clean()
        d1, d2 = data.get("date_from"), data.get("date_to")
        if d1 and d2 and d1 > d2:
            raise forms.ValidationError("Дата «с» не может быть позже даты «по».")
        return data
