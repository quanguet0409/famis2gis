# -*- coding: utf-8 -*-

def classFactory(iface):
    from .plugin import Famis2GisPlugin
    return Famis2GisPlugin(iface)
