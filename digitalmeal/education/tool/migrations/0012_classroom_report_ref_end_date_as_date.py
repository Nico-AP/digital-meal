from datetime import UTC, datetime, time

from django.db import migrations, models


def copy_end_datetime_to_date(apps, schema_editor):
    """Stores the end of the reference interval as a date.

    The old end datetimes were computed from the first donation's submission
    time in UTC, so their UTC date is the last day of the reference month.

    For a first donation in January, the old code set the end to 31 December of
    the same year instead of the previous one. Every December end date comes from
    that bug, so it is moved back by one year.
    """
    Classroom = apps.get_model("tool", "Classroom")
    for classroom in Classroom.objects.exclude(report_ref_end_date=None):
        end_date = classroom.report_ref_end_date.astimezone(UTC).date()
        if end_date.month == 12:
            end_date = end_date.replace(year=end_date.year - 1)
        classroom.report_ref_end_day = end_date
        classroom.save(update_fields=["report_ref_end_day"])


def copy_end_date_to_datetime(apps, schema_editor):
    Classroom = apps.get_model("tool", "Classroom")
    for classroom in Classroom.objects.exclude(report_ref_end_day=None):
        classroom.report_ref_end_date = datetime.combine(
            classroom.report_ref_end_day, time.min, tzinfo=UTC
        )
        classroom.save(update_fields=["report_ref_end_date"])


class Migration(migrations.Migration):
    dependencies = [
        ("tool", "0011_classroom_is_test_participation_class"),
    ]

    operations = [
        migrations.AddField(
            model_name="classroom",
            name="report_ref_end_day",
            field=models.DateField(null=True, default=None),
        ),
        migrations.RunPython(copy_end_datetime_to_date, copy_end_date_to_datetime),
        migrations.RemoveField(
            model_name="classroom",
            name="report_ref_end_date",
        ),
        migrations.RenameField(
            model_name="classroom",
            old_name="report_ref_end_day",
            new_name="report_ref_end_date",
        ),
    ]
