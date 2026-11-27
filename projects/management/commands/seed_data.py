"""
Loads realistic demonstration data.

Run with:
    python manage.py seed_data            (first time)
    python manage.py seed_data --reset    (delete all project data and load it again)
    python manage.py seed_data --no-detect  (load data but don't run the anomaly engine)

What it creates:
  * The Administrator and Staff groups (by calling setup_roles)
  * Two demo users:   admin / Admin@123   and   staff / Staff@123
  * 20 projects across 7 states, with expenditure records and progress history
  * A few DELIBERATE problems so every anomaly rule has something to detect

All dates are calculated relative to TODAY, so the demo data always looks current.
ALL DATA IS FICTIONAL and created for an academic demonstration.
"""

import random
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from anomalies.detection import run_all_rules
from anomalies.models import Anomaly
from finance.models import Expenditure
from projects.models import ProgressUpdate, Project

LAKH = Decimal("100000")

VENDORS = {
    "Punjab": ["Sandhu Construction Co.", "Doaba Builders", "Gill Cement Traders", "Bhatia Electricals"],
    "Uttar Pradesh": ["Kashi Infra Works", "Awadh Builders", "Ganga Steel Suppliers", "Shree Ram Electricals"],
    "Rajasthan": ["Marudhar Constructions", "Aravali Stone Works", "Jaipur Pipe House"],
    "Maharashtra": ["Sahyadri Infra", "Deccan Builders", "Godavari Traders", "Pune Solar Systems"],
    "Kerala": ["Malabar Constructions", "Periyar Engineering Works", "Thrissur Hardware Mart"],
    "Bihar": ["Magadh Builders", "Bodh Gaya Traders", "Phalgu Engineering"],
    "Odisha": ["Kalinga Constructions", "Mahanadi Infra", "Cuttack Electrical Stores"],
}
CATEGORIES = ["MATERIAL", "LABOUR", "MATERIAL", "EQUIPMENT", "LABOUR", "ADMINISTRATIVE"]

# Each row: name, description, location, district, state, agency, budget (lakh),
#           started N days ago, planned duration (days), status, progress %, budget spent %, number of bills
PROJECTS = [
    # ---------- Normal, healthy projects ----------
    ("Construction of CC Road from Gandhi Chowk to Railway Station",
     "Cement concrete road of 1.2 km with side drains to replace the damaged bituminous road.",
     "Ward 14, Model Town", "Jalandhar", "Punjab", "Public Works Department (B&R)",
     38, 210, 300, "ONGOING", 65, 60, 6),
    ("Solar Street Lights in Village Khanpur",
     "Installation of 60 solar LED street lights along the main village roads and the school approach road.",
     "Village Khanpur", "Ludhiana", "Punjab", "Punjab Energy Development Agency",
     12, 150, 180, "ONGOING", 80, 74, 4),
    ("Additional Classrooms at Government Senior Secondary School",
     "Construction of four additional classrooms with ramps and toilets at GSSS Sultanpur.",
     "Sultanpur Lodhi", "Kapurthala", "Punjab", "Education Department, Punjab",
     45, 400, 330, "COMPLETED", 100, 97, 7),
    ("Drinking Water Borewell with Overhead Tank",
     "Deep borewell with a 50,000-litre overhead tank and pipeline to 3 hamlets.",
     "Gram Panchayat Chiraigaon", "Varanasi", "Uttar Pradesh", "Rural Water Supply Department",
     22, 120, 240, "ONGOING", 45, 40, 4),
    ("Public Library and Reading Room",
     "Single-storey public library with a reading hall for 80 students and digital section.",
     "Aliganj", "Lucknow", "Uttar Pradesh", "Lucknow Development Authority",
     30, 60, 360, "ONGOING", 20, 15, 3),
    ("Anganwadi Centre Building",
     "New Anganwadi building with kitchen, store and child-friendly toilet.",
     "Village Bassi", "Jaipur", "Rajasthan", "Panchayati Raj Department",
     9, 300, 200, "COMPLETED", 100, 98, 4),
    ("Bus Shelters on Ajmer–Pushkar Road",
     "Six all-weather bus shelters with seating and solar lighting.",
     "Ajmer–Pushkar Road", "Ajmer", "Rajasthan", "Public Works Department, Rajasthan",
     14, 90, 150, "ONGOING", 70, 66, 3),
    ("Smart Classroom Equipment for Zilla Parishad Schools",
     "Interactive panels, projectors and UPS for 12 Zilla Parishad schools.",
     "Haveli Taluka", "Pune", "Maharashtra", "Zilla Parishad, Pune",
     18, 45, 120, "ONGOING", 50, 48, 3),
    ("Community Health Centre Ambulance",
     "Purchase of one fully-equipped Basic Life Support ambulance for CHC Thrissur.",
     "CHC Chalakudy", "Thrissur", "Kerala", "Health and Family Welfare Department",
     28, 200, 120, "COMPLETED", 100, 100, 2),
    ("Stormwater Drain in Ward 9",
     "Covered RCC stormwater drain of 850 m to prevent waterlogging during monsoon.",
     "Ward 9, Nashik Road", "Nashik", "Maharashtra", "Nashik Municipal Corporation",
     26, 100, 270, "ONGOING", 35, 32, 4),
    ("Multipurpose Community Hall",
     "Hall for social functions, gram sabha meetings and skill training.",
     "Village Bodh Gaya", "Gaya", "Bihar", "District Rural Development Agency",
     35, -20, 300, "NOT_STARTED", 0, 0, 0),
    ("Footbridge over Kathajodi Canal",
     "Steel pedestrian footbridge of 40 m span connecting two residential areas.",
     "Chauliaganj", "Cuttack", "Odisha", "Cuttack Municipal Corporation",
     32, 160, 360, "ONGOING", 42, 38, 4),

    # ---------- Projects with deliberate problems (for anomaly detection) ----------
    # Budget overrun: 113% spent
    ("Community Hall at Ward 7",
     "Two-storey community hall with kitchen, toilets and parking.",
     "Ward 7, Phagwara", "Kapurthala", "Punjab", "Municipal Council, Phagwara",
     25, 330, 420, "ONGOING", 95, 113, 6),
    # Overdue by ~20 days (Low)
    ("Open Gym and Park Development",
     "Outdoor gym equipment, walking track and landscaping in the public park.",
     "Sector 3, Gomti Nagar", "Lucknow", "Uttar Pradesh", "Lucknow Nagar Nigam",
     15, 200, 180, "ONGOING", 85, 80, 4),
    # Overdue by ~60 days (Medium)
    ("Rural Link Road to Village Kishangarh",
     "Construction of 2.4 km PMGSY-standard link road with culverts.",
     "Village Kishangarh", "Ajmer", "Rajasthan", "Public Works Department, Rajasthan",
     48, 420, 360, "ONGOING", 70, 68, 6),
    # Overdue by ~150 days (High) and work has stalled
    ("Primary Health Sub-Centre Building",
     "Sub-centre with labour room, examination room and staff quarters.",
     "Village Manpur", "Gaya", "Bihar", "Health Department, Bihar",
     40, 560, 410, "ON_HOLD", 30, 34, 4),
    # Suspicious utilization: 82% spent, 25% progress (High)
    ("Indoor Sports Complex",
     "Indoor badminton and table-tennis facility with changing rooms.",
     "Kalyani Nagar", "Pune", "Maharashtra", "Pune Municipal Corporation",
     50, 180, 450, "ONGOING", 25, 82, 5),
    # Suspicious utilization: 70% spent, 35% progress (Medium)
    ("Water Purification Plant (RO) for Coastal Villages",
     "Community RO plant of 2,000 litres/hour with distribution kiosks.",
     "Kodungallur", "Thrissur", "Kerala", "Kerala Water Authority",
     24, 130, 300, "ONGOING", 35, 70, 4),
    # Inconsistent: marked Completed but progress 85% and no completion date
    ("Crematorium Shed and Approach Path",
     "Covered crematorium shed with wood store and paved approach path.",
     "Village Athgarh", "Cuttack", "Odisha", "Block Development Office, Athgarh",
     11, 260, 180, "COMPLETED", 85, 88, 3),
    # Inconsistent: progress 100% but still marked Ongoing
    ("High-Mast Lights at Bus Stand",
     "Four 16-metre high-mast lighting towers at the city bus stand.",
     "Bus Stand, Phagwara", "Kapurthala", "Punjab", "Municipal Council, Phagwara",
     8, 150, 160, "ONGOING", 100, 96, 2),
]


class Command(BaseCommand):
    help = "Load realistic sample data for demonstrating the MPLAD monitoring system."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing project data first.")
        parser.add_argument("--force", action="store_true",
                            help="Allow seeding when DEBUG is off (creates demo users with known passwords!).")
        parser.add_argument("--no-detect", action="store_true", help="Do not run anomaly detection.")

    @transaction.atomic   # if anything fails, nothing is saved
    def handle(self, *args, **options):
        if not settings.DEBUG and not options["force"]:
            raise CommandError(
                "Refusing to seed demo data while DEBUG is off: it creates users with publicly known "
                "passwords (Admin@123 / Staff@123). Pass --force only if you really mean it."
            )
        if Project.objects.exists() and not options["reset"]:
            self.stdout.write(self.style.WARNING(
                "Sample data already exists. Use 'python manage.py seed_data --reset' to reload it."
            ))
            return
        if options["reset"]:
            Project.objects.all().delete()   # CASCADE removes expenditures, progress and anomalies
            self.stdout.write("Existing project data deleted.")

        self.rng = random.Random(42)   # fixed seed = same data every time
        self.today = timezone.localdate()
        self.bill_counter = 1000

        call_command("setup_roles")
        admin_user, staff_user = self.create_users()

        for row in PROJECTS:
            self.create_project(row, admin_user, staff_user)

        self.add_deliberate_problems(staff_user)

        self.stdout.write(self.style.SUCCESS(
            f"Created {Project.objects.count()} projects, {Expenditure.objects.count()} expenditure "
            f"records and {ProgressUpdate.objects.count()} progress updates."
        ))

        if not options["no_detect"]:
            summary = run_all_rules()
            self.mark_sample_reviews(admin_user, staff_user)
            self.stdout.write(self.style.SUCCESS(f"Anomaly detection found {summary['total']} potential anomalies."))

        self.stdout.write(self.style.SUCCESS("Demo logins ->  admin / Admin@123   and   staff / Staff@123"))

    # ------------------------------------------------------------------
    def create_users(self):
        admin_user, created = User.objects.get_or_create(
            username="admin",
            defaults={"first_name": "Anjali", "last_name": "Mehra", "email": "admin@example.com",
                      "is_staff": True, "is_superuser": True},
        )
        if created:
            admin_user.set_password("Admin@123")   # set_password() stores a secure hash
            admin_user.save()
        admin_user.groups.add(Group.objects.get(name="Administrator"))

        staff_user, created = User.objects.get_or_create(
            username="staff",
            defaults={"first_name": "Vikram", "last_name": "Singh", "email": "staff@example.com"},
        )
        if created:
            staff_user.set_password("Staff@123")
            staff_user.save()
        staff_user.groups.add(Group.objects.get(name="Staff"))
        return admin_user, staff_user

    def next_bill(self):
        self.bill_counter += 1
        return f"INV/{self.today.year}/{self.bill_counter}"

    def create_project(self, row, admin_user, staff_user):
        (name, description, location, district, state, agency,
         budget_lakh, started_ago, duration, status, progress, spent_percent, bill_count) = row

        start = self.today - timedelta(days=started_ago)
        expected = start + timedelta(days=duration)
        budget = Decimal(budget_lakh) * LAKH

        actual = None
        if status == "COMPLETED" and progress == 100:
            actual = min(expected - timedelta(days=self.rng.randint(0, 20)), self.today - timedelta(days=5))

        project = Project.objects.create(
            name=name, description=description, location=location, district=district, state=state,
            implementing_agency=agency, allocated_budget=budget, start_date=start,
            expected_completion_date=expected, actual_completion_date=actual,
            status=status, progress_percentage=progress, created_by=admin_user,
        )

        # ----- Expenditure: split the total spending into several bills -----
        last_day = min(self.today, actual or self.today)
        days_available = max((last_day - start).days, 1)
        total_to_spend = (budget * Decimal(spent_percent) / 100).quantize(Decimal("1"))
        weights = [self.rng.uniform(0.6, 1.4) for _ in range(bill_count)]
        spent_so_far = Decimal("0")

        for i in range(bill_count):
            if i == bill_count - 1:
                amount = total_to_spend - spent_so_far   # last bill makes the total exact
            else:
                amount = (total_to_spend * Decimal(weights[i] / sum(weights))).quantize(Decimal("100"))
            spent_so_far += amount
            spent_on = start + timedelta(days=int(days_available * (i + 1) / (bill_count + 1)))
            Expenditure.objects.create(
                project=project, amount=amount, expenditure_date=spent_on,
                category=CATEGORIES[i % len(CATEGORIES)],
                vendor_name=self.rng.choice(VENDORS[state]),
                bill_number=self.next_bill(),
                description=f"Running bill {i + 1} for work completed",
                recorded_by=staff_user,
            )

        # ----- Progress history: a few steps up to the current progress -----
        if progress > 0:
            steps = [round(progress * fraction) for fraction in (0.3, 0.65, 1.0)]
            for i, value in enumerate(steps):
                ProgressUpdate.objects.create(
                    project=project, progress_percentage=value,
                    update_date=start + timedelta(days=int(days_available * (i + 1) / 3.2)),
                    remarks=["Foundation and site preparation completed.",
                             "Main structure work in progress.",
                             "Latest site inspection by the Junior Engineer."][i],
                    updated_by=staff_user,
                )
        return project

    def add_deliberate_problems(self, staff_user):
        """Extra records that break the rules on purpose, so each rule can be demonstrated."""
        road = Project.objects.get(name__startswith="Construction of CC Road")
        first_bill = road.expenditures.order_by("id").first()

        # Rule 2a: the same bill number entered twice (different date)
        Expenditure.objects.create(
            project=road, amount=first_bill.amount, expenditure_date=first_bill.expenditure_date + timedelta(days=12),
            category=first_bill.category, vendor_name=first_bill.vendor_name, bill_number=first_bill.bill_number,
            description="Running bill 1 (entered again)", recorded_by=staff_user,
        )

        # Rule 2b: same amount, same date, same vendor, but a different bill number
        drain = Project.objects.get(name__startswith="Stormwater Drain")
        bill = drain.expenditures.order_by("id")[1]
        Expenditure.objects.create(
            project=drain, amount=bill.amount, expenditure_date=bill.expenditure_date,
            category=bill.category, vendor_name=bill.vendor_name, bill_number=self.next_bill(),
            description="Payment for drain cover slabs", recorded_by=staff_user,
        )

        # Rule 4: invalid expenditure records (created directly, so form validation is bypassed,
        # just like old imported data would be)
        library = Project.objects.get(name__startswith="Public Library")
        Expenditure.objects.create(
            project=library, amount=Decimal("-45000.00"), expenditure_date=self.today - timedelta(days=10),
            category="ADMINISTRATIVE", vendor_name="Awadh Builders", bill_number=self.next_bill(),
            description="Reversal entry without reference", recorded_by=staff_user,
        )
        bus = Project.objects.get(name__startswith="Bus Shelters")
        Expenditure.objects.create(
            project=bus, amount=Decimal("68000.00"), expenditure_date=self.today + timedelta(days=15),
            category="MATERIAL", vendor_name="Aravali Stone Works", bill_number=self.next_bill(),
            description="Granite seating slabs", recorded_by=staff_user,
        )
        gym = Project.objects.get(name__startswith="Open Gym")
        Expenditure.objects.create(
            project=gym, amount=Decimal("35000.00"), expenditure_date=gym.start_date - timedelta(days=25),
            category="EQUIPMENT", vendor_name="Shree Ram Electricals", bill_number=self.next_bill(),
            description="Advance for equipment", recorded_by=staff_user,
        )

        # Rule 5: status Not Started, but money has already been spent
        hall = Project.objects.get(name="Multipurpose Community Hall")
        hall.start_date = self.today - timedelta(days=20)
        hall.save()
        Expenditure.objects.create(
            project=hall, amount=Decimal("275000.00"), expenditure_date=self.today - timedelta(days=8),
            category="MATERIAL", vendor_name="Magadh Builders", bill_number=self.next_bill(),
            description="Bricks and cement supplied to site", recorded_by=staff_user,
        )

    def mark_sample_reviews(self, admin_user, staff_user):
        """Show the review workflow: one anomaly Reviewed, one Resolved."""
        now = timezone.now()

        overdue_gym = Anomaly.objects.filter(
            anomaly_type=Anomaly.TYPE_OVERDUE, project__name__startswith="Open Gym").first()
        if overdue_gym:
            overdue_gym.status = Anomaly.STATUS_REVIEWED
            overdue_gym.reviewed_by = staff_user
            overdue_gym.reviewed_at = now
            overdue_gym.review_remarks = ("Site visited. Contractor reports delay in delivery of gym equipment. "
                                          "Revised completion date requested from the agency.")
            overdue_gym.save()

        future_bill = Anomaly.objects.filter(
            anomaly_type=Anomaly.TYPE_INVALID_EXPENDITURE, project__name__startswith="Bus Shelters").first()
        if future_bill:
            # The data entry mistake is corrected, then the anomaly is resolved
            record = future_bill.expenditure
            record.expenditure_date = self.today - timedelta(days=5)
            record.save()
            future_bill.status = Anomaly.STATUS_RESOLVED
            future_bill.reviewed_by = admin_user
            future_bill.reviewed_at = now
            future_bill.review_remarks = ("Verified with the original bill. The date was typed wrongly "
                                          "and has been corrected.")
            future_bill.save()
