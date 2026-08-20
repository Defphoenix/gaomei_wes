from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from core.models import UserRole


class Command(BaseCommand):
    help = "Create portal roles and internal test accounts without demo projects"

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            default="Demo123456!",
            help="Initial password for accounts created by this command.",
        )

    def handle(self, *args, **options):
        password = options["password"]
        for username, role, name in (
            ("admin", UserRole.Role.ADMIN, "系统管理员"),
            ("analyst", UserRole.Role.ANALYST, "生信分析员"),
            ("reviewer", UserRole.Role.REVIEWER, "报告审核员"),
            ("client", UserRole.Role.CLIENT, "演示客户"),
        ):
            user, created = User.objects.get_or_create(username=username)
            user.first_name = name
            user.is_staff = role == UserRole.Role.ADMIN
            user.is_superuser = role == UserRole.Role.ADMIN
            if created:
                user.set_password(password)
            user.save()
            UserRole.objects.update_or_create(user=user, defaults={"role": role})
        self.stdout.write(self.style.SUCCESS("Portal accounts ready; no demo projects created."))
