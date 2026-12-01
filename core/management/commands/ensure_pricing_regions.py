"""Ensure Rate Master city tabs include Mumbai, Lonavala, and Pune.

Pricing Master only lists PricingRegion rows — not every Master City. Pune
exists as a City for bookings but historically had no rate card, so the CRM
city dropdown hid it and bookings fell back to Mumbai rates.

    python manage.py ensure_pricing_regions
    python manage.py ensure_pricing_regions --import-chart
"""

from django.core.management import call_command
from django.core.management.base import BaseCommand

from core.models import PricingRate, PricingRegion
from core.pricing.seed import ensure_priced_regions


class Command(BaseCommand):
    help = 'Create/reactivate Mumbai, Lonavala, and Pune Pricing Master regions.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--import-chart',
            action='store_true',
            help=(
                'After ensuring regions exist, load the 2026 rate chart into any '
                'region that still has zero active rates (safe insert for Pune).'
            ),
        )

    def handle(self, *args, **options):
        regions = ensure_priced_regions()
        for region in regions:
            active = PricingRate.objects.filter(region=region, is_active=True).count()
            created = getattr(region, '_ensure_created', False)
            flag = 'created' if created else 'ok'
            self.stdout.write(
                self.style.SUCCESS(
                    f'{region.slug}: {flag}, active_rates={active}, '
                    f'city={getattr(region.city, "name", None)!r}'
                )
            )

        if not options['import_chart']:
            return

        empty = [
            r.slug
            for r in regions
            if not PricingRate.objects.filter(region=r, is_active=True).exists()
        ]
        if not empty:
            self.stdout.write('All priced regions already have rates — chart import skipped.')
            return

        self.stdout.write(f'Importing 2026 chart into: {", ".join(empty)}')
        call_command('import_rate_chart_2026', *[arg for slug in empty for arg in ('--region', slug)])
