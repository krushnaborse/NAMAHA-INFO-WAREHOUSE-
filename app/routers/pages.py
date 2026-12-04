"""Protected HTML page routes and PWA root assets."""

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.config import get_settings
from app.models.user import User
from app.services.security import get_optional_user

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

router = APIRouter(tags=["Pages"])


def _render_protected(
    request: Request,
    template_name: str,
    active_nav: str,
    page_title: str,
    user: Optional[User],
):
    if user is None:
        return RedirectResponse(url="/login", status_code=303)
    settings = get_settings()
    return templates.TemplateResponse(
        request=request,
        name=template_name,
        context={
            "user": user,
            "active_nav": active_nav,
            "page_title": page_title,
            "app_name": settings.app_name,
        },
    )


@router.get("/login")
def login_page(request: Request, user: Optional[User] = Depends(get_optional_user)):
    if user is not None:
        return RedirectResponse(url="/dashboard", status_code=303)
    settings = get_settings()
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"app_name": settings.app_name},
    )


@router.get("/")
def root_page(user: Optional[User] = Depends(get_optional_user)):
    if user is None:
        return RedirectResponse(url="/login", status_code=303)
    return RedirectResponse(url="/dashboard", status_code=303)


@router.get("/dashboard")
def dashboard_page(request: Request, user: Optional[User] = Depends(get_optional_user)):
    return _render_protected(request, "dashboard.html", "dashboard", "Dashboard", user)


@router.get("/scan")
def scan_page(request: Request, user: Optional[User] = Depends(get_optional_user)):
    return _render_protected(request, "scan.html", "scan", "Scan Order", user)


@router.get("/orders")
def orders_page(request: Request, user: Optional[User] = Depends(get_optional_user)):
    return _render_protected(request, "orders.html", "orders", "Orders", user)


@router.get("/reports")
def reports_page(request: Request, user: Optional[User] = Depends(get_optional_user)):
    return _render_protected(request, "reports.html", "reports", "Reports", user)


@router.get("/settings")
def settings_page(request: Request, user: Optional[User] = Depends(get_optional_user)):
    return _render_protected(request, "settings.html", "settings", "Settings", user)


@router.get("/sw.js", include_in_schema=False)
def service_worker():
    return FileResponse(
        BASE_DIR / "static" / "sw.js",
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache"},
    )


@router.get("/manifest.json", include_in_schema=False)
def web_manifest():
    return FileResponse(
        BASE_DIR / "static" / "manifest.json",
        media_type="application/manifest+json",
    )
