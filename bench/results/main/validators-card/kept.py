"""Tests for src.validators.card."""
from validators.card import card_number

# external
import pytest

# local
from src.validators.card import (
    amex,
    card_number,
    diners,
    discover,
    jcb,
    mastercard,
    mir,
    unionpay,
    visa,
)
from src.validators.utils import ValidationError


@pytest.mark.parametrize(
    "value",
    ["4242424242424242", "79927398713", "378282246310005"],
)
def test_card_number_accepts_luhn_valid_numbers(value: str):
    """Luhn-valid numbers of odd and even length are accepted."""
    assert card_number(value) is True


@pytest.mark.parametrize(
    "value",
    ["4242424242424241", "79927398710", "4224424242424242"],
)
def test_card_number_rejects_bad_checksum(value: str):
    """Numbers failing the Luhn checksum are rejected."""
    assert isinstance(card_number(value), ValidationError)


@pytest.mark.parametrize(
    "value",
    ["", "abcd", "4242 4242 4242 4242", "4242-4242-4242-4242", "-4242424242424242"],
)
def test_card_number_rejects_empty_and_non_digit_strings(value: str):
    """Strings that are not card numbers give a ValidationError, not an exception."""
    assert isinstance(card_number(value), ValidationError)


@pytest.mark.parametrize(
    "func, value",
    [
        (visa, "4242424242424242"),
        (mastercard, "5555555555554444"),
        (mastercard, "5100000000000008"),
        (mastercard, "5500000000000004"),
        (mastercard, "2221000000000009"),
        (mastercard, "2720000000000005"),
        (amex, "378282246310005"),
        (amex, "371449635398431"),
        (unionpay, "6200000000000005"),
        (diners, "3056930009020004"),
        (diners, "30569309025904"),
        (diners, "38520000023237"),
        (jcb, "3566002020360505"),
        (discover, "6011111111111117"),
        (discover, "6500000000000002"),
        (mir, "2200123456789019"),
        (mir, "2204000000000000"),
    ],
)
def test_network_validators_accept_own_numbers(func, value: str):
    """Each network validator accepts numbers belonging to its network."""
    assert func(value) is True


@pytest.mark.parametrize(
    "func, value, valid_value",
    [
        (visa, "2223003122003222", "4242424242424242"),
        (mastercard, "4242424242424242", "5555555555554444"),
        (mastercard, "5000000000000009", "5555555555554444"),
        (mastercard, "5600000000000003", "5555555555554444"),
        (mastercard, "2220000000000000", "5555555555554444"),
        (mastercard, "2721000000000004", "5555555555554444"),
        (amex, "4242424242424242", "378282246310005"),
        (unionpay, "4242424242424242", "6200000000000005"),
        (diners, "4242424242424242", "3056930009020004"),
        (jcb, "4242424242424242", "3566002020360505"),
        (discover, "4242424242424242", "6011111111111117"),
        (mir, "4242424242424242", "2200123456789019"),
        (mir, "2199000000000007", "2200123456789019"),
        (mir, "2205000000000009", "2200123456789019"),
    ],
)
def test_network_validators_reject_other_prefixes(func, value: str, valid_value: str):
    """Luhn-valid numbers outside a network's prefixes are rejected."""
    assert func(valid_value) is True
    assert card_number(value) is True
    assert isinstance(func(value), ValidationError)


@pytest.mark.parametrize(
    "func, value",
    [
        (visa, "4242424242424241"),
        (mastercard, "5555555555554443"),
        (amex, "378282246310006"),
        (unionpay, "6200000000000006"),
        (diners, "3056930009020005"),
        (jcb, "3566002020360506"),
        (discover, "6011111111111118"),
        (mir, "2200123456789010"),
    ],
)
def test_network_validators_reject_bad_checksum(func, value: str):
    """A correct prefix and length do not make up for a failed checksum."""
    assert isinstance(func(value), ValidationError)


@pytest.mark.parametrize(
    "func, value",
    [
        (visa, "400000000000006"),
        (mastercard, "510000000000003"),
        (amex, "3400000000000000"),
        (unionpay, "620000000000003"),
        (diners, "360000000000004"),
        (jcb, "350000000000006"),
        (discover, "601100000000004"),
        (mir, "220000000000004"),
    ],
)
def test_network_validators_reject_wrong_length(func, value: str):
    """Luhn-valid numbers with a length the network does not issue are rejected."""
    assert isinstance(func(value), ValidationError)


@pytest.mark.parametrize(
    "func, valid_value",
    [
        (card_number, "4242424242424242"),
        (visa, "4242424242424242"),
        (mastercard, "5555555555554444"),
        (amex, "378282246310005"),
        (unionpay, "6200000000000005"),
        (diners, "3056930009020004"),
        (jcb, "3566002020360505"),
        (discover, "6011111111111117"),
        (mir, "2200123456789019"),
    ],
)
def test_network_validators_reject_empty_string(func, valid_value: str):
    """An empty string is not a valid card number for any network."""
    assert func(valid_value) is True
    assert isinstance(func(""), ValidationError)
