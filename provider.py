# -*- coding: utf-8 -*-
from qgis.core import QgsProcessingProvider
from .famis2gis_alg import FamisToGisAlgorithm

class FamisProvider(QgsProcessingProvider):
    def loadAlgorithms(self):
        self.addAlgorithm(FamisToGisAlgorithm())

    def id(self):
        return 'famis2gis'

    def name(self):
        return 'Địa chính Famis (Vietnam)'

    def longName(self):
        return 'Bộ công cụ chuyển đổi Famis DGN/POL sang GIS'
