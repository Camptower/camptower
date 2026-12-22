from datetime import date, datetime, time

from django import forms
from django.template import Context, Template
from django.utils import timezone


def test_dates_and_times_have_unambiguous_display_and_machine_values():
    day = date(2026, 4, 3)
    instant = timezone.make_aware(datetime.combine(day, time(18, 5)))
    template = Template('{{ day }} | {{ instant }} | {{ clock }} | {{ day|date:"Y-m-d" }}')
    output = template.render(Context({"day": day, "instant": instant, "clock": instant.time()}))
    assert output == "03.04.2026 | 03.04.2026 18:05 | 18:05 | 2026-04-03"
    assert forms.DateField().clean("03.04.2026") == forms.DateField().clean("2026-04-03") == day
