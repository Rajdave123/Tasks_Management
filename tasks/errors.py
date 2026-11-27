from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

def error_response(code, message, details=None, status=400):
    return Response({"error": {"code": str(code), "message": str(message), "details": details or []}}, status=status)

def serializer_error_details(errors, prefix=""):
    details = []
    if isinstance(errors, dict):
        for field, value in errors.items():
            name = f"{prefix}.{field}" if prefix else str(field)
            details.extend(serializer_error_details(value, name))
    elif isinstance(errors, (list, tuple)):
        for value in errors:
            details.extend(serializer_error_details(value, prefix))
    else:
        details.append({"field": prefix or "non_field_errors", "issue": str(errors)})
    return details

def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        return None
    code = "NOT_FOUND" if response.status_code == 404 else "VALIDATION_ERROR"
    message = "Not found" if response.status_code == 404 else "Validation failed"
    response.data = {"error": {"code": code, "message": message, "details": serializer_error_details(response.data)}}
    return response
