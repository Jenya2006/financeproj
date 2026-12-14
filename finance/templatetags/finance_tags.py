from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def url_replace(context, **kwargs):
    """Сохраняет текущие GET-параметры (фильтры) и подменяет указанные (page, sort)."""
    query = context["request"].GET.copy()
    for key, value in kwargs.items():
        query[key] = str(value)
    return query.urlencode()
