from dataclasses import dataclass

from flask import current_app, request


@dataclass(frozen=True)
class Page:
    number: int
    per_page: int
    total: int

    @property
    def pages(self):
        return max(1, -(-self.total // self.per_page))

    @property
    def offset(self):
        return (self.number - 1) * self.per_page

    @property
    def has_prev(self):
        return self.number > 1

    @property
    def has_next(self):
        return self.number < self.pages


def get_page(total, per_page=None):
    """Read ?page= from the request and clamp it to the available pages."""
    per_page = per_page or current_app.config["PER_PAGE"]
    requested = request.args.get("page", 1, type=int) or 1
    pages = max(1, -(-total // per_page))
    return Page(number=min(max(requested, 1), pages), per_page=per_page, total=total)


def page_url(number):
    """URL of the current view with ?page= set, keeping the other query arguments."""
    from flask import url_for

    args = request.args.to_dict()
    args["page"] = number
    return url_for(request.endpoint, **(request.view_args or {}), **args)
