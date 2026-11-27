"""
Management command to run the anomaly detection engine from CLI / cron.

Usage:
    python manage.py run_detection
    python manage.py run_detection --no-notify
"""

from django.core.management.base import BaseCommand

from anomalies import detection


class Command(BaseCommand):
    help = "Run all anomaly detection rules and print a summary."

    def add_arguments(self, parser):
        parser.add_argument(
            "--no-notify",
            action="store_true",
            help="Skip sending email alerts to Administrators for new HIGH severity anomalies.",
        )

    def handle(self, *args, **options):
        summary = detection.run_all_rules(notify=not options["no_notify"])
        for rule_name, count in summary["results"]:
            self.stdout.write(f"  {rule_name}: {count} new")
        self.stdout.write(
            self.style.SUCCESS(
                f"Detection complete: {summary['total']} new anomaly(ies) created "
                f"({summary['high_alerts']} high severity)."
            )
        )
