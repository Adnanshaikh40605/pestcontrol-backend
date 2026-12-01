from rest_framework import serializers
from rest_framework.validators import UniqueTogetherValidator

from .models import PricingRate, PricingRateAuditLog, PricingRegion
from .pricing.gst import rate_gst_payload


class PricingRegionSerializer(serializers.ModelSerializer):
    city_name = serializers.CharField(source='city.name', read_only=True)

    class Meta:
        model = PricingRegion
        fields = [
            'id', 'slug', 'name', 'city', 'city_name', 'is_default', 'is_active',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class PricingRateSerializer(serializers.ModelSerializer):
    region_name = serializers.CharField(source='region.name', read_only=True)
    region_slug = serializers.CharField(source='region.slug', read_only=True)
    updated_by_name = serializers.SerializerMethodField()
    base_amount = serializers.SerializerMethodField()
    gst_amount = serializers.SerializerMethodField()
    total_with_gst = serializers.SerializerMethodField()

    class Meta:
        model = PricingRate
        fields = [
            'id', 'region', 'region_name', 'region_slug',
            'service_package', 'plan_type', 'area_key', 'property_category',
            'amount', 'floor_amount', 'billing_basis',
            'gst_percent', 'price_includes_gst',
            'base_amount', 'gst_amount', 'total_with_gst',
            'is_active', 'notes',
            'updated_by', 'updated_by_name',
            'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'created_at', 'updated_at', 'updated_by', 'updated_by_name',
            'base_amount', 'gst_amount', 'total_with_gst',
        ]
        validators = [
            UniqueTogetherValidator(
                queryset=PricingRate.objects.all(),
                fields=('region', 'service_package', 'plan_type', 'area_key'),
                message=(
                    'A rate already exists for this city + service + plan + area. '
                    'Open it from the list and Edit, or change the area/service.'
                ),
            ),
        ]

    def _breakdown(self, obj):
        return rate_gst_payload(obj)

    def get_updated_by_name(self, obj):
        if obj.updated_by:
            return obj.updated_by.get_full_name() or obj.updated_by.username
        return None

    def get_base_amount(self, obj):
        return self._breakdown(obj)['base_amount']

    def get_gst_amount(self, obj):
        return self._breakdown(obj)['gst_amount']

    def get_total_with_gst(self, obj):
        return self._breakdown(obj)['total_with_gst']

    def validate_amount(self, value):
        if value < 0:
            raise serializers.ValidationError('Amount cannot be negative.')
        return value

    def validate_gst_percent(self, value):
        if value is None:
            return value
        if value < 0 or value > 100:
            raise serializers.ValidationError('GST percent must be between 0 and 100.')
        return value

    def validate_floor_amount(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError('Floor amount cannot be negative.')
        return value

    def validate(self, attrs):
        """A floor above the rate is nonsense: the quoted price would start below
        the lowest price we are willing to accept."""
        amount = attrs.get('amount', getattr(self.instance, 'amount', None))
        floor = attrs.get('floor_amount', getattr(self.instance, 'floor_amount', None))
        if amount is not None and floor is not None and floor > amount:
            raise serializers.ValidationError({
                'floor_amount': (
                    f'Internal floor ({floor}) is above the rate ({amount}). '
                    f'Lower the floor as well if this rate is meant to drop.'
                ),
            })
        return attrs


class PricingRateAuditLogSerializer(serializers.ModelSerializer):
    changed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = PricingRateAuditLog
        fields = [
            'id', 'rate', 'region_slug', 'service_package', 'plan_type', 'area_key',
            'property_category', 'old_amount', 'new_amount', 'action',
            'changed_by', 'changed_by_name', 'change_note', 'created_at',
        ]
        read_only_fields = fields

    def get_changed_by_name(self, obj):
        if obj.changed_by:
            return obj.changed_by.get_full_name() or obj.changed_by.username
        return None
