"""Validation rules shared by the instructor forms and the REST API."""

TITLE_MIN, TITLE_MAX = 3, 80
CONTENT_MIN, CONTENT_MAX = 20, 2000


def clean_text_fields(data):
    return {
        "title": " ".join(str(data.get("title") or "").split()),
        "level": str(data.get("level") or "").strip().lower(),
        "content": " ".join(str(data.get("content") or "").split()),
    }


def text_error(fields, levels):
    if not TITLE_MIN <= len(fields["title"]) <= TITLE_MAX:
        return f"Titles must be between {TITLE_MIN} and {TITLE_MAX} characters."
    if fields["level"] not in levels:
        return "Please choose a level: " + ", ".join(levels) + "."
    if len(fields["content"]) < CONTENT_MIN:
        return f"The practice text must be at least {CONTENT_MIN} characters long."
    if len(fields["content"]) > CONTENT_MAX:
        return f"The practice text must be at most {CONTENT_MAX} characters long."
    bad = sorted({char for char in fields["content"] if not 32 <= ord(char) <= 126})
    if bad:
        return f'The practice text contains characters that cannot be typed on a standard keyboard: {" ".join(bad)}'
    return None
