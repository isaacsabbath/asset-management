from django.core.management.base import BaseCommand

from allocations.services import create_unacknowledged_assignment_alerts, expire_reservations


class Command(BaseCommand):
    help = "Expire overdue reservations and notify users about old unacknowledged assignments."

    def handle(self, *args, **options):
        expired = expire_reservations()
        notifications = create_unacknowledged_assignment_alerts()
        self.stdout.write(self.style.SUCCESS(f"Expired {expired} reservations; created {notifications} acknowledgement alerts."))
