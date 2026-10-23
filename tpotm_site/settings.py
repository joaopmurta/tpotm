"""Configuração do Django.

Serve para dois cenários:

- Local (padrão): `python manage.py runserver`. DEBUG ligado, chave fixa.
- Produção (Render): as variáveis de ambiente abaixo, definidas no
  render.yaml, desligam o DEBUG e trazem uma chave secreta própria.

    DJANGO_DEBUG=0             desliga o modo de depuração
    DJANGO_SECRET_KEY=...      chave secreta (o Render gera uma sozinho)
    RENDER_EXTERNAL_HOSTNAME   preenchida pelo próprio Render com o endereço do site

Não há banco de dados (nada é salvo; tudo é calculado na hora) nem login.
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"

_CHAVE_LOCAL = "somente-para-uso-local-tpotm"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", _CHAVE_LOCAL)
if not DEBUG and SECRET_KEY == _CHAVE_LOCAL:
    raise ImproperlyConfigured("Em produção, defina DJANGO_SECRET_KEY.")

# "testserver" é o endereço usado pelos testes automáticos.
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "testserver"]
if os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "interface",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Serve os arquivos estáticos (CSS, JS) também em produção, sem precisar
    # de um servidor web separado.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "tpotm_site.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
    }
]

WSGI_APPLICATION = "tpotm_site.wsgi.application"

# Sem banco: o Django funciona normalmente, só não há o que migrar.
DATABASES = {}

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
# Para onde o `collectstatic` copia os arquivos estáticos no deploy.
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "staticfiles": {
        # Em produção, os arquivos ganham um código no nome (estilo.3f2a1b.css),
        # então o navegador nunca usa uma versão antiga depois de um deploy.
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        if DEBUG
        else "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

if not DEBUG:
    # O Render recebe HTTPS e repassa como HTTP; este cabeçalho avisa o Django.
    # O redirecionamento de http:// para https:// é feito pelo próprio Render.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Pasta onde o benchmark grava os CSVs; a aba "Benchmark" lê daqui.
PASTA_RESULTADOS = BASE_DIR / "resultados"
