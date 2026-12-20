from django.urls import path

from . import api

app_name = "exhibitions"

urlpatterns = [
    path("exhibitions/", api.Catalogue.as_view(), name="list"),
    path("exhibitions/<int:pk>/", api.Catalogue.as_view(), name="detail"),
    path("exhibitions/<int:pk>/images/<int:position>/", api.ImageView.as_view(), name="image"),
    path("staff/exhibitions/", api.Management.as_view(), name="management"),
    path("staff/exhibitions/<int:pk>/", api.Management.as_view(), name="manage"),
]
