from django.contrib.auth.models import BaseUserManager


class UserManager(BaseUserManager):

    def create_user(
        self,
        email,
        username,
        department="IT",
        role="employee",
        password=None,
        **extra_fields
    ):
        if not email:
            raise ValueError("Email is required.")

        email = self.normalize_email(email).lower()
        role = extra_fields.pop("role", role)
        department = extra_fields.pop("department", department)

        user = self.model(
            email=email,
            username=username,
            department=department,
            role=role,
            **extra_fields
        )

        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()

        user.save(using=self._db)
        return user

    def create_superuser(
        self,
        email,
        username,
        password=None,
        **extra_fields
    ):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("must_change_password", False)
        extra_fields.setdefault("role", "super_admin")
        extra_fields.setdefault("department", "IT")

        return self.create_user(
            email=email,
            username=username,
            password=password,
            **extra_fields
        )
