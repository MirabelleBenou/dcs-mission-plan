"""Le Chromium des tests : un seul endroit pour son chemin.
MP_CHROMIUM remplace le chemin par défaut (l'action y met le Chromium que Playwright a installé).
MP_SANS_SAUT=1 : aucun test ne doit être sauté (voir conftest.py)."""
import os
from pathlib import Path

CHROMIUM = Path(os.environ.get('MP_CHROMIUM', '/opt/pw-browsers/chromium'))
SANS_SAUT = os.environ.get('MP_SANS_SAUT') == '1'
