from django.db import migrations


def seed_templates(apps, schema_editor):
    WhatsAppTemplate = apps.get_model("whatsapp_integration", "WhatsAppTemplate")
    templates = [
        {
            "name": "skillcraft_otp",
            "category": "AUTHENTICATION",
            "variables": ["otp"],
        },
        {
            "name": "skillcraft_payment",
            "category": "UTILITY",
            "variables": ["student_name", "item", "amount", "transaction_id"],
        },
        {
            "name": "skillcraft_job",
            "category": "UTILITY",
            "variables": ["student_name", "job_role", "company", "location", "url"],
        },
    ]
    for template in templates:
        WhatsAppTemplate.objects.update_or_create(
            name=template["name"],
            defaults={
                "category": template["category"],
                "language": "en",
                "variables": template["variables"],
                "approval_status": "PENDING",
                "is_active": True,
            },
        )


def remove_templates(apps, schema_editor):
    WhatsAppTemplate = apps.get_model("whatsapp_integration", "WhatsAppTemplate")
    WhatsAppTemplate.objects.filter(
        name__in=["skillcraft_otp", "skillcraft_payment", "skillcraft_job"]
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("whatsapp_integration", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_templates, remove_templates),
    ]
