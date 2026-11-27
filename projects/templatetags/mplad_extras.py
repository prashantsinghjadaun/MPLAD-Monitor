"""
Custom template filters.

Usage in a template:
    {% load mplad_extras %}
    {{ project.allocated_budget|inr }}       ->  ₹12,50,000
"""

from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def inr(value):
    """Format a number in the Indian style: ₹12,34,567 (lakh/crore grouping)."""
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return value

    sign = "-" if amount < 0 else ""
    digits = str(int(abs(amount).quantize(Decimal("1"))))

    if len(digits) > 3:
        last_three = digits[-3:]
        rest = digits[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        digits = ",".join(groups) + "," + last_three

    return f"{sign}₹{digits}"


@register.filter
def lakh(value):
    """Short form for large numbers: 1250000 -> ₹12.5 L, 25000000 -> ₹2.5 Cr."""
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return value
    if abs(amount) >= 10000000:
        return f"₹{amount / 10000000:.2f} Cr"
    return f"₹{amount / 100000:.2f} L"


@register.filter
def clamp_percent(value):
    """Keep a percentage between 0 and 100 so Bootstrap progress bars don't overflow."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0
    return max(0, min(100, number))
