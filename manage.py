#!/usr/bin/env python
"""Ponto de entrada do Django.

    python manage.py runserver   # sobe a interface em http://127.0.0.1:8000/
    python manage.py test        # roda todos os testes (algoritmos e interface)
"""

import os
import sys


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tpotm_site.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError:
        sys.exit(
            "O Django não está instalado neste Python:\n"
            f"  {sys.executable}\n"
            "Ative o ambiente do projeto (conda activate tpotm, ou o .venv) ou instale\n"
            "as dependências com: pip install -r requirements.txt"
        )

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
