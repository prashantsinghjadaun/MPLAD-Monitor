import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from mplad_monitor.test_helpers import TODAY, make_expenditure, make_project, make_users

from .forms import ExpenditureForm
from .models import Expenditure


class ExpenditureFormTests(TestCase):
    def setUp(self):
        self.project = make_project()

    def data(self, **overrides):
        values = {"project": self.project.pk, "amount": "5000", "expenditure_date": TODAY,
                  "category": "MATERIAL", "vendor_name": "ABC", "bill_number": "B1"}
        values.update(overrides)
        return values

    def test_valid(self):
        self.assertTrue(ExpenditureForm(data=self.data()).is_valid())

    def test_zero_and_negative_rejected(self):
        self.assertIn("amount", ExpenditureForm(data=self.data(amount="0")).errors)
        self.assertIn("amount", ExpenditureForm(data=self.data(amount="-10")).errors)

    def test_future_date_rejected(self):
        form = ExpenditureForm(data=self.data(expenditure_date=TODAY + timedelta(days=1)))
        self.assertIn("expenditure_date", form.errors)

    def test_date_before_project_start_rejected(self):
        form = ExpenditureForm(data=self.data(expenditure_date=self.project.start_date - timedelta(days=1)))
        self.assertIn("expenditure_date", form.errors)

    def test_bill_attachment_valid_and_invalid_types(self):
        valid_pdf = SimpleUploadedFile("receipt.pdf", b"%PDF-1.4 content", content_type="application/pdf")
        form = ExpenditureForm(data=self.data(), files={"bill_attachment": valid_pdf})
        self.assertTrue(form.is_valid())

        bad_exe = SimpleUploadedFile("virus.exe", b"MZ", content_type="application/octet-stream")
        bad_form = ExpenditureForm(data=self.data(), files={"bill_attachment": bad_exe})
        self.assertIn("bill_attachment", bad_form.errors)

    def test_bill_attachment_oversize_rejected(self):
        big_file = SimpleUploadedFile("big.png", b"x" * (5 * 1024 * 1024 + 1), content_type="image/png")
        form = ExpenditureForm(data=self.data(), files={"bill_attachment": big_file})
        self.assertIn("bill_attachment", form.errors)


class ExpenditureViewTests(TestCase):
    def setUp(self):
        self.admin_user, self.staff_user = make_users()
        self.project = make_project()

    def test_staff_records_expenditure(self):
        self.client.login(username="staff_t", password="pass12345")
        response = self.client.post(reverse("finance:create"), {
            "project": self.project.pk, "amount": "2500.50", "expenditure_date": TODAY,
            "category": "LABOUR", "vendor_name": "XYZ", "bill_number": "Q-9"})
        self.assertRedirects(response, reverse("projects:detail", args=[self.project.pk]))
        self.assertEqual(Expenditure.objects.get().recorded_by, self.staff_user)

    def test_over_budget_shows_warning(self):
        self.client.login(username="staff_t", password="pass12345")
        response = self.client.post(reverse("finance:create"), {
            "project": self.project.pk, "amount": "150000", "expenditure_date": TODAY,
            "category": "MATERIAL", "vendor_name": "XYZ", "bill_number": "Q-10"}, follow=True)
        levels = [m.tags for m in response.context["messages"]]
        self.assertIn("warning", levels)

    def test_list_total_follows_filter(self):
        make_expenditure(self.project, 1000, bill_number="a", category="LABOUR")
        make_expenditure(self.project, 3000, bill_number="b", category="MATERIAL")
        self.client.login(username="staff_t", password="pass12345")
        response = self.client.get(reverse("finance:list"), {"category": "LABOUR"})
        self.assertEqual(response.context["filtered_total"], 1000)

    def test_staff_cannot_delete(self):
        item = make_expenditure(self.project, 1000)
        self.client.login(username="staff_t", password="pass12345")
        self.assertEqual(self.client.post(reverse("finance:delete", args=[item.pk])).status_code, 403)

    def test_admin_can_delete(self):
        item = make_expenditure(self.project, 1000)
        self.client.login(username="admin_t", password="pass12345")
        self.client.post(reverse("finance:delete", args=[item.pk]))
        self.assertFalse(Expenditure.objects.exists())

    def test_staff_uploads_bill_attachment(self):
        with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
            self.client.login(username="staff_t", password="pass12345")
            receipt = SimpleUploadedFile("bill.jpg", b"jpegdata", content_type="image/jpeg")
            response = self.client.post(reverse("finance:create"), {
                "project": self.project.pk, "amount": "1500", "expenditure_date": TODAY,
                "category": "MATERIAL", "vendor_name": "XYZ", "bill_number": "B-ATT",
                "bill_attachment": receipt,
            })
            self.assertRedirects(response, reverse("projects:detail", args=[self.project.pk]))
            exp = Expenditure.objects.get(bill_number="B-ATT")
            self.assertTrue(bool(exp.bill_attachment))

    def test_upload_rejects_invalid_type_and_oversize(self):
        with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
            self.client.login(username="staff_t", password="pass12345")
            base = {"project": self.project.pk, "amount": "1500", "expenditure_date": TODAY,
                    "category": "MATERIAL", "vendor_name": "XYZ"}
            bad_type = SimpleUploadedFile("malware.exe", b"MZ", content_type="application/octet-stream")
            r1 = self.client.post(reverse("finance:create"), dict(base, bill_number="B-BAD1", bill_attachment=bad_type))
            self.assertEqual(r1.status_code, 200)
            self.assertIn("bill_attachment", r1.context["form"].errors)
            too_big = SimpleUploadedFile("big.pdf", b"x" * (5 * 1024 * 1024 + 1), content_type="application/pdf")
            r2 = self.client.post(reverse("finance:create"), dict(base, bill_number="B-BAD2", bill_attachment=too_big))
            self.assertEqual(r2.status_code, 200)
            self.assertIn("bill_attachment", r2.context["form"].errors)
            self.assertFalse(Expenditure.objects.exists())

    def test_export_csv_respects_filter(self):
        make_expenditure(self.project, 1000, bill_number="B-LAB", category="LABOUR")
        make_expenditure(self.project, 2000, bill_number="B-MAT", category="MATERIAL")
        self.client.login(username="staff_t", password="pass12345")
        response = self.client.get(reverse("finance:export_csv"), {"category": "LABOUR"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")
        body = response.content.decode("utf-8")
        self.assertIn("B-LAB", body)
        self.assertNotIn("B-MAT", body)
