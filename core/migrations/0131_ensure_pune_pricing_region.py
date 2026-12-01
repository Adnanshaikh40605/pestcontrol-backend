"""Ensure Pune appears in Pricing Master city tabs.

Rate Master only lists PricingRegion rows. Mumbai + Lonavala were seeded; Pune
existed as a booking City but had no rate card, so the CRM city dropdown hid it
and bookings fell back to Mumbai. Create/reactivate the Pune region and copy
active Mumbai rates when Pune is empty (same 2026 chart amounts — no inventions).
"""

from django.db import migrations


def ensure_pune_rate_card(apps, schema_editor):
    PricingRegion = apps.get_model('core', 'PricingRegion')
    PricingRate = apps.get_model('core', 'PricingRate')
    City = apps.get_model('core', 'City')

    specs = (
        ('mumbai', 'Mumbai', True),
        ('lonavala', 'Lonavala', False),
        ('pune', 'Pune', False),
    )
    regions = {}
    for slug, name, is_default in specs:
        city = City.objects.filter(name__iexact=name).first()
        region, _ = PricingRegion.objects.get_or_create(
            slug=slug,
            defaults={
                'name': name,
                'city': city,
                'is_default': is_default,
                'is_active': True,
            },
        )
        changed = False
        if not region.is_active:
            region.is_active = True
            changed = True
        if region.name != name:
            region.name = name
            changed = True
        if city and region.city_id != city.id:
            region.city = city
            changed = True
        if is_default and not region.is_default:
            region.is_default = True
            changed = True
        if changed:
            region.save()
        regions[slug] = region

    pune = regions['pune']
    if PricingRate.objects.filter(region=pune, is_active=True).exists():
        return

    mumbai = regions['mumbai']
    mumbai_rates = PricingRate.objects.filter(region=mumbai, is_active=True)
    bulk = []
    for rate in mumbai_rates.iterator():
        bulk.append(
            PricingRate(
                region=pune,
                service_package=rate.service_package,
                plan_type=rate.plan_type,
                area_key=rate.area_key,
                property_category=rate.property_category,
                amount=rate.amount,
                floor_amount=rate.floor_amount,
                billing_basis=rate.billing_basis,
                gst_percent=rate.gst_percent,
                price_includes_gst=rate.price_includes_gst,
                is_active=True,
                notes=(rate.notes or '') or 'Copied from Mumbai for Pune rate card',
            )
        )
        if len(bulk) >= 200:
            PricingRate.objects.bulk_create(bulk, ignore_conflicts=True)
            bulk = []
    if bulk:
        PricingRate.objects.bulk_create(bulk, ignore_conflicts=True)


def noop_reverse(apps, schema_editor):
    # Keep Pune rates if someone rolls back — deleting production prices is unsafe.
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('core', '0130_inquiry_inspection_requested_status'),
    ]

    operations = [
        migrations.RunPython(ensure_pune_rate_card, noop_reverse),
    ]
