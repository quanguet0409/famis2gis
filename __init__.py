# -*- coding: utf-8 -*-
import os
import sys

# Ensure plugin dir is in sys.path
_dir = os.path.dirname(os.path.abspath(__file__))
if _dir not in sys.path:
    sys.path.insert(0, _dir)

def classFactory(iface):
    from .plugin import Famis2GisPlugin
    return Famis2GisPlugin(iface)
