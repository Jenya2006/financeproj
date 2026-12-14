from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from .aggregates import total

User = settings.AUTH_USER_MODEL

POSITIVE = [MinValueValidator(Decimal("0.01"), "Сумма должна быть больше нуля.")]


class Kind(models.TextChoices):
    INCOME = "income", "Доход"
    EXPENSE = "expense", "Расход"


class Category(models.Model):
    name = models.CharField("Название", max_length=120)
    kind = models.CharField("Тип", max_length=10, choices=Kind.choices)

    class Meta:
        verbose_name = "Категория операций"
        verbose_name_plural = "Категории операций"
        ordering = ["kind", "name"]
        constraints = [
            models.UniqueConstraint(fields=["name", "kind"], name="uniq_category_name_kind"),
        ]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("category_list")


class Counterparty(models.Model):
    name = models.CharField("Наименование", max_length=200)
    inn = models.CharField(
        "ИНН", max_length=12, blank=True,
        validators=[RegexValidator(r"^\d{10}(\d{2})?$", "ИНН: 10 или 12 цифр.")],
    )
    phone = models.CharField("Телефон", max_length=30, blank=True)
    email = models.EmailField("E-mail", blank=True)

    class Meta:
        verbose_name = "Контрагент"
        verbose_name_plural = "Контрагенты"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["inn"], condition=~Q(inn=""), name="uniq_counterparty_inn",
                violation_error_message="Контрагент с таким ИНН уже существует.",
            ),
        ]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("counterparty_detail", args=[self.pk])


class Account(models.Model):
    name = models.CharField("Название", max_length=120, unique=True)
    initial_balance = models.DecimalField(
        "Начальный остаток", max_digits=14, decimal_places=2, default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"), "Остаток не может быть отрицательным.")],
    )

    class Meta:
        verbose_name = "Счёт / касса"
        verbose_name_plural = "Счета и кассы"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("account_list")

    def balance(self, exclude_pk=None):
        """Текущий остаток = начальный + доходы − расходы."""
        qs = self.transactions.all()
        if exclude_pk is not None:
            qs = qs.exclude(pk=exclude_pk)
        agg = qs.aggregate(
            inc=total("amount", Q(kind=Kind.INCOME)),
            exp=total("amount", Q(kind=Kind.EXPENSE)),
        )
        return self.initial_balance + agg["inc"] - agg["exp"]


class Document(models.Model):
    """Финансовый документ. Бизнес-процесс: черновик → на согласовании → согласован / отклонён."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Черновик"
        SUBMITTED = "submitted", "На согласовании"
        APPROVED = "approved", "Согласован"
        REJECTED = "rejected", "Отклонён"

    number = models.CharField("Номер", max_length=50, unique=True)
    date = models.DateField("Дата", default=timezone.localdate)
    counterparty = models.ForeignKey(
        Counterparty, verbose_name="Контрагент", on_delete=models.PROTECT, related_name="documents",
    )
    amount = models.DecimalField("Сумма", max_digits=14, decimal_places=2, validators=POSITIVE)
    description = models.CharField("Описание", max_length=255, blank=True)
    status = models.CharField("Статус", max_length=12, choices=Status.choices, default=Status.DRAFT)
    author = models.ForeignKey(User, verbose_name="Автор", on_delete=models.PROTECT, related_name="documents")

    class Meta:
        verbose_name = "Финансовый документ"
        verbose_name_plural = "Финансовые документы"
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"Документ № {self.number} от {self.date:%d.%m.%Y}"

    def get_absolute_url(self):
        return reverse("document_detail", args=[self.pk])

    @property
    def is_editable(self):
        return self.status in (self.Status.DRAFT, self.Status.REJECTED)

    def linked_total(self, exclude_pk=None):
        qs = self.transactions.all()
        if exclude_pk is not None:
            qs = qs.exclude(pk=exclude_pk)
        return qs.aggregate(s=total("amount"))["s"]

    def clean(self):
        if self.date and self.date > timezone.localdate():
            raise ValidationError({"date": "Дата документа не может быть в будущем."})


class Transaction(models.Model):
    date = models.DateField("Дата", default=timezone.localdate, db_index=True)
    kind = models.CharField("Тип", max_length=10, choices=Kind.choices)
    amount = models.DecimalField("Сумма", max_digits=14, decimal_places=2, validators=POSITIVE)
    category = models.ForeignKey(Category, verbose_name="Категория", on_delete=models.PROTECT, related_name="transactions")
    counterparty = models.ForeignKey(
        Counterparty, verbose_name="Контрагент", null=True, blank=True,
        on_delete=models.PROTECT, related_name="transactions",
    )
    account = models.ForeignKey(Account, verbose_name="Счёт / касса", on_delete=models.PROTECT, related_name="transactions")
    document = models.ForeignKey(
        Document, verbose_name="Документ-основание", null=True, blank=True,
        on_delete=models.PROTECT, related_name="transactions",
    )
    description = models.CharField("Назначение", max_length=255, blank=True)
    created_by = models.ForeignKey(User, verbose_name="Создал", on_delete=models.PROTECT, related_name="transactions")

    class Meta:
        verbose_name = "Финансовая операция"
        verbose_name_plural = "Финансовые операции"
        ordering = ["-date", "-id"]

    def __str__(self):
        sign = "+" if self.kind == Kind.INCOME else "−"
        return f"{self.date:%d.%m.%Y} {sign}{self.amount} ({self.category})"

    def get_absolute_url(self):
        return reverse("transaction_detail", args=[self.pk])

    def clean(self):
        """Проверки корректности и целостности данных."""
        errors = {}

        if self.date and self.date > timezone.localdate():
            errors["date"] = "Дата операции не может быть в будущем."

        if self.category_id and self.kind and self.category.kind != self.kind:
            errors["category"] = "Тип категории не совпадает с типом операции."

        if self.document_id:
            doc = self.document
            if doc.status != Document.Status.APPROVED:
                errors["document"] = "Основанием может быть только согласованный документ."
            elif self.counterparty_id and self.counterparty_id != doc.counterparty_id:
                errors["counterparty"] = "Контрагент не совпадает с контрагентом документа."
            else:
                if not self.counterparty_id:
                    self.counterparty = doc.counterparty
                if self.amount and self.amount > 0:
                    used = doc.linked_total(exclude_pk=self.pk)
                    if used + self.amount > doc.amount:
                        errors["amount"] = f"Сумма превышает остаток по документу ({doc.amount - used} ₽)."

        if self.account_id and self.amount and self.kind and "amount" not in errors:
            delta = self.amount if self.kind == Kind.INCOME else -self.amount
            if self.account.balance(exclude_pk=self.pk) + delta < 0:
                errors["amount"] = "Недостаточно средств на счёте."

        if errors:
            raise ValidationError(errors)
