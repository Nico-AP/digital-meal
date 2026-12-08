from django.apps import AppConfig


class DigitalMealConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "digitalmeal.education.tool"
    verbose_name = "Digital Meal Tool"

    def ready(self):
        pass
