"""Seed Pricing Master from legacy rate cards — insert only, never overwrite."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from .lonavala import LONAVALA_PRICING
from .mumbai import MUMBAI_PRICING

FOGGING_AREAS = {
    'Up to 1,000 Sq.Ft.',
    '1,001-2,000 Sq.Ft.',
    '2,001-5,000 Sq.Ft.',
    '5,001-10,000 Sq.Ft.',
}

VILLA_AREAS = {
    'Up to 1,000 Sq.Ft.',
    '1,001-2,000 Sq.Ft.',
    '2,001-4,000 Sq.Ft.',
    '4,001-6,000 Sq.Ft.',
    '6,001-10,000 Sq.Ft.',
}

RODENT_AREAS = {
    'Up to 1,000 Sq.Ft.',
    '1,001-2,000 Sq.Ft.',
    '2,001-4,000 Sq.Ft.',
    '4,001-6,000 Sq.Ft.',
    '6,001-10,000 Sq.Ft.',
    '10,001-15,000 Sq.Ft.',
    '15,001-20,000 Sq.Ft.',
    'Windows',
    'Society Area',
}


def infer_property_category(service_package: str, area_key: str) -> str:
    if area_key in ('Commercial Space', 'Commercial'):
        return 'commercial'
    if area_key in ('Windows', 'Society Area'):
        return 'rodent'
    if service_package == 'Mosquito' and area_key in FOGGING_AREAS:
        return 'fogging'
    if area_key in VILLA_AREAS and service_package == 'Cockroach / Ants':
        return 'villa'
    if area_key in RODENT_AREAS and service_package == 'Rodent':
        return 'rodent'
    if 'Sq.Ft.' in area_key:
        if service_package == 'Rodent':
            return 'rodent'
        if service_package == 'Mosquito':
            return 'fogging'
        return 'villa'
    return 'residential'


def _models(
    *,
    PricingRegion: Any = None,
    PricingRate: Any = None,
    City: Any = None,
) -> tuple[Any, Any, Any]:
    """Resolve live or historical models (migrations must pass historical)."""
    if PricingRegion is None or PricingRate is None or City is None:
        from core.models import City as LiveCity
        from core.models import PricingRate as LiveRate
        from core.models import PricingRegion as LiveRegion

        PricingRegion = PricingRegion or LiveRegion
        PricingRate = PricingRate or LiveRate
        City = City or LiveCity
    return PricingRegion, PricingRate, City


def _seed_region(
    *,
    slug: str,
    name: str,
    pricing_table: dict,
    is_default: bool = False,
    city_name: str | None = None,
    PricingRegion: Any = None,
    PricingRate: Any = None,
    City: Any = None,
) -> tuple[int, int]:
    PricingRegion, PricingRate, City = _models(
        PricingRegion=PricingRegion,
        PricingRate=PricingRate,
        City=City,
    )

    city = None
    if city_name:
        city = City.objects.filter(name__iexact=city_name).first()

    region, _ = PricingRegion.objects.get_or_create(
        slug=slug,
        defaults={
            'name': name,
            'city': city,
            'is_default': is_default,
            'is_active': True,
        },
    )
    if city and region.city_id != city.id:
        region.city = city
        region.save(update_fields=['city', 'updated_at'])

    created = 0
    skipped = 0
    for service_package, plans in pricing_table.items():
        for plan_type, areas in plans.items():
            for area_key, amount in areas.items():
                _, was_created = PricingRate.objects.get_or_create(
                    region=region,
                    service_package=service_package,
                    plan_type=plan_type,
                    area_key=area_key,
                    defaults={
                        'amount': Decimal(str(amount)),
                        'property_category': infer_property_category(service_package, area_key),
                        'is_active': True,
                    },
                )
                if was_created:
                    created += 1
                else:
                    skipped += 1
    return created, skipped


# Cities that get their own Rate Master tab. Pune uses the same 2026 chart as
# Mumbai (imported separately); Lonavala keeps its own legacy card.
PRICED_REGION_SPECS: tuple[dict[str, Any], ...] = (
    {'slug': 'mumbai', 'name': 'Mumbai', 'city_name': 'Mumbai', 'is_default': True},
    {'slug': 'lonavala', 'name': 'Lonavala', 'city_name': 'Lonavala', 'is_default': False},
    {'slug': 'pune', 'name': 'Pune', 'city_name': 'Pune', 'is_default': False},
)


def ensure_pricing_region(
    *,
    slug: str,
    name: str,
    city_name: str | None = None,
    is_default: bool = False,
    PricingRegion: Any = None,
    City: Any = None,
) -> Any:
    """Create/reactivate a PricingRegion so it appears in Rate Master city tabs."""
    PricingRegion, _PricingRate, City = _models(
        PricingRegion=PricingRegion,
        City=City,
    )
    city = None
    if city_name:
        city = City.objects.filter(name__iexact=city_name).first()

    region, created = PricingRegion.objects.get_or_create(
        slug=slug,
        defaults={
            'name': name,
            'city': city,
            'is_default': is_default,
            'is_active': True,
        },
    )
    changed: list[str] = []
    if not region.is_active:
        region.is_active = True
        changed.append('is_active')
    if region.name != name:
        region.name = name
        changed.append('name')
    if is_default and not region.is_default:
        region.is_default = True
        changed.append('is_default')
    if city and region.city_id != city.id:
        region.city = city
        changed.append('city')
    if changed:
        region.save()
    region._ensure_created = created  # type: ignore[attr-defined]
    return region


def ensure_priced_regions(
    *,
    PricingRegion: Any = None,
    City: Any = None,
) -> list[Any]:
    """Ensure Mumbai, Lonavala, and Pune rate-card cities exist and are active."""
    regions = []
    for spec in PRICED_REGION_SPECS:
        regions.append(
            ensure_pricing_region(
                slug=spec['slug'],
                name=spec['name'],
                city_name=spec.get('city_name'),
                is_default=bool(spec.get('is_default')),
                PricingRegion=PricingRegion,
                City=City,
            )
        )
    return regions


def seed_pricing_master(
    *,
    PricingRegion: Any = None,
    PricingRate: Any = None,
    City: Any = None,
) -> dict[str, dict[str, int]]:
    """Import legacy Mumbai + Lonavala rates. Existing rows are never updated."""
    ensure_priced_regions(PricingRegion=PricingRegion, City=City)
    mumbai_created, mumbai_skipped = _seed_region(
        slug='mumbai',
        name='Mumbai',
        pricing_table=MUMBAI_PRICING,
        is_default=True,
        city_name='Mumbai',
        PricingRegion=PricingRegion,
        PricingRate=PricingRate,
        City=City,
    )
    lonavala_created, lonavala_skipped = _seed_region(
        slug='lonavala',
        name='Lonavala',
        pricing_table=LONAVALA_PRICING,
        city_name='Lonavala',
        PricingRegion=PricingRegion,
        PricingRate=PricingRate,
        City=City,
    )
    # Pune gets the 2026 master chart via import_rate_chart_2026 — not the
    # legacy Mumbai table — so we only ensure the empty region shell here.
    return {
        'mumbai': {'created': mumbai_created, 'skipped': mumbai_skipped},
        'lonavala': {'created': lonavala_created, 'skipped': lonavala_skipped},
        'pune': {'created': 0, 'skipped': 0},
    }


def ensure_commercial_area_rates(
    *,
    PricingRegion: Any = None,
    PricingRate: Any = None,
    City: Any = None,
) -> int:
    """Insert Commercial area rows (amount 0) for legacy hardcoded packages only.

    The 2026 chart prices commercial work under real category bands (Hotel rooms,
    Corporate Office sizes, Society Small/Medium/Large). Do not invent a
    Commercial=0 catch-all for those packages — the booking form must offer the
    chart areas instead.
    """
    from .mumbai import COMMERCIAL_AREA_KEY

    PricingRegion, PricingRate, _City = _models(
        PricingRegion=PricingRegion,
        PricingRate=PricingRate,
        City=City,
    )

    created = 0
    for slug, pricing_table in (('mumbai', MUMBAI_PRICING), ('lonavala', LONAVALA_PRICING)):
        region = PricingRegion.objects.filter(slug=slug, is_active=True).first()
        if not region:
            continue
        for service_package, plans in pricing_table.items():
            if service_package == 'Hotel / Commercial':
                continue
            for plan_type, areas in plans.items():
                amount = areas.get(COMMERCIAL_AREA_KEY)
                if amount is None:
                    continue
                _, was_created = PricingRate.objects.get_or_create(
                    region=region,
                    service_package=service_package,
                    plan_type=plan_type,
                    area_key=COMMERCIAL_AREA_KEY,
                    defaults={
                        'amount': Decimal(str(amount)),
                        'property_category': 'commercial',
                        'is_active': True,
                    },
                )
                if was_created:
                    created += 1
    return created
