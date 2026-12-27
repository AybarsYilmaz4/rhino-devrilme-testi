#! python3
# -*- coding: utf-8 -*-
"""Devrilme Testi'nin sınanması: sonucu elle hesaplanabilen cisimler. Rhino komut satırına:

    _-RunPythonScript "C:\\...\\rhino-devrilme-testi\\testler\\sinama.py"

Açık modele dokunmaz. Sonuç komut geçmişine yazılır (F2).
"""
import importlib.util
import math
import os
import sys
import traceback

import Rhino
import Rhino.Geometry as rg
import System

BURASI = os.path.dirname(os.path.abspath(__file__))


def arac_yukle(dosya):
    """Aracı, penceresini açmadan yükler."""
    eski, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        t = importlib.util.spec_from_file_location("sinanan_" + dosya[:-3], os.path.join(os.path.dirname(BURASI), dosya))
        m = importlib.util.module_from_spec(t)
        t.loader.exec_module(m)
        return m
    finally:
        sys.dont_write_bytecode = eski


def kutu(x0, x1, y0, y1, z0, z1):
    return rg.Brep.CreateFromBox(rg.BoundingBox(x0, y0, z0, x1, y1, z1))


def silindir(r, z0, z1, x=0.0, y=0.0):
    return rg.Cylinder(rg.Circle(rg.Plane(rg.Point3d(x, y, z0), rg.Vector3d.ZAxis), r), z1 - z0).ToBrep(True, True)


def cikar(a, *digerleri):
    for b in digerleri:
        a = rg.Brep.CreateBooleanDifference(a, b, 0.001)[0]
    return a


def birlestir(*parcalar):
    return rg.Brep.CreateBooleanUnion(list(parcalar), 0.001)[0]


class Belge(object):
    """Ekranda görünmeyen geçici belge. Sınama, Rhino'da açık duran modele dokunmaz."""

    def __init__(self, birim=Rhino.UnitSystem.Millimeters):
        self.belge = Rhino.RhinoDoc.CreateHeadless(None)
        self.belge.ModelUnitSystem = birim

    def __enter__(self):
        return self.belge

    def __exit__(self, *_):
        self.belge.Dispose()


def oznitelik(belge, ad, katman="Parçalar"):
    oz, l = Rhino.DocObjects.ObjectAttributes(), belge.Layers.FindName(katman)
    oz.Name = ad
    oz.LayerIndex = l.Index if l is not None else belge.Layers.Add(katman, System.Drawing.Color.Black)
    return oz


def ekle(belge, geometri, ad, katman="Parçalar"):
    return belge.Objects.Add(geometri, oznitelik(belge, ad, katman))


class Sinama(object):
    """Karşılaştırmaları toplar, sonunda kaçının doğru çıktığını yazar."""

    def __init__(self):
        self.satirlar = []

    def bak(self, ad, beklenen, bulunan, birim="", pay=None):
        """pay: izin verilen fark; yazılmazsa binde bir"""
        iyi = abs(beklenen - bulunan) <= (1e-3 * max(1.0, abs(beklenen)) if pay is None else pay)
        self.satirlar.append((iyi, "%-52s beklenen %10.3f   bulunan %10.3f %s" % (ad, beklenen, bulunan, birim)))

    def esit(self, ad, beklenen, bulunan):
        self.satirlar.append((beklenen == bulunan, "%-52s %s" % (ad, bulunan if beklenen == bulunan else "beklenen: %s, bulunan: %s" % (beklenen, bulunan))))

    def yaz(self):
        for iyi, metin in self.satirlar:
            print(("tamam  " if iyi else "HATA   ") + metin.rstrip())
        print("%d karşılaştırmadan %d doğru" % (len(self.satirlar), sum(1 for iyi, _ in self.satirlar if iyi)))
        return all(iyi for iyi, _ in self.satirlar)


def calistir():
    D, s = arac_yukle("devrilme_testi.py"), Sinama()

    def hesap(parcalar, birim=Rhino.UnitSystem.Millimeters, **ayar):
        with Belge(birim) as belge:
            for ad, g in parcalar:
                ekle(belge, g, ad)
            P = D.parcalari_oku(belge)[0]
        D.hacimleri_olc(P)
        return D.hesapla(P, ayar)

    # 1) 100 mm küp, 1 g/cm³ = 1.000 g
    kup = kutu(-50, 50, -50, 50, 0, 100)
    r = hesap([("Küp", kup)], yogunluk={"*": 1.0}, yuk_noktasi=[150, 0, 100])
    s.bak("küp: ağırlık", 1000, r["gram"], "g")
    s.bak("küp: devrilme eğimi", 45, r["en_kotu"]["egim"], "°")
    s.bak("küp: tepeden itme", 9.81 * 50 / 100, r["en_kotu"]["itme_N"], "N")
    s.bak("küp: kenardan 100 mm ötedeki yük", 500, r["en_az_yuk"]["yuk_g"], "g")
    r = hesap([("Küp", kup)], yogunluk={"*": 1.0}, yuk_noktasi=[40, 0, 100], itme_yuksekligi=50)
    s.esit("küp: tabanın üstündeki yük devirmez", None, r["en_az_yuk"])
    s.bak("küp: ortasından itme", 9.81, r["en_kotu"]["itme_N"], "N")

    # 2) dört ayaklı masa: ayakların arası boş ama taban çokgeni ayakların dışından geçer
    ayak = [("Ayak", kutu(x, x + 10, y, y + 10, 0, 50)) for x in (-100, 90) for y in (-100, 90)]
    r = hesap(ayak + [("Tabla", kutu(-100, 100, -100, 100, 50, 60))], yogunluk={"Ayak": 2.0, "Tabla": 0.5})
    m_ayak, m_tabla = 4 * 5 * 2.0, 400 * 0.5
    z = (m_ayak * 25 + m_tabla * 55) / (m_ayak + m_tabla)
    s.bak("masa: ağırlık", m_ayak + m_tabla, r["gram"], "g")
    s.bak("masa: ağırlık merkezi yüksekliği", z, r["en_kotu"]["merkez"][2], "mm")
    s.bak("masa: devrilme eğimi", math.degrees(math.atan2(100, z)), r["en_kotu"]["egim"], "°")

    # 3) küpün çevresinde 200 mm yarıçapta dönen 80 g ağırlık: en kötü konum kenara dik olandır
    r = hesap([("Küp", kup), ("Ağırlık", kutu(190, 210, -10, 10, 100, 120))], yogunluk={"Küp": 1.0, "Ağırlık": 10.0},
              hareket=dict(parcalar=["Ağırlık"], merkez=[0, 0, 0], eksen=[0, 0, 1], bas=0, son=355, adim=5))
    s.bak("dönen ağırlık: denenen konum", 72, len(r["adimlar"]))
    s.bak("dönen ağırlık: en küçük kenar payı", 50 - 80 * 200 / 1080.0, r["en_kotu"]["kenar_payi"], "mm")
    s.bak("dönen ağırlık: 45°'de kenar payı", 50 - 80 * 200 * math.cos(math.radians(45)) / 1080.0, [q for q in r["adimlar"] if q["aci"] == 45][0]["kenar_payi"], "mm")

    # 4) yuvarlak taban (çokgen 72 kenarlı, pay binde 2) ve tartılan ağırlık
    disk = silindir(60, 0, 20)
    r = hesap([("Disk", disk)], yogunluk={"*": 7.85})
    s.bak("disk: ağırlık", math.pi * 3600 * 20 / 1000 * 7.85, r["gram"], "g")
    s.bak("disk: kenar payı", 60, r["en_kotu"]["kenar_payi"], "mm", 0.12)
    s.bak("tartılan ağırlık yoğunluğun önüne geçer", 250, hesap([("Disk", disk)], gram={"Disk": 250})["gram"], "g")

    # 5) ağırlık merkezi tabanın dışında ve inç modelde aynı küp
    r = hesap([("Direk", kutu(-10, 10, -10, 10, 0, 100)), ("Kol", kutu(10, 210, -10, 10, 80, 100))], yogunluk={"*": 1.0})
    s.esit("tabanın dışına taşan kol", "Kendi ağırlığıyla devriliyor", D.ozet(r)[0])
    r = hesap([("Küp", kutu(-2, 2, -2, 2, 0, 4))], Rhino.UnitSystem.Inches, yogunluk={"*": 1.0})
    s.bak("inç modelde küp: ağırlık", 64 * 2.54 ** 3, r["gram"], "g")
    s.bak("inç modelde küp: devrilme eğimi", 45, r["en_kotu"]["egim"], "°")
    return s.yaz()


if __name__ == "__main__":
    try:
        calistir()
    except Exception:
        print(traceback.format_exc())
