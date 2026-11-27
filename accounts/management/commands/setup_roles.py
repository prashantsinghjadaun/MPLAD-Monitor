"""
Creates the two user roles (Django Groups) and gives them permissions.

Run with:  python manage.py setup_roles

Administrator -> every permission in our four data apps
Staff         -> view/add/change projects, expenditure and progress;
                 view anomalies and mark them reviewed (but not resolve, delete or run detection)
"""

from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

OUR_APPS = ["projects", "finance", "anomalies"]

STAFF_PERMISSIONS = [
    "projects.view_project", "projects.add_project", "projects.change_project",
    "projects.view_progressupdate", "projects.add_progressupdate",
    "finance.view_expenditure", "finance.add_expenditure", "finance.change_expenditure",
    "anomalies.view_anomaly", "anomalies.review_anomaly",
]


class Command(BaseCommand):
    help = "Create the Administrator and Staff groups with their permissions."

    def handle(self, *args, **options):
        admin_group, _ = Group.objects.get_or_create(name="Administrator")
        staff_group, _ = Group.objects.get_or_create(name="Staff")

        # Administrator: all permissions belonging to our apps
        admin_permissions = Permission.objects.filter(content_type__app_label__in=OUR_APPS)
        admin_group.permissions.set(admin_permissions)

        # Staff: only the permissions listed above
        staff_permissions = []
        for full_name in STAFF_PERMISSIONS:
            app_label, codename = full_name.split(".")
            staff_permissions.append(
                Permission.objects.get(content_type__app_label=app_label, codename=codename)
            )
        staff_group.permissions.set(staff_permissions)

        self.stdout.write(self.style.SUCCESS(
            f"Administrator group: {admin_group.permissions.count()} permissions. "
            f"Staff group: {staff_group.permissions.count()} permissions."
        ))
