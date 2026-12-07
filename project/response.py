import jinja2
from typing import Any, Optional
from starlette.responses import PlainTextResponse, HTMLResponse, RedirectResponse
from starlette.responses import Response as StarletteResponse
from project.json import json


class Response:
    def __init__(self) -> None:
        try:
            self.env = jinja2.Environment(loader=jinja2.FileSystemLoader("templates"))
        except Exception:
            self.env = None

    @staticmethod
    def text(content: str, status: int = 200) -> PlainTextResponse:
        return PlainTextResponse(content, status_code=status)

    @staticmethod
    def json(data: Any, status: int = 200) -> StarletteResponse:
        content = json.dumps(data)
        if not content:
            return StarletteResponse(content="{}", media_type="application/json", status_code=status)
        return StarletteResponse(
            content=content,
            media_type="application/json",
            status_code=status
        )

    @staticmethod
    def redirect(url: str, status_code: int = 302) -> RedirectResponse:
        return RedirectResponse(url=url, status_code=status_code)

    @staticmethod
    def file(content: bytes, filename: str, media_type: str = "application/octet-stream",
             status: int = 200) -> StarletteResponse:
        headers = {
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
        return StarletteResponse(
            content=content,
            media_type=media_type,
            headers=headers,
            status_code=status
        )

    def html(self, name: str, context: Optional[dict] = None, status: int = 200) -> HTMLResponse:
        if not self.env:
            return HTMLResponse("Jinja2 error", status_code=500)
        context = context or {}
        try:
            template = self.env.get_template(f"{name}.html")
            html = template.render(**context)
            return HTMLResponse(html, status_code=status)
        except jinja2.TemplateNotFound:
            return HTMLResponse("Template Not Found", status_code=404)
