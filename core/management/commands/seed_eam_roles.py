from django.core.management.base import BaseCommand

from Users.services import seed_system_roles


class Command(BaseCommand):
    help = "Idempotently seed the standard EAM roles."

    def handle(self, *args, **options):
        roles = seed_system_roles()
        self.stdout.write(self.style.SUCCESS(f"Ensured {len(roles)} standard EAM roles exist."))
