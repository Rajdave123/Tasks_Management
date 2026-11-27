from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class SafePageNumberPagination(PageNumberPagination):
    """Return an empty page for valid page numbers beyond the available results."""

    def paginate_queryset(self, queryset, request, view=None):
        page_size = self.get_page_size(request)
        if not page_size:
            return None

        self.request = request
        self.display_page_controls = False
        self._out_of_range = False
        paginator = self.django_paginator_class(queryset, page_size)
        raw_page = request.query_params.get(self.page_query_param, 1)

        if raw_page in self.last_page_strings:
            page_number = paginator.num_pages
        else:
            try:
                page_number = int(raw_page)
            except (TypeError, ValueError):
                raise ValidationError({self.page_query_param: "must be a positive integer"})
            if page_number < 1:
                raise ValidationError({self.page_query_param: "must be a positive integer"})

        self.count = paginator.count
        if page_number > paginator.num_pages:
            self.page = None
            self._out_of_range = True
            return []

        self.page = paginator.page(page_number)
        self.display_page_controls = paginator.num_pages > 1 and self.template is not None
        return list(self.page)

    def get_paginated_response(self, data):
        if self._out_of_range:
            return Response({
                "count": self.count,
                "next": None,
                "previous": None,
                "results": data,
            })
        return super().get_paginated_response(data)
