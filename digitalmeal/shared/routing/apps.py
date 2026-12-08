from django.apps import AppConfig


class SharedRoutingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "digitalmeal.shared.routing"
    label = "routing"
    verbose_name = "Digital Meal Routing"

    def ready(self):
        from digitalmeal.shared.routing import checks  # noqa: F401, PLC0415
