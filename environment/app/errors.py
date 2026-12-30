"""Dispatch error types shared by the engine and the HTTP surface."""


class DispatchError(Exception):
    """An operational rejection with a stable status and machine code."""

    def __init__(self, status: int, code: str, detail: str = ""):
        super().__init__(code)
        self.status = int(status)
        self.code = code
        self.detail = detail or code.replace("_", " ")

    def payload(self) -> dict:
        return {"status": self.status, "code": self.code, "detail": self.detail}


STATUS_BY_CODE = {
    "unknown_node": 404,
    "unknown_receipt": 404,
    "unknown_shuttle": 404,
    "no_shuttle_available": 409,
    "ada_unavailable": 409,
    "unknown_version": 422,
    "invalid_passengers": 422,
    "invalid_pooled_route": 422,
    "invalid_request": 422,
    "no_route": 422,
    "soc_reserve_unserviceable": 422,
    "detour_cap_exceeded": 422,
}


def error_for(code: str, detail: str = "") -> DispatchError:
    """Build a DispatchError using the catalogue status for a code."""
    return DispatchError(STATUS_BY_CODE.get(code, 400), code, detail)


def error_payload(error: DispatchError) -> dict:
    """Render an error as the JSON body returned to API clients."""
    body = error.payload()
    body["ok"] = False
    return body


def is_client_error(error: DispatchError) -> bool:
    return 400 <= error.status < 500


def known_codes() -> list[str]:
    return sorted(STATUS_BY_CODE)
