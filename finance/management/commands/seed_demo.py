"""Демо-данные: python manage.py seed_demo"""
import random
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction as db_transaction
from django.utils import timezone

from finance.models import Account, Category, Counterparty, Document, Kind, Transaction

User = get_user_model()


class Command(BaseCommand):
    help = "Создаёт демо-пользователей, справочники, документы и операции."

    @db_transaction.atomic
    def handle(self, *args, **options):
        if Transaction.objects.exists():
            self.stdout.write(self.style.WARNING("Данные уже есть — пропуск."))
            return
        rnd = random.Random(22)
        today = timezone.localdate()

        User.objects.create_superuser("admin", "admin@example.com", "admin12345")
        manager = User.objects.create_user("manager", "manager@example.com", "demo12345", is_staff=True,
                                           first_name="Ольга", last_name="Руководова")
        user1 = User.objects.create_user("user1", "user1@example.com", "demo12345",
                                         first_name="Иван", last_name="Счётов")
        user2 = User.objects.create_user("user2", "user2@example.com", "demo12345",
                                         first_name="Мария", last_name="Кассова")

        bank = Account.objects.create(name="Расчётный счёт", initial_balance=Decimal("3000000"))
        cash = Account.objects.create(name="Касса", initial_balance=Decimal("150000"))
        accounts = [bank, bank, bank, cash]

        incomes = [Category.objects.create(name=n, kind=Kind.INCOME)
                   for n in ("Продажа продукции", "Оказание услуг", "Прочие доходы")]
        expenses = [Category.objects.create(name=n, kind=Kind.EXPENSE)
                    for n in ("Заработная плата", "Налоги и взносы", "Аренда", "Коммунальные услуги",
                              "Закупка материалов", "Реклама")]

        customers = [Counterparty.objects.create(name=n, inn=i, email="info@example.com") for n, i in (
            ("ООО «Торговый дом Альфа»", "7701234567"), ("АО «Промснабсбыт»", "7702345678"),
            ("ИП Кузнецов Д. С.", "770412345678"))]
        suppliers = [Counterparty.objects.create(name=n, inn=i) for n, i in (
            ("ООО «Металлоторг»", "7703456789"), ("ООО «Канцмир»", "7704567890"),
            ("ООО «ЭнергоСбыт»", "7705678901"), ("ФНС России", ""))]

        docs = []
        for i in range(1, 9):
            status = Document.Status.APPROVED if i <= 5 else rnd.choice(
                [Document.Status.SUBMITTED, Document.Status.DRAFT, Document.Status.REJECTED])
            docs.append(Document.objects.create(
                number=f"{i:04d}", date=today - timedelta(days=rnd.randint(5, 120)),
                counterparty=rnd.choice(customers + suppliers),
                amount=Decimal(rnd.randint(50, 400)) * 1000, status=status,
                author=rnd.choice([user1, user2]), description="Демонстрационный документ",
            ))

        for _ in range(80):
            is_income = rnd.random() < 0.4
            Transaction.objects.create(
                date=today - timedelta(days=rnd.randint(0, 150)),
                kind=Kind.INCOME if is_income else Kind.EXPENSE,
                amount=Decimal(rnd.randint(30, 280) if is_income else rnd.randint(3, 90)) * 1000,
                category=rnd.choice(incomes if is_income else expenses),
                counterparty=rnd.choice(customers if is_income else suppliers),
                account=rnd.choice(accounts), description="Демо-операция",
                created_by=rnd.choice([user1, user2]),
            )
        for doc in [d for d in docs if d.status == Document.Status.APPROVED][:3]:
            Transaction.objects.create(
                date=min(today, doc.date + timedelta(days=3)), kind=Kind.INCOME,
                amount=doc.amount / 2, category=incomes[0], counterparty=doc.counterparty,
                account=bank, document=doc, description=f"Оплата по документу № {doc.number}",
                created_by=user1,
            )

        self.stdout.write(self.style.SUCCESS(
            "Готово. admin/admin12345 (суперпользователь); manager/demo12345 (сотрудник, согласует документы); "
            "user1, user2 / demo12345 (обычные пользователи)."
        ))
