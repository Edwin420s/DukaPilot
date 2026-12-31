from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import logger, request_id_ctx


class DomainError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: str = "domain_error"):
        self.message = message
        self.status_code = status_code
        self.code = code
        super().__init__(message)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error_handler(_request: Request, exc: DomainError):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": exc.message,
                "error_code": exc.code,
                "request_id": request_id_ctx.get(),
            },
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": exc.detail,
                "request_id": request_id_ctx.get(),
            },
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError):
        errors = []
        for err in exc.errors():
            loc = ".".join(str(x) for x in err.get("loc", []) if x != "body")
            errors.append({"field": loc or "request", "message": err.get("msg", "Invalid input")})
        first_msg = errors[0]["message"] if errors else "Please check your input and try again."
        return JSONResponse(
            status_code=422,
            content={
                "detail": first_msg,
                "errors": errors,
                "request_id": request_id_ctx.get(),
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled error: %s", str(exc))
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Something went wrong on our side. Please try again shortly.",
                "request_id": request_id_ctx.get(),
            },
        )
