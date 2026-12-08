from django.contrib import admin

from digitalmeal.my_dm.profiles.models import MDMProfile


@admin.register(MDMProfile)
class MDMProfileAdmin(admin.ModelAdmin):
    list_display = ["public_id"]
