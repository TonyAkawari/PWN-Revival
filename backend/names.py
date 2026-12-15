"""Player names."""
import re

DEFAULT_NAME = 'Player'


def clean_name(name):
    """Letters, digits, space and _ - . only: the name also travels in a map URL and a printf format.
    The launcher applies the same rule (CleanName)."""
    return re.sub(r'\s+', ' ', re.sub(r'[^\w .-]', '', str(name or ''))).strip()[:20].strip()


def shown_name(chosen, client_name):
    """The name set in the launcher, else the Steam name. Without Steam the client calls itself
    <computer name>-<32 hex digits>; nobody wants to see that."""
    chosen = clean_name(chosen)
    if chosen:
        return chosen
    if not client_name or re.search(r'-[0-9A-F]{32}$', client_name):
        return DEFAULT_NAME
    return client_name
