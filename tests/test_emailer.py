import pytest

from admin_app import emailer


@pytest.mark.parametrize("raw, expected", [
    ("", emailer.DEFAULT_FROM),
    ("hello@dataversezm.com", "hello@dataversezm.com"),
    ("  hello@dataversezm.com \n", "hello@dataversezm.com"),
    ("DataVerseZM <hello@dataversezm.com>", "DataVerseZM <hello@dataversezm.com>"),
    ('"DataVerseZM <hello@dataversezm.com>"', "DataVerseZM <hello@dataversezm.com>"),
    ("'DataVerseZM <hello@dataversezm.com>'", "DataVerseZM <hello@dataversezm.com>"),
    ('"DataVerseZM" <hello@dataversezm.com>', "DataVerseZM <hello@dataversezm.com>"),
    ("DataVerseZM<hello@dataversezm.com>", "DataVerseZM <hello@dataversezm.com>"),
    ("DataVerseZM hello@dataversezm.com", "DataVerseZM <hello@dataversezm.com>"),
    ("<hello@dataversezm.com>", "hello@dataversezm.com"),
    ("DataVerseZM", "DataVerseZM <hello@dataversezm.com>"),
    ("DataVerseZM <hello@>", emailer.DEFAULT_FROM),
])
def test_sender_is_cleaned(monkeypatch, raw, expected):
    monkeypatch.setenv("RESEND_FROM", raw)
    assert emailer.sender() == expected


def test_api_key_with_quotes_counts(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", ' "re_123" ')
    assert emailer.is_configured()
    monkeypatch.setenv("RESEND_API_KEY", "  ")
    assert not emailer.is_configured()
