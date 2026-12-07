from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


def _group_indian(digits):
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts + [tail])


def _to_decimal(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


@register.filter
def inr(value, force_decimals=False):
    """₹1,23,456 (decimals only when needed, or always with 'dec')."""
    d = _to_decimal(value)
    if d is None:
        return value
    d = d.quantize(Decimal("0.01"))
    sign = "-" if d < 0 else ""
    whole, _, frac = format(abs(d), "f").partition(".")
    text = _group_indian(whole)
    if force_decimals or frac != "00":
        text += "." + frac
    return f"{sign}₹{text}"


@register.filter
def inr2(value):
    return inr(value, True)


@register.filter
def qty(value):
    """Quantity without trailing zeros: 1000.000 -> 1,000 ; 0.500 -> 0.5"""
    d = _to_decimal(value)
    if d is None:
        return value
    text = format(d.normalize(), "f")
    whole, _, frac = text.partition(".")
    neg = whole.startswith("-")
    whole = _group_indian(whole.lstrip("-"))
    return f"{'-' if neg else ''}{whole}{'.' + frac if frac else ''}"


@register.filter
def signed_qty(value):
    d = _to_decimal(value)
    if d is None:
        return value
    return ("+" if d > 0 else "") + qty(d)


@register.filter
def unitname(code):
    return {"g": "g", "kg": "kg", "ml": "ml", "l": "L", "pcs": "pcs"}.get(code, code)


@register.filter
def mul(a, b):
    try:
        return Decimal(str(a)) * Decimal(str(b))
    except (InvalidOperation, ValueError, TypeError):
        return ""


@register.filter
def pnl_class(value):
    d = _to_decimal(value)
    if d is None or d == 0:
        return "pnl-zero"
    return "pnl-profit" if d > 0 else "pnl-loss"
