from rest_framework.views import exception_handler


def public_api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None
    detail = response.data
    if isinstance(detail, dict) and "code" in detail and "message" in detail:
        error = detail
    else:
        code = "request_denied"
        message = "The request could not be completed."
        if isinstance(detail, dict):
            first_key = next(iter(detail), None)
            value = detail.get(first_key) if first_key else None
            if isinstance(value, list) and value:
                value = value[0]
            message = str(value or message)
        elif isinstance(detail, list) and detail:
            message = str(detail[0])
        error = {"code": code, "message": message}
    response.data = {"error": error}
    return response

