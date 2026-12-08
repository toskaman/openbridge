"""Shared browser launch for the English-copy e2e smokes.

The app follows `navigator.language`, so a French developer machine renders the
French UI even though these scripts assert English labels. Pin the locale on
every context this wrapper creates instead of relying on the host or on a
Chromium-only command-line flag. A test that intentionally exercises French
passes ``locale='fr-FR'`` explicitly, which wins over the default.
"""
DEFAULT_LOCALE = 'en-US'


class _Browser:
    """Thin Browser proxy that gives each new context an explicit locale."""

    def __init__(self, browser):
        self._browser = browser

    def new_context(self, **kwargs):
        kwargs.setdefault('locale', DEFAULT_LOCALE)
        return self._browser.new_context(**kwargs)

    def new_page(self, **kwargs):
        kwargs.setdefault('locale', DEFAULT_LOCALE)
        return self._browser.new_page(**kwargs)

    def __getattr__(self, name):
        return getattr(self._browser, name)


def launch(playwright, engine='chromium', **kwargs):
    """Launch headless, with an English context unless a test overrides it."""
    kwargs.setdefault('headless', True)
    return _Browser(getattr(playwright, engine).launch(**kwargs))
