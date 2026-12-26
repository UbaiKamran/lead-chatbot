"""HTML templates. Autoescaping is always on."""
from jinja2 import Environment, FileSystemLoader

from .config import WEB, business, settings

_templates = Environment(loader=FileSystemLoader(WEB / "templates"), autoescape=True, trim_blocks=True, lstrip_blocks=True)


def page(name: str, **values) -> str:
    return _templates.get_template(name).render(b=business, try_mode=settings.try_mode, **values)
