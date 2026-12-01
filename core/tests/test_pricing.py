from django.test import TestCase

from core.pricing import build_pricing_config_payload, get_area_options, get_pricing_data, pricing_region_for_city
from core.pricing.lonavala import LONAVALA_PRICING
from core.pricing.mumbai import COMMERCIAL_AREA_KEY, MUMBAI_PRICING
from core.service_rates import compute_service_rate_info


class PricingRegionTests(TestCase):
    def test_mumbai_default_region(self):
        self.assertEqual(pricing_region_for_city('Mumbai'), 'mumbai')
        # No Pune PricingRegion yet → fall back to Mumbai rates.
        self.assertEqual(pricing_region_for_city('Pune'), 'mumbai')
        self.assertEqual(pricing_region_for_city(None), 'mumbai')

    def test_pune_uses_own_region_when_rate_card_exists(self):
        from core.models import City, PricingRegion, State

        state, _ = State.objects.get_or_create(name='Maharashtra')
        city, _ = City.objects.get_or_create(state=state, name='Pune')
        PricingRegion.objects.create(
            slug='pune', name='Pune', city=city, is_active=True, is_default=False,
        )
        self.assertEqual(pricing_region_for_city('Pune'), 'pune')

    def test_lonavala_region(self):
        self.assertEqual(pricing_region_for_city('Lonavala'), 'lonavala')
        self.assertEqual(pricing_region_for_city(' lonavala '), 'lonavala')

    def test_lonavla_typo_resolves_to_lonavala(self):
        """CRM master city is sometimes stored as Lonavla — must not fall back to Mumbai."""
        self.assertEqual(pricing_region_for_city('Lonavla'), 'lonavala')
        payload = build_pricing_config_payload('Lonavla')
        self.assertEqual(payload['region'], 'lonavala')
        self.assertEqual(
            payload['pricing']['Cockroach / Ants']['One Time Service']['4 BHK'],
            2200,
        )


class LonavalaRateCardTests(TestCase):
    def test_general_pest_2_bhk_one_time(self):
        rates = LONAVALA_PRICING['Cockroach / Ants']['One Time Service']
        self.assertEqual(rates['2 BHK'], 1500)

    def test_general_pest_villa_amc(self):
        rates = LONAVALA_PRICING['Cockroach / Ants']['AMC 3 Services']
        self.assertEqual(rates['2,001-4,000 Sq.Ft.'], 10000)

    def test_bed_bug_3_bhk(self):
        self.assertEqual(LONAVALA_PRICING['Bed Bugs']['One Time Service']['3 BHK'], 5000)

    def test_termite_5_bhk(self):
        self.assertEqual(LONAVALA_PRICING['Termite']['One Time Service']['5 BHK'], 7500)

    def test_termite_one_time_treatment_alias_matches_service(self):
        """Booking UI plan label must resolve to the same rates as One Time Service."""
        for region in (MUMBAI_PRICING, LONAVALA_PRICING):
            svc = region['Termite']
            self.assertEqual(
                svc['One Time Treatment']['1 BHK'],
                svc['One Time Service']['1 BHK'],
            )

    def test_mosquito_fogging(self):
        rates = LONAVALA_PRICING['Mosquito']['One Time Service']
        self.assertEqual(rates['5,001-10,000 Sq.Ft.'], 4000)

    def test_rodent_sqft(self):
        rates = LONAVALA_PRICING['Rodent']['One Time Service']
        self.assertEqual(rates['15,001-20,000 Sq.Ft.'], 12000)


class MumbaiRatesUnchangedTests(TestCase):
    def test_mumbai_cockroach_2_bhk(self):
        rates = get_pricing_data('Mumbai')['Cockroach / Ants']['One Time Service']
        self.assertEqual(rates['2 BHK'], 1500)

    def test_mumbai_rodent_windows(self):
        rates = get_pricing_data('Mumbai')['Rodent']['One Time Service']
        self.assertEqual(rates['Windows'], 1000)
        self.assertEqual(rates['Society Area'], 0)

    def test_mumbai_data_matches_legacy_module(self):
        self.assertEqual(get_pricing_data('Mumbai'), MUMBAI_PRICING)


class ServiceRateInfoTests(TestCase):
    def test_lonavala_rate_inquiry_breakdown(self):
        info = compute_service_rate_info(
            pest_type='Cockroach / Ants',
            service_frequency='one-time',
            premise_size='3 BHK',
            service_city='Lonavala',
        )
        self.assertEqual(info['total'], 1800)
        self.assertEqual(info['items'][0]['rate'], 1800)

    def test_mumbai_rate_unchanged(self):
        info = compute_service_rate_info(
            pest_type='Cockroach / Ants',
            service_frequency='one-time',
            premise_size='3 BHK',
            service_city='Mumbai',
        )
        self.assertEqual(info['total'], 1800)

    def test_pricing_config_payload_lonavala(self):
        payload = build_pricing_config_payload('Lonavala')
        self.assertEqual(payload['region'], 'lonavala')
        self.assertIn('6 BHK', payload['residential_locations'])
        self.assertIn('Up to 1,000 Sq.Ft.', payload['villa_locations'])

    def test_lonavala_termite_4_bhk_matches_rate_card(self):
        payload = build_pricing_config_payload('Lonavala')
        self.assertEqual(
            payload['pricing']['Termite']['One Time Service']['4 BHK'],
            6500,
        )

    def test_mumbai_termite_4_bhk_differs_from_lonavala(self):
        mumbai = build_pricing_config_payload('Mumbai')
        lonavala = build_pricing_config_payload('Lonavala')
        self.assertEqual(mumbai['pricing']['Termite']['One Time Service']['4 BHK'], 4000)
        self.assertEqual(lonavala['pricing']['Termite']['One Time Service']['4 BHK'], 6500)


class PricingMasterDbTests(TestCase):
    def test_seeded_mumbai_matches_legacy(self):
        from core.models import PricingRate, PricingRegion

        mumbai = PricingRegion.objects.get(slug='mumbai')
        rate = PricingRate.objects.get(
            region=mumbai,
            service_package='Cockroach / Ants',
            plan_type='One Time Service',
            area_key='2 BHK',
        )
        self.assertEqual(int(rate.amount), 1500)

    def test_seeded_lonavala_bed_bugs(self):
        from core.models import PricingRate, PricingRegion

        lonavala = PricingRegion.objects.get(slug='lonavala')
        rate = PricingRate.objects.get(
            region=lonavala,
            service_package='Bed Bugs',
            plan_type='One Time Service',
            area_key='3 BHK',
        )
        self.assertEqual(int(rate.amount), 5000)

    def test_db_source_in_config(self):
        payload = build_pricing_config_payload('Mumbai')
        self.assertEqual(payload.get('source'), 'database')
        self.assertEqual(
            payload['pricing']['Cockroach / Ants']['One Time Service']['2 BHK'],
            1500,
        )


class CommercialAreaOptionTests(TestCase):
    def test_mumbai_pricing_includes_commercial_area(self):
        rates = MUMBAI_PRICING['Cockroach / Ants']['One Time Service']
        self.assertIn(COMMERCIAL_AREA_KEY, rates)
        self.assertEqual(rates[COMMERCIAL_AREA_KEY], 0)

    def test_get_area_options_other_commercial_includes_commercial(self):
        options = get_area_options(
            city='Mumbai',
            commercial_type='other',
            selected_services=['Cockroach / Ants'],
        )
        # Commercial bookings must not fall back to residential BHK sizes.
        self.assertNotIn('1 BHK', options)
        # Legacy catch-all and/or 2026 hotel bands are acceptable.
        self.assertTrue(
            COMMERCIAL_AREA_KEY in options or any('Hotel' in a for a in options),
            f'expected Commercial catch-all or hotel chart areas, got {options}',
        )

    def test_get_area_options_home_excludes_commercial(self):
        options = get_area_options(
            city='Mumbai',
            commercial_type='home',
            selected_services=['Cockroach / Ants'],
        )
        self.assertNotIn(COMMERCIAL_AREA_KEY, options)

    def test_seeded_commercial_area_rate(self):
        from core.models import PricingRate, PricingRegion
        from core.pricing.seed import ensure_commercial_area_rates

        ensure_commercial_area_rates()
        mumbai = PricingRegion.objects.get(slug='mumbai')
        rate = PricingRate.objects.get(
            region=mumbai,
            service_package='Cockroach / Ants',
            plan_type='One Time Service',
            area_key=COMMERCIAL_AREA_KEY,
        )
        self.assertEqual(int(rate.amount), 0)
        self.assertEqual(rate.property_category, 'commercial')


class GstBreakdownTests(TestCase):
    def test_inclusive_18_percent(self):
        from decimal import Decimal

        from core.pricing.gst import gst_breakdown

        result = gst_breakdown(
            Decimal('1180.00'),
            gst_percent=Decimal('18.00'),
            price_includes_gst=True,
        )
        self.assertEqual(result['base_amount'], Decimal('1000.00'))
        self.assertEqual(result['gst_amount'], Decimal('180.00'))
        self.assertEqual(result['total_with_gst'], Decimal('1180.00'))

    def test_exclusive_18_percent(self):
        from decimal import Decimal

        from core.pricing.gst import gst_breakdown

        result = gst_breakdown(
            Decimal('1000.00'),
            gst_percent=Decimal('18.00'),
            price_includes_gst=False,
        )
        self.assertEqual(result['base_amount'], Decimal('1000.00'))
        self.assertEqual(result['gst_amount'], Decimal('180.00'))
        self.assertEqual(result['total_with_gst'], Decimal('1180.00'))

    def test_zero_gst(self):
        from decimal import Decimal

        from core.pricing.gst import gst_breakdown

        result = gst_breakdown(
            Decimal('500.00'),
            gst_percent=Decimal('0'),
            price_includes_gst=False,
        )
        self.assertEqual(result['base_amount'], Decimal('500.00'))
        self.assertEqual(result['gst_amount'], Decimal('0.00'))
        self.assertEqual(result['total_with_gst'], Decimal('500.00'))


class PricingRateGstApiTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import User
        from rest_framework.test import APIClient

        from core.models import PricingRate, PricingRegion

        self.admin = User.objects.create_superuser(
            username='pricing_admin',
            email='pricing@example.com',
            password='pass1234',
        )
        self.api = APIClient()
        self.api.force_authenticate(user=self.admin)
        self.mumbai = PricingRegion.objects.get(slug='mumbai')
        self.rate = PricingRate.objects.get(
            region=self.mumbai,
            service_package='Cockroach / Ants',
            plan_type='One Time Service',
            area_key='2 BHK',
        )

    def test_pricing_config_includes_rate_gst(self):
        from decimal import Decimal

        self.rate.amount = Decimal('1180.00')
        self.rate.gst_percent = Decimal('18.00')
        self.rate.price_includes_gst = True
        self.rate.save(update_fields=['amount', 'gst_percent', 'price_includes_gst', 'updated_at'])

        payload = build_pricing_config_payload('Mumbai')
        detail = payload['rate_gst']['Cockroach / Ants']['One Time Service']['2 BHK']
        self.assertEqual(detail['base_amount'], '1000.00')
        self.assertEqual(detail['gst_amount'], '180.00')
        self.assertEqual(detail['total_with_gst'], '1180.00')
        self.assertTrue(detail['price_includes_gst'])
        # Booking matrix uses customer-facing total
        self.assertEqual(
            payload['pricing']['Cockroach / Ants']['One Time Service']['2 BHK'],
            1180,
        )

    def test_update_rate_gst_writes_audit(self):
        from decimal import Decimal

        from core.models import PricingRateAuditLog

        url = f'/api/v1/pricing-rates/{self.rate.id}/'
        res = self.api.patch(
            url,
            {
                'amount': '1000.00',
                'gst_percent': '18.00',
                'price_includes_gst': False,
            },
            format='json',
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data['base_amount'], '1000.00')
        self.assertEqual(res.data['gst_amount'], '180.00')
        self.assertEqual(res.data['total_with_gst'], '1180.00')
        self.assertFalse(res.data['price_includes_gst'])

        self.rate.refresh_from_db()
        self.assertEqual(self.rate.amount, Decimal('1000.00'))
        self.assertFalse(self.rate.price_includes_gst)

        audit = PricingRateAuditLog.objects.filter(rate=self.rate).order_by('-created_at').first()
        self.assertIsNotNone(audit)
        self.assertIn('includes=', audit.change_note)
        self.assertIn('GST', audit.change_note)
