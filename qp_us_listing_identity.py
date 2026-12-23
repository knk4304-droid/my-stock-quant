"""Conservative US listing identity rules for draft scanner integration.

Official directory ETF flags identify ETFs, not pension eligibility or all
security types. Explicit special-security descriptions are excluded; ambiguous
symbols are not rewritten into a different security. This is not a vendor
security-master or confirmed quote mapping.
"""
import re

# Match the descriptive issue type, not arbitrary words inside company names.
_SPECIAL_SECURITY = re.compile(
    r"(?i)(?:\s[-–]\s|,\s+|\s+class\s+[A-Z0-9]+\s+|\s+series\s+[A-Z0-9-]+\s+)"
    r"(?:redeemable\s+|depositary\s+|cumulative\s+|non-cumulative\s+|"
    r"public\s+|subscription\s+|purchase\s+|preferred\s+)*"
    r"(?:warrants?\b|rights?\b|units?\b|preferred\b|preference\b|"
    r"depositary shares\b|exchange traded notes?\b|exchange-traded notes?\b|ETN\b)"
)

def explicit_special_security(name):
    return bool(_SPECIAL_SECURITY.search(str(name)))


def quote_symbol(raw, name):
    """Map plain symbols and explicit share-class suffixes; otherwise omit.

    Directory punctuation used for rights/preferred shares is not safely
    interchangeable with a Yahoo common-share symbol.
    """
    symbol = str(raw).strip().upper()
    if re.fullmatch(r"[A-Z][A-Z0-9]{0,14}", symbol):
        return symbol
    m = re.fullmatch(r"([A-Z][A-Z0-9]{0,11})[.-]([A-Z])", symbol)
    if m and re.search(r"(?i)\bclass\s+" + m.group(2) + r"\b", str(name)) and not explicit_special_security(name):
        return m.group(1) + "-" + m.group(2)
    return None


def directory_identity(raw, name, etf_flag, test_flag):
    if test_flag != "N":
        return None, "test_or_unknown_issue"
    if etf_flag not in ("Y", "N"):
        return None, "unknown_etf_flag"
    if explicit_special_security(name):
        return None, "explicit_special_security"
    ticker = quote_symbol(raw, name)
    if ticker is None:
        return None, "unresolved_quote_symbol"
    return (ticker, "ETF" if etf_flag == "Y" else "STOCK"), None
