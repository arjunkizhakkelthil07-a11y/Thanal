"""Management command to interactively create a Thanal administrator account."""

import getpass
from django.core.management.base import BaseCommand
from accounts.models import AuditLog, User


class Command(BaseCommand):
    help = "Interactively create a Thanal administrator account"

    def handle(self, *args, **options):
        name = input("Admin full name: ").strip() or "Thanal Admin"
        email = input("Admin email: ").strip().lower()
        mobile = input("Admin mobile (optional): ").strip()
        pw = getpass.getpass("Admin password (min 8 chars): ")
        confirm = getpass.getpass("Confirm password: ")
        if pw != confirm or len(pw) < 8:
            self.stderr.write("Passwords did not match or were shorter than 8 characters.")
            return
        user = User.objects.create_superuser(email=email, password=pw, name=name, mobile=mobile or None)
        AuditLog.objects.create(actor=user, action="ADMIN_CREATED", target_type="user", target_id=str(user.id))
        self.stdout.write(self.style.SUCCESS(f"Administrator account created (user #{user.id})."))
