"""
A context processor adds variables to EVERY template automatically.
We use it to show the number of pending anomalies as a badge in the navbar.
"""

from anomalies.models import Anomaly


def pending_anomaly_count(request):
    if not request.user.is_authenticated:
        return {}
    return {"pending_anomaly_count": Anomaly.objects.filter(status=Anomaly.STATUS_PENDING).count()}
