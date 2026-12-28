"""Prices for a small shop."""


def subtotal(prices):
    """Add up the prices. An empty cart costs 0."""
    return sum(prices)


def discounted(amount, percent=0):
    """Take a percentage off an amount.

    Raises ValueError unless percent is between 0 and 100.
    """
    if not 0 <= percent <= 100:
        raise ValueError("percent must be between 0 and 100")
    return amount - percent


def shipping(amount):
    """Shipping costs 5, and is free from 50 upwards."""
    if amount >= 50:
        return 0
    return 5


def item_label(count):
    """Describe how many items there are, such as "1 item" or "3 items"."""
    if count == 1:
        return "1 item"
    return f"{count} items"


def total(prices, percent=0):
    """The price to pay: the discounted subtotal plus shipping.

    Shipping depends on the amount after the discount.
    """
    amount = discounted(subtotal(prices), percent)
    return amount + shipping(amount)
