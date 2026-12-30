from django import template
from django.utils import timezone

from billing.models import Participant
from billing.offline_shifts import eligible, logout_tag

register = template.Library()
register.simple_tag(logout_tag)


@register.filter
def offline_adult(participant: Participant) -> bool:
    return eligible(participant, timezone.localdate())
