"""Shared helpers used by the test files of every app."""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.utils import timezone

from finance.models import Expenditure
from projects.models import Project

TODAY = timezone.localdate()


def make_project(**overrides):
    """Create a healthy project; pass keyword arguments to change any field."""
    data = {
        "name": "Test Road", "description": "A test road", "location": "Ward 1",
        "district": "Jalandhar", "state": "Punjab", "implementing_agency": "PWD",
        "allocated_budget": Decimal("100000.00"),
        "start_date": TODAY - timedelta(days=100),
        "expected_completion_date": TODAY + timedelta(days=100),
        "status": Project.STATUS_ONGOING, "progress_percentage": 50,
    }
    data.update(overrides)
    return Project.objects.create(**data)


def make_expenditure(project, amount, days_ago=10, **overrides):
    data = {
        "project": project, "amount": Decimal(str(amount)),
        "expenditure_date": TODAY - timedelta(days=days_ago),
        "category": "MATERIAL", "vendor_name": "ABC Traders", "bill_number": f"B-{amount}-{days_ago}",
    }
    data.update(overrides)
    return Expenditure.objects.create(**data)


def make_users():
    """Create the two roles and one user for each. Returns (admin_user, staff_user)."""
    from io import StringIO
    call_command("setup_roles", stdout=StringIO())   # StringIO hides the command output
    admin_user = User.objects.create_user("admin_t", password="pass12345")
    admin_user.groups.add(Group.objects.get(name="Administrator"))
    staff_user = User.objects.create_user("staff_t", password="pass12345")
    staff_user.groups.add(Group.objects.get(name="Staff"))
    return admin_user, staff_user
