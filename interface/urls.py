from django.templatetags.static import static
from django.urls import path
from django.views.generic import RedirectView

from . import views

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("api/simular", views.api_simular, name="api_simular"),
    path("api/benchmark", views.api_benchmark, name="api_benchmark"),
    # Navegadores pedem /favicon.ico sozinhos; manda para o ícone da interface.
    path("favicon.ico", RedirectView.as_view(url=static("interface/icone.svg"), permanent=True)),
]
