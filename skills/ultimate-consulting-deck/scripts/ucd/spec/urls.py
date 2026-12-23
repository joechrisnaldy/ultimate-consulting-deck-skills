"""Which source URLs the skill may print or link. Stdlib only."""
import re
import unicodedata
from urllib.parse import urlsplit

SAFE_SCHEMES = ("http", "https")
# the longest link Excel takes, in UTF-16 code units as XlsxWriter counts them, so a character above U+FFFF (an
# emoji, say) counts as two; XlsxWriter leaves a longer one out of the workbook
MAX_URL_LENGTH = 2079
REFUSED_CATEGORIES = ("Cc", "Cf", "Cs")  # control and format characters, and lone surrogates
NOT_CHARACTERS = (chr(0xFFFE), chr(0xFFFF))  # XML cannot hold them, so the workbook would not open
# the network location: an ASCII host of letters, digits, dots and hyphens with at least one letter or digit, then
# an optional port of ASCII digits
NETLOC = re.compile(r"(?=[.-]*[A-Za-z0-9])[A-Za-z0-9.-]+(?::([0-9]+))?")
PORTS = (1, 65535)


def _refused(ch: str) -> bool:
    return ch.isspace() or ch == "\\" or ch in NOT_CHARACTERS or unicodedata.category(ch) in REFUSED_CATEGORIES


def _utf16_length(url: str) -> int:
    """The length of url in UTF-16 code units, as XlsxWriter measures it; url holds no lone surrogate."""
    return len(url.encode("utf-16-le")) // 2


def safe_url(url: str) -> str | None:
    """url itself when all of these hold, otherwise None:
    - it is a str of at most 2079 UTF-16 code units, so a character above U+FFFF counts as two;
    - no character is white space (line and paragraph separators included), a backslash, a control or format
      character (unicodedata categories Cc and Cf, which hold the C1 controls and the byte order mark), a lone
      surrogate (category Cs), which makes the workbook fail to save, or U+FFFE or U+FFFF, which make it fail to open;
    - the scheme is http or https, in any case;
    - the network location holds no user name or password (no @);
    - the host is ASCII letters, digits, dots and hyphens only, with at least one letter or digit, so an
      international name must be written in punycode;
    - a colon after the host is followed by a port number from 1 to 65535.
    The characters are refused before parsing because urlsplit silently drops some of them, and a browser reads a
    backslash as a slash, so either could make the link open a different host from the one the text shows."""
    # the characters first, so the length is measured only on a url with no lone surrogate to encode
    if not isinstance(url, str) or any(_refused(ch) for ch in url) or _utf16_length(url) > MAX_URL_LENGTH:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:  # for example an unclosed IPv6 bracket
        return None
    netloc = NETLOC.fullmatch(parts.netloc)
    if parts.scheme not in SAFE_SCHEMES or netloc is None:
        return None
    port = netloc.group(1)
    return url if port is None or PORTS[0] <= int(port) <= PORTS[1] else None
