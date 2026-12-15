"""Keep private things out of the log and out of problem reports: the Steam login ticket, session tokens,
Steam ids (yours and your friends'), machine ids, e-mail addresses and the Windows user name."""
import os
import re

_RULES = [
    (re.compile(r'\b(STM|PWN|Basic|Bearer) [A-Za-z0-9+/=_.-]{8,}'), r'\1 [removed]'),
    (re.compile(r'(?i)("?(?:authorization|content-md5|ticket|token|password|email)"?\s*[:=]\s*)"[^"]*"'), r'\1"[removed]"'),
    (re.compile(r'(?i)(providerId=)[^&\s"]+'), r'\1[removed]'),
    (re.compile(r'\b7656119\d{10}\b'), '[steam id]'),
    (re.compile(r'(?i)<(MachineId|LoginId|EpicAccountId|UserName|CrashGUID|CommandLine)>[^<]*<'), r'<\1>[removed]<'),
    (re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+'), '[e-mail]'),
]


def redact(text):
    for rx, to in _RULES:
        text = rx.sub(to, text)
    home = os.path.expanduser('~')
    for h in {home, home.replace('\\', '/'), home.replace('\\', '\\\\')}:
        if len(h) > 3:
            text = re.sub(re.escape(h), '%USERPROFILE%', text, flags=re.I)
    return text
