from django.urls import path

from . import api, views

app_name = "dashboard"

urlpatterns = [
    path("dashboard/", views.dashboard, name="overview"),
    path("dashboard/statistics/", views.dashboard, {"section": "statistics"}, name="statistics"),
    path("dashboard/finance/", views.dashboard, {"section": "finance", "financial": True}, name="finance"),
    path("api/dashboard/live/", api.live, name="live"),
]

for section in ("statistics", "finance"):
    for output, suffix in (("json", ""), ("csv", "csv/"), ("pdf", "pdf/")):
        urlpatterns.append(path(
            f"api/dashboard/{section}/{suffix}", api.report,
            {"financial": section == "finance", "output": output},
            name=f"{section}_{output}",
        ))
