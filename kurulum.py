#! python3
# -*- coding: utf-8 -*-
"""
Kurulum: Rhino'ya 'DevrilmeTesti' komut kısayolunu (alias) ekler. Bir kez çalıştırmak yeter. Rhino komut satırına:

    _-RunPythonScript "<bu dosyanın yolu>"

Sonra komut satırına DevrilmeTesti yazılınca Devrilme Testi penceresi açılır. Klasör taşınırsa kurulum yeniden çalıştırılır.
"""
import os

import Rhino

ARAC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "devrilme_testi.py")
KISAYOL = "DevrilmeTesti"
MAKRO = '! _-RunPythonScript "%s"' % ARAC

if not os.path.isfile(ARAC):
    print("devrilme_testi.py bu klasörde yok. ZIP dosyasını bir klasöre çıkar, kurulumu oradan çalıştır.")
else:
    kisayollar = Rhino.ApplicationSettings.CommandAliasList
    if kisayollar.IsAlias(KISAYOL):
        kisayollar.SetMacro(KISAYOL, MAKRO)
    else:
        kisayollar.Add(KISAYOL, MAKRO)
    print("Kısayol hazır: Komut satırına %s yaz." % KISAYOL)
