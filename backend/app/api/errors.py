from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.exceptions import LeoExError


async def known_problem(request: Request, exc: LeoExError) -> JSONResponse:
    return JSONResponse({"detail": exc.message}, exc.status_code)


async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    # The default answer repeats the input, which could be a whole page.
    fields = [".".join(str(part) for part in error["loc"]) for error in exc.errors()]
    return JSONResponse({"detail": "The request is not valid.", "fields": fields}, 422)


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(LeoExError, known_problem)
    app.add_exception_handler(RequestValidationError, invalid_request)
