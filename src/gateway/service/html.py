import re

# Everything that is markup: comments and tags (with their attributes).
_MARKUP = re.compile(r"(<!--.*?-->|<[^>]*>)", re.DOTALL)
_RAW_OPEN = re.compile(r"<(?:script|style)\b", re.IGNORECASE)
_RAW_CLOSE = re.compile(r"</(?:script|style)\b", re.IGNORECASE)
# The standalone word "so": not part of a longer word and not already "#so#".
_SO = re.compile(r"(?<![\w#])so(?![\w#])")


def mask_so(html: str) -> str:
    """Replace the word "so" with "#so#" in the text of the page only.

    Tags, attributes, comments and the contents of <script>/<style> are left
    untouched, so the markup cannot be broken. The match is case-sensitive.
    """
    parts = _MARKUP.split(html)  # odd indexes are markup, even ones are text
    in_raw = False
    for index, part in enumerate(parts):
        if index % 2:
            if _RAW_OPEN.match(part):
                in_raw = True
            elif _RAW_CLOSE.match(part):
                in_raw = False
        elif not in_raw:
            parts[index] = _SO.sub("#so#", part)
    return "".join(parts)
