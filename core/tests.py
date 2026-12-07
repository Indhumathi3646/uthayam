"""Automated checks for the 10 test cases in the project brief, plus page smoke tests."""
from datetime import timedelta
from decimal import Decimal

from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from expenses.models import Expense
from inventory.models import Ingredient, Recipe, RecipeIngredient, Stock, StockTransaction
from inventory.services import InsufficientStock, add_stock, record_wastage
from products.models import Product, ProductCategory
from reports import services as svc
from sales.models import SaleItem
from sales.services import record_sale, remove_sale_item

D = Decimal


def stock_of(name):
    return Stock.objects.get(ingredient__name=name).quantity


class CafeTests(TestCase):
    def setUp(self):
        call_command("seed_data", verbosity=0)
        self.tea = Product.objects.get(name="Tea")
        self.coffee = Product.objects.get(name="Coffee")

    # TEST 1-3
    def test_01_tea_two_cups_is_30(self):
        self.assertEqual(record_sale(self.tea, 2).total, D("30"))

    def test_02_coffee_three_cups_is_75(self):
        self.assertEqual(record_sale(self.coffee, 3).total, D("75"))

    def test_03_total_sales_is_105_and_flows_to_all_periods(self):
        record_sale(self.tea, 2)
        record_sale(self.coffee, 3)
        today = timezone.localdate()
        for start, end in [(today, today), svc.week_bounds(today), svc.month_bounds(today)]:
            self.assertEqual(svc.summary(start, end)["revenue"], D("105.00"))
            self.assertEqual(svc.summary(start, end)["qty"], 5)

    # TEST 4
    def test_04_new_product_appears_on_sales_page(self):
        cat = ProductCategory.objects.get(name="Snacks")
        resp = self.client.post(reverse("products:add"), {"name": "Vada", "category": cat.pk, "price": "8", "is_active": "on"})
        self.assertEqual(resp.status_code, 302)
        self.assertContains(self.client.get(reverse("sales:index")), "Vada")

    # TEST 5
    def test_05_price_change_keeps_old_sale_price(self):
        old = record_sale(self.tea, 1)
        self.client.post(reverse("products:edit", args=[self.tea.pk]), {
            "name": "Tea", "category": self.tea.category_id, "price": "18", "is_active": "on"})
        new = record_sale(Product.objects.get(pk=self.tea.pk), 1)
        old.refresh_from_db()
        self.assertEqual(old.unit_price, D("15.00"))
        self.assertEqual(new.unit_price, D("18.00"))

    def test_05b_removed_product_keeps_history(self):
        record_sale(self.tea, 2)
        self.client.post(reverse("products:delete", args=[self.tea.pk]))
        item = SaleItem.objects.get()
        self.assertIsNone(item.product)
        self.assertEqual((item.product_name, item.total), ("Tea", D("30.00")))

    # TEST 6
    def test_06_adding_stock_increases_it(self):
        before = stock_of("Sugar")
        resp = self.client.post(reverse("inventory:add_stock"), {
            "ingredient": Ingredient.objects.get(name="Sugar").pk, "quantity": "2", "entered_unit": "kg",
            "total_cost": "90", "date": timezone.localdate().isoformat(), "note": ""})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(stock_of("Sugar"), before + 2000)
        # purchase is logged as an inventory purchase, not an operating expense
        self.assertEqual(svc.summary(timezone.localdate(), timezone.localdate())["operating"], D("0"))
        self.assertEqual(svc.summary(timezone.localdate(), timezone.localdate())["purchases"], D("90"))

    # TEST 7
    def test_07_sale_reduces_stock_by_recipe(self):
        b = {n: stock_of(n) for n in ("Tea Powder", "Milk", "Sugar")}
        record_sale(self.tea, 10)
        self.assertEqual(stock_of("Tea Powder"), b["Tea Powder"] - 100)
        self.assertEqual(stock_of("Milk"), b["Milk"] - 1000)
        self.assertEqual(stock_of("Sugar"), b["Sugar"] - 100)
        self.assertEqual(StockTransaction.objects.filter(tx_type="usage").count(), 3)

    def test_07b_snack_deducts_finished_stock(self):
        before = stock_of("Samosa")
        record_sale(Product.objects.get(name="Samosa"), 4)
        self.assertEqual(stock_of("Samosa"), before - 4)

    def test_07c_stock_never_negative_and_sale_rolls_back(self):
        Stock.objects.filter(ingredient__name="Milk").update(quantity=D("150"))
        with self.assertRaises(InsufficientStock):
            record_sale(self.tea, 2)  # needs 200 ml
        self.assertEqual(stock_of("Milk"), D("150"))
        self.assertEqual(stock_of("Tea Powder"), D("5000"))
        self.assertEqual(SaleItem.objects.count(), 0)

    def test_07d_no_recipe_means_no_deduction(self):
        p = Product.objects.create(name="Cake slice", price=D("40"))
        snapshot = list(Stock.objects.values_list("ingredient_id", "quantity"))
        item = record_sale(p, 3)
        self.assertEqual(list(Stock.objects.values_list("ingredient_id", "quantity")), snapshot)
        self.assertEqual(item.cost, 0)

    def test_07e_undo_returns_stock(self):
        before = stock_of("Milk")
        item = record_sale(self.tea, 3)
        remove_sale_item(item)
        self.assertEqual(stock_of("Milk"), before)
        self.assertEqual(SaleItem.objects.count(), 0)
        today = timezone.localdate()
        self.assertEqual(svc.stock_usage(today, today), [])

    def test_low_stock_alerts(self):
        Stock.objects.filter(ingredient__name="Sugar").update(quantity=D("0"))
        Stock.objects.filter(ingredient__name="Milk").update(quantity=D("4000"))
        names = {s.ingredient.name: s.status for s in __import__("inventory.services", fromlist=["x"]).alert_stocks()}
        self.assertEqual(names["Sugar"], "out")
        self.assertEqual(names["Milk"], "low")
        self.assertContains(self.client.get(reverse("core:dashboard")), "Out of stock")

    # TEST 8
    def test_08_reports_use_correct_date_ranges(self):
        today = timezone.localdate()
        record_sale(self.tea, 1)                                              # today
        last_week = timezone.now() - timedelta(days=8)
        record_sale(self.tea, 2, last_week)                                   # outside this week
        ws, we = svc.week_bounds(today)
        self.assertEqual(svc.summary(ws, we)["revenue"], D("15.00"))
        d = timezone.localdate(last_week)
        self.assertEqual(svc.summary(d, d)["revenue"], D("30.00"))
        self.assertEqual(ws.weekday(), 0)
        self.assertEqual(we.weekday(), 6)
        resp = self.client.get(reverse("reports:reports"), {"period": "custom", "start": d.isoformat(), "end": today.isoformat()})
        self.assertContains(resp, "₹45")

    # TEST 9
    def test_09_expenses_change_profit_and_purchases_do_not(self):
        today = timezone.localdate()
        record_sale(self.coffee, 4)  # sales 100, cost: 8g*.9 + 120ml*.06 + 10g*.045 = 7.2+7.2+.45 = 14.85 each
        s = svc.summary(today, today)
        self.assertEqual(s["revenue"], D("100.00"))
        self.assertEqual(s["cogs"], D("59.40"))
        self.assertEqual(s["gross"], D("40.60"))
        self.assertEqual(s["net"], D("40.60"))
        Expense.objects.create(name="Rent", amount=D("30"), category="rent", date=today)
        Expense.objects.create(name="Milk", amount=D("500"), category="milk", date=today)  # stock purchase
        s = svc.summary(today, today)
        self.assertEqual(s["operating"], D("30.00"))
        self.assertEqual(s["net"], D("10.60"))
        Expense.objects.create(name="Bulb", amount=D("20"), category="other", date=today)
        self.assertEqual(svc.summary(today, today)["net"], D("-9.40"))

    def test_09b_wastage_counts_as_loss(self):
        today = timezone.localdate()
        record_wastage(Ingredient.objects.get(name="Milk"), D("1000"), reason="spoiled")
        s = svc.summary(today, today)
        self.assertEqual(s["wastage"], D("60.00"))
        self.assertEqual(s["net"], D("-60.00"))

    def test_weighted_average_cost(self):
        milk = Ingredient.objects.get(name="Milk")
        add_stock(milk, D("30000"), total_cost=D("3600"))   # 30000 @0.06 + 30000 @0.12
        milk.refresh_from_db()
        self.assertEqual(milk.cost_per_unit, D("0.0900"))

    # TEST 10
    def test_10_data_persists_in_sqlite_file(self):
        record_sale(self.tea, 2)
        connection.close()  # drop the connection like a server restart; data must come back from SQLite
        self.assertEqual(SaleItem.objects.get().total, D("30.00"))
        from django.conf import settings
        self.assertEqual(settings.DATABASES["default"]["ENGINE"], "django.db.backends.sqlite3")
        # (the real on-disk restart check is done with the run_checks steps in the README)


class PageSmokeTests(TestCase):
    def setUp(self):
        call_command("seed_data", "--demo", verbosity=0)

    def test_every_page_loads(self):
        tea = Product.objects.get(name="Tea")
        ing = Ingredient.objects.get(name="Milk")
        expense = Expense.objects.first()
        urls = [
            reverse("core:dashboard"), reverse("core:settings"), reverse("sales:index"),
            reverse("products:list"), reverse("products:add"), reverse("products:edit", args=[tea.pk]),
            reverse("inventory:stock"), reverse("inventory:stock") + "?kind=raw&q=m",
            reverse("inventory:item_add"), reverse("inventory:item_edit", args=[ing.pk]),
            reverse("inventory:add_stock"), reverse("inventory:update_stock", args=[ing.pk]),
            reverse("inventory:remove_stock", args=[ing.pk]), reverse("inventory:wastage", args=[ing.pk]),
            reverse("inventory:history"), reverse("inventory:history") + f"?ingredient={ing.pk}&type=usage",
            reverse("inventory:recipes"), reverse("inventory:recipe_edit", args=[tea.pk]),
            reverse("expenses:list"), reverse("expenses:add"), reverse("expenses:edit", args=[expense.pk]),
            reverse("expenses:list") + "?category=rent&q=shop",
            reverse("reports:profit_loss"), reverse("reports:reports"),
        ]
        for period in ("day", "week", "month"):
            urls += [reverse("reports:profit_loss") + f"?period={period}", reverse("reports:reports") + f"?period={period}&q=tea"]
        today = timezone.localdate().isoformat()
        urls.append(reverse("reports:reports") + f"?period=custom&start={today}&end={today}")
        for url in urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, url)

    def test_sales_post_flow_and_messages(self):
        tea = Product.objects.get(name="Tea")
        Stock.objects.update(quantity=D("5000"))
        resp = self.client.post(reverse("sales:add"), {"product_id": tea.pk, "quantity": "2"}, follow=True)
        self.assertContains(resp, "2 × Tea @ ₹15 = ₹30 saved.")
        resp = self.client.post(reverse("sales:add"), {"product_id": tea.pk, "quantity": "0"}, follow=True)
        self.assertContains(resp, "between 1 and 1000")

    def test_recipe_edit_saves(self):
        p = Product.objects.create(name="Lemon Tea", price=D("14"))
        tea_powder, sugar = Ingredient.objects.get(name="Tea Powder"), Ingredient.objects.get(name="Sugar")
        data = {"items-TOTAL_FORMS": "5", "items-INITIAL_FORMS": "0", "items-MIN_NUM_FORMS": "0", "items-MAX_NUM_FORMS": "1000",
                "items-0-ingredient": tea_powder.pk, "items-0-quantity": "6",
                "items-1-ingredient": sugar.pk, "items-1-quantity": "8"}
        for i in range(2, 5):
            data[f"items-{i}-ingredient"] = ""
            data[f"items-{i}-quantity"] = ""
        resp = self.client.post(reverse("inventory:recipe_edit", args=[p.pk]), data)
        self.assertEqual(resp.status_code, 302, getattr(resp, "context", None) and resp.context["formset"].errors)
        self.assertEqual(RecipeIngredient.objects.filter(recipe__product=p).count(), 2)
        before = stock_of("Sugar")
        record_sale(p, 5)
        self.assertEqual(stock_of("Sugar"), before - 40)

    def test_expense_crud_and_filter(self):
        today = timezone.localdate().isoformat()
        self.client.post(reverse("expenses:add"), {"name": "Gas", "amount": "850", "category": "other", "date": today, "description": ""})
        e = Expense.objects.get(name="Gas")
        self.client.post(reverse("expenses:edit", args=[e.pk]), {"name": "Gas cylinder", "amount": "900", "category": "other", "date": today, "description": ""})
        e.refresh_from_db()
        self.assertEqual(e.amount, D("900"))
        self.assertContains(self.client.get(reverse("expenses:list"), {"start": today, "end": today}), "Gas cylinder")
        self.client.post(reverse("expenses:delete", args=[e.pk]))
        self.assertFalse(Expense.objects.filter(pk=e.pk).exists())

    def test_stock_actions(self):
        ing = Ingredient.objects.get(name="Oil")
        today = timezone.localdate().isoformat()
        self.client.post(reverse("inventory:update_stock", args=[ing.pk]), {"new_quantity": "1234", "date": today, "note": "count"})
        self.assertEqual(stock_of("Oil"), D("1234"))
        self.client.post(reverse("inventory:remove_stock", args=[ing.pk]), {"quantity": "34", "date": today, "note": ""})
        self.assertEqual(stock_of("Oil"), D("1200"))
        r = self.client.post(reverse("inventory:remove_stock", args=[ing.pk]), {"quantity": "99999", "date": today, "note": ""})
        self.assertContains(r, "Not enough stock")
        self.client.post(reverse("inventory:wastage", args=[ing.pk]), {"quantity": "100", "reason": "burnt", "date": today})
        self.assertEqual(stock_of("Oil"), D("1100"))
        self.client.post(reverse("inventory:item_add"), {"name": "Cake", "kind": "finished", "unit": "pcs", "opening_stock": "12", "min_stock": "3", "cost_per_unit": "25", "is_active": "on"})
        self.assertEqual(stock_of("Cake"), D("12"))


class ResetTests(TestCase):
    def setUp(self):
        call_command("seed_data", "--demo", verbosity=0)

    def test_needs_confirmation(self):
        self.client.post(reverse("core:reset"), {"scope": "accounts"})
        self.assertTrue(SaleItem.objects.exists())

    def test_clear_accounts_keeps_items_and_stock_consistent(self):
        milk_before = stock_of("Milk")
        self.client.post(reverse("core:reset"), {"scope": "accounts", "confirm": "reset"})
        self.assertFalse(SaleItem.objects.exists() or Expense.objects.exists())
        self.assertTrue(Product.objects.exists() and Recipe.objects.exists())
        self.assertEqual(stock_of("Milk"), milk_before)
        from inventory.views import _stock_rows
        row = [r for r in _stock_rows() if r["ing"].name == "Milk"][0]
        self.assertEqual(row["added"] - row["used"], milk_before)
        self.assertEqual(row["used"], 0)

    def test_zero_stock_and_everything(self):
        self.client.post(reverse("core:reset"), {"scope": "accounts", "zero_stock": "on", "confirm": "RESET"})
        self.assertEqual(stock_of("Milk"), 0)
        self.client.post(reverse("core:reset"), {"scope": "everything", "confirm": "RESET"})
        self.assertFalse(Product.objects.exists() or Ingredient.objects.exists() or ProductCategory.objects.exists())
        self.assertEqual(self.client.get(reverse("core:dashboard")).status_code, 200)
