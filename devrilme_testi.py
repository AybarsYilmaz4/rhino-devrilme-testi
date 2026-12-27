#! python3
# -*- coding: utf-8 -*-
"""
Devrilme Testi v1.0 (Rhino 8, Python 3)

Modelin ağırlığını, ağırlık merkezini ve yere bastığı alanı bulur, sonra üç soruyu yanıtlar:
    Kaç derece eğilince devrilir?
    Yandan kaç newtonla itilince devrilir?
    Gösterilen noktaya en çok kaç gram konabilir?
Dönen parça varsa bütün konumları dener ve en kötüsünü yazar.
Parçalara dokunmaz: Sonuçlar 'Devrilme Testi' katmanına eklenir, tek bir Ctrl+Z hepsini geri alır.

Kurulum: kurulum.py bir kez çalıştırılır. Sonra komut satırına DevrilmeTesti yazılır.

Yazar: Aybars Yılmaz (Claude Code ile birlikte geliştirildi). MIT lisansı.
"""
import ctypes
import json
import math
import os
import time
import traceback

try:
    import Rhino
    import scriptcontext as sc
    import System
    import Rhino.Geometry as rg
    import Eto.Drawing as drawing
    import Eto.Forms as forms
    IN_RHINO = True
except ImportError:
    IN_RHINO = False

ARAC, SURUM = "Devrilme Testi", "1.0"
YER = 9.81             # N/kg
TEMAS = 0.05           # en alt noktadan bu kadar yukarısı yere basıyor sayılır (mm)

# (ad, yoğunluk g/cm³, kaynak). Kaynağı "tipik" olanlar [VARSAYILAN] değerdir; kendi malzemenin veri sayfası daha doğrudur.
MALZEME = [("PLA", 1.24, "Bambu Lab PLA Basic veri sayfası"), ("PETG", 1.25, "Bambu Lab PETG Basic veri sayfası"),
           ("ABS", 1.05, "Bambu Lab ABS veri sayfası"), ("Alüminyum", 2.70, "tipik"), ("Çelik", 7.85, "tipik"), ("Pirinç", 8.50, "tipik"),
           ("Cam", 2.50, "tipik"), ("Akrilik", 1.19, "tipik"), ("Kayın", 0.72, "tipik"), ("MDF", 0.75, "tipik"), ("Beton", 2.40, "tipik")]

# Karşılaştırma eğimleri: Eğik düzlemde devrilmemesi istenen açı ve okunan kaynak
EGIMLER = [(0, "Karşılaştırma yapma", ""), (6, "6° – taşınabilir lamba", "IS 10322 Bölüm 5/4:1987, madde 6.4"),
           (10, "10° – elektrikli ev aleti", "IS 302-1:2008, madde 20.1"), (15, "15° – ısıtıcılı ev aleti", "IS 302-1:2008, madde 20.1")]
VARSAYILAN = {"yogunluk": {"*": 1.24}, "gram": {}, "itme_yuksekligi": 0, "yuk_noktasi": None, "hareket": None, "egim": 6}

# ---------------------------------------------------------------------------
# ORTAK YARDIMCILAR (yedi araçta da aynıdır; her araç tek başına çalışsın diye dosyanın içinde durur)
# ---------------------------------------------------------------------------

NOT_METNI = "Ön kontrol – mühendislik doğrulaması yerine geçmez."
IZ = "rhino_testi"                     # sonuç nesnelerine yazılan iz; testler bu nesneleri parça saymaz
KIRMIZI, YESIL, TURUNCU, GRI = (214, 64, 56), (46, 158, 91), (222, 138, 32), (128, 136, 144)


class Iptal(Exception):
    """Kullanıcı Esc'ye bastı ya da seçimi bıraktı."""


def sayi(v, hane=2):
    """Türkçe yazım: binlik nokta, ondalık virgül (1.123,57)"""
    return "{:,.{}f}".format(v, hane).translate({44: 46, 46: 44})


def csv_sayi(v, hane=2):
    """Excel'in sayı olarak okuması için binlik ayraçsız"""
    return "" if v is None else ("%.*f" % (hane, v)).replace(".", ",")


def sayi_oku(metin):
    """'0,02' de '0.02' de aynı sayıdır. İkisi birlikte geçerse sondaki ondalıktır."""
    m = metin.strip().replace(" ", "")
    if "," in m and "." in m:
        m = m.replace("." if m.rfind(",") > m.rfind(".") else ",", "")
    return float(m.replace(",", "."))


def binlik(n):
    return "{:,}".format(int(n)).replace(",", ".")


def buyuk(metin):
    """Türkçe büyük harf: i -> İ"""
    return metin.replace("i", "İ").replace("ı", "I").upper()


# --- dosyalar
def cikti_kok(belge):
    """Rapor ve ayar dosyalarının yolu (uzantısız): modelin yanı, olmazsa Belgeler\\RhinoTestleri"""
    if belge.Path:
        klasor, ad = os.path.split(os.path.splitext(belge.Path)[0])
        if os.access(klasor, os.W_OK):
            return os.path.join(klasor, ad)
    else:
        ad = "adsiz"
    klasor = os.path.join(System.Environment.GetFolderPath(System.Environment.SpecialFolder.MyDocuments), "RhinoTestleri")
    if not os.path.isdir(klasor):
        os.makedirs(klasor)
    return os.path.join(klasor, ad)


def json_oku(yol):
    if not os.path.isfile(yol):
        return {}
    try:
        with open(yol, encoding="utf-8-sig") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except ValueError:
        print("Ayar dosyası okunamadı, varsayılan değerler kullanılıyor: " + yol)
        return {}


def json_yaz(yol, veri):
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=1)


def ayar_oku(belge, yol):
    """Modelin yanındaki ayar dosyası. Kaydedilmemiş belge, başka bir modelden kalan ayarı okumaz."""
    return json_oku(yol) if belge.Path or sc.sticky.get(IZ + yol) == belge.RuntimeSerialNumber else {}


def ayar_yaz(belge, yol, veri):
    json_yaz(yol, veri)
    sc.sticky[IZ + yol] = belge.RuntimeSerialNumber


def metin_yaz(yol, metin):
    with open(yol, "w", encoding="utf-8-sig") as f:
        f.write(metin + "\n")


def csv_yaz(yol, satirlar):
    """Türkçe Excel için: ';' ayraçlı, BOM'lu"""
    def hucre(v):
        v = str(v).replace(";", ",").replace("\r", " ").replace("\n", " ")
        return "'" + v if v[:1] in ("=", "@", "+") or v[:1] == "-" and not v[1:2].isdigit() else v     # parça adı formül sayılmasın
    with open(yol, "w", encoding="utf-8-sig", newline="") as f:
        f.write("".join(";".join(hucre(v) for v in s) + "\r\n" for s in satirlar))


# --- modeli okuma
def mm_carpani(belge):
    """Model birimi -> mm. Hesaplar hep mm ile yapılır."""
    return Rhino.RhinoMath.UnitScale(belge.ModelUnitSystem, Rhino.UnitSystem.Millimeters)


def birim_notu(belge):
    if belge.ModelUnitSystem == Rhino.UnitSystem.Millimeters:
        return ""
    return "Model birimi mm değil (%s); ölçüler hesapta mm'ye çevrilir." % belge.GetUnitSystemName(True, False, True, True)


def bizim(nesne):
    return bool(nesne.Attributes.GetUserString(IZ))


def gorunen_nesneler(belge):
    a = Rhino.DocObjects.ObjectEnumeratorSettings()
    a.HiddenObjects, a.LockedObjects, a.DeletedObjects = False, True, False
    return [n for n in belge.Objects.GetObjectList(a) if n.Visible and belge.Layers[n.Attributes.LayerIndex].IsVisible and not bizim(n)]


TUR_ADI = {"Curve": "eğri", "Point": "nokta", "PointSet": "nokta bulutu", "Annotation": "yazı ya da ölçü", "TextDot": "etiket", "Mesh": "ağ (mesh)",
           "Surface": "açık yüzey", "Brep": "açık yüzey", "Extrusion": "açık yüzey", "SubD": "açık yüzey", "Hatch": "tarama", "Light": "ışık"}


class Parca(object):
    """Modeldeki bir kapalı katı. brep mm cinsindendir."""

    def __init__(self, ad, katman, kimlik, brep):
        self.ad, self.katman, self.kimlik, self.brep = ad, katman, kimlik, brep


def parcalari_oku(belge, yalniz=None):
    """Görünen kapalı katılar -> [Parca], {atlanan tür: sayı}. Bloklar parçalarına açılır."""
    c = mm_carpani(belge)
    olcek = rg.Transform.Scale(rg.Point3d.Origin, c)
    liste, atlanan, sayac = [], {}, {}

    def ekle(nesne, donusum, kimlik):
        g = nesne.Geometry
        katman = belge.Layers[nesne.Attributes.LayerIndex].Name
        b = g.DuplicateBrep() if isinstance(g, rg.Brep) else g.ToBrep() if isinstance(g, (rg.Extrusion, rg.SubD)) else None
        if b is None or not b.IsSolid:
            tur = TUR_ADI.get(str(g.ObjectType), str(g.ObjectType))
            atlanan[tur] = atlanan.get(tur, 0) + 1
            return
        if donusum is not None:
            b.Transform(donusum)
        if c != 1.0:
            b.Transform(olcek)
        if b.SolidOrientation == rg.BrepSolidOrientation.Inward:
            b.Flip()
        ad = nesne.Attributes.Name or katman
        sayac[ad] = sayac.get(ad, 0) + 1
        liste.append(Parca(ad if sayac[ad] == 1 else "%s (%d)" % (ad, sayac[ad]), katman, kimlik, b))

    def gez(nesne, donusum, kimlik):
        if isinstance(nesne, Rhino.DocObjects.InstanceObject):
            t = nesne.InstanceXform if donusum is None else donusum * nesne.InstanceXform
            for alt in nesne.InstanceDefinition.GetObjects():
                gez(alt, t, kimlik)
        else:
            ekle(nesne, donusum, kimlik)
    for nesne in gorunen_nesneler(belge):
        if yalniz is None or str(nesne.Id) in yalniz:
            gez(nesne, None, str(nesne.Id))
    return liste, atlanan


def uyar(ad, kalip):
    """Parça adı kalıba uyuyor mu? 'Vida' kalıbı 'Vida' ve 'Vida (2)' adlarına uyar; * ve ? kullanılabilir."""
    from fnmatch import fnmatchcase
    kok = ad.split(" (")[0]
    return kalip in (ad, kok) or fnmatchcase(ad, kalip) or fnmatchcase(kok, kalip)


def secilen_parcalar(kimlikler):
    """Seçilen nesnelerdeki kapalı katılar -> (adlar, kimlikler), aynı sırada"""
    P = [p for p in parcalari_oku(sc.doc)[0] if p.kimlik in kimlikler]
    if not P:
        mesaj("Seçimde kapalı katı yok.")
        raise Iptal()
    return [p.ad for p in P], [p.kimlik for p in P]


def hareketliler(parcalar, t):
    """Harekete katılan parçalar -> (sıra numaraları, modelde olmayan adlar). Kimliğiyle, parça yeniden çizildiyse adıyla tanınır."""
    oynar, eksik = set(), []
    kimlikler = t.get("kimlikler") or [None] * len(t["parcalar"])
    for ad, k in zip(t["parcalar"], kimlikler):
        b = set(i for i, p in enumerate(parcalar) if p.kimlik == k) or set(i for i, p in enumerate(parcalar) if uyar(p.ad, ad))
        oynar |= b
        if not b:
            eksik.append(ad)
    return sorted(oynar), eksik


def eksik_notu(eksik):
    return "Harekette adı geçen parça modelde yok: %s. Hesap kalan parçalarla yapılır." % ", ".join(eksik)


def atlanan_metni(atlanan):
    return ", ".join("%d %s" % (n, t) for t, n in sorted(atlanan.items(), key=lambda q: -q[1]))


# --- sonuçları modele yazma
def isaretleri_sil(belge, arac):
    """Bu aracın önceki sonuç nesnelerini ve boş kalan katmanlarını siler."""
    a = Rhino.DocObjects.ObjectEnumeratorSettings()
    a.HiddenObjects = a.LockedObjects = True
    for n in [n for n in belge.Objects.GetObjectList(a) if n.Attributes.GetUserString(IZ) == arac]:
        belge.Objects.Delete(n, True, True)
    for l in sorted((l for l in belge.Layers if not l.IsDeleted and l.GetUserString(IZ) == arac), key=lambda l: -l.FullPath.count("::")):
        if not belge.Objects.FindByLayer(l) and l.Index != belge.Layers.CurrentLayerIndex:
            belge.Layers.Purge(l.Index, True)


class Cizici(object):
    """Sonuçları 'Araç adı::alt katman' düzeninde, tek geri alma adımıyla modele ekler. Ölçüler mm gelir."""

    def __init__(self, belge, arac):
        self.belge, self.arac, self.kimlikler = belge, arac, []
        self.geri = rg.Transform.Scale(rg.Point3d.Origin, 1.0 / mm_carpani(belge))

    def __enter__(self):
        self.kayit = self.belge.BeginUndoRecord(self.arac)
        self.belge.Views.RedrawEnabled = False
        isaretleri_sil(self.belge, self.arac)
        self.ust, self.alt = None, {}
        return self

    def __exit__(self, *_):
        self.belge.Views.RedrawEnabled = True
        self.belge.EndUndoRecord(self.kayit)
        self.belge.Views.Redraw()

    def _katman(self, ad, ust, renk):
        yol = ad if ust is None else ust.FullPath + "::" + ad
        i = self.belge.Layers.FindByFullPath(yol, -1)
        if i < 0:
            l = Rhino.DocObjects.Layer()
            l.Name, l.Color = ad, System.Drawing.Color.FromArgb(*renk)
            if ust is not None:
                l.ParentLayerId = ust.Id
            l.SetUserString(IZ, self.arac)
            i = self.belge.Layers.Add(l)
        return self.belge.Layers[i]

    def ekle(self, geometri, katman, ad, renk):
        self.ust = self.ust or self._katman(self.arac, None, GRI)
        if katman not in self.alt:
            self.alt[katman] = self._katman(katman, self.ust, renk)
        oz = Rhino.DocObjects.ObjectAttributes()
        oz.LayerIndex, oz.Name = self.alt[katman].Index, ad
        oz.ObjectColor = System.Drawing.Color.FromArgb(*renk)
        oz.ColorSource = Rhino.DocObjects.ObjectColorSource.ColorFromObject
        oz.SetUserString(IZ, self.arac)
        if isinstance(geometri, rg.Point3d):
            geometri = rg.Point(geometri)
        g = geometri.Duplicate()
        g.Transform(self.geri)
        k = self.belge.Objects.Add(g, oz)
        if str(k) != "00000000-0000-0000-0000-000000000000":
            self.kimlikler.append(k)
        return k

    def etiket(self, metin, nokta, renk, katman="Etiket"):
        d = rg.TextDot(metin, nokta)
        d.FontHeight = 13
        return self.ekle(d, katman, metin, renk)


# --- Rhino'da seçim (pencere kapalıyken, komut satırından)
def nesne_sec(istek, en_az=1, secili=None):
    """Kullanıcıya nesne seçtirir -> [nesne kimliği]. Esc'de Iptal."""
    belge = sc.doc
    belge.Objects.UnselectAll()
    for k in secili or []:
        belge.Objects.Select(System.Guid(k))
    g = Rhino.Input.Custom.GetObject()
    g.SetCommandPrompt(istek)
    g.GeometryFilter = (Rhino.DocObjects.ObjectType.Brep | Rhino.DocObjects.ObjectType.Extrusion | Rhino.DocObjects.ObjectType.SubD
                        | Rhino.DocObjects.ObjectType.InstanceReference)
    g.SubObjectSelect = False
    g.GroupSelect = True
    g.EnablePreSelect(bool(secili), True)
    g.EnableUnselectObjectsOnExit(True)
    g.DeselectAllBeforePostSelect = False
    g.GetMultiple(en_az, 0)
    if g.CommandResult() != Rhino.Commands.Result.Success:
        raise Iptal()
    k = [str(g.Object(i).ObjectId) for i in range(g.ObjectCount)]
    belge.Objects.UnselectAll()
    belge.Views.Redraw()
    return k


def nokta_sec(istek, taban=None, bos_olur=False):
    """Kullanıcıya nokta seçtirir -> (x, y, z) mm. bos_olur ise Enter'da None döner."""
    c = mm_carpani(sc.doc)
    g = Rhino.Input.Custom.GetPoint()
    g.SetCommandPrompt(istek)
    if taban is not None:
        p = rg.Point3d(*[v / c for v in taban])
        g.SetBasePoint(p, True)
        g.DrawLineFromPoint(p, True)
    g.AcceptNothing(bos_olur)
    r = g.Get()
    if r == Rhino.Input.GetResult.Nothing and bos_olur:
        return None
    if g.CommandResult() != Rhino.Commands.Result.Success:
        raise Iptal()
    p = g.Point()
    return (p.X * c, p.Y * c, p.Z * c)


# --- uzun işler
def esc_basildi():
    """Rhino öndeyken Esc'ye basıldı mı? Script komut olarak çalışırken Rhino'nun Esc olayı gelmediği için tuşa doğrudan bakılır."""
    if os.name != "nt":
        return False
    u, surec_no = ctypes.windll.user32, ctypes.c_ulong()
    basildi = u.GetAsyncKeyState(27) & 0x8001          # basılı ya da son bakıştan beri basılmış
    u.GetWindowThreadProcessId(ctypes.c_void_p(u.GetForegroundWindow()), ctypes.byref(surec_no))
    return bool(basildi) and surec_no.value == os.getpid()


class Ilerleme(object):
    """Komut satırında ve durum çubuğunda ilerleme gösterir, Esc'ye basılınca işi keser."""

    def __init__(self, metin, toplam):
        self.metin, self.toplam, self.kes, self.son, self.yer = metin, max(1, int(toplam)), False, 0.0, 0
        self.ek, self.yazi = "", None      # ek: yüzde yerine yazılacak bilgi

    def _yaz(self, i):
        Rhino.UI.StatusBar.UpdateProgressMeter(int(i), True)
        # Rhino durum çubuğundaki göstergeyi dar pencerede çizmiyor; komut satırı her zaman görünür
        yazi = "%s: %s. Durdurmak için Esc" % (self.metin, self.ek or "%%%d" % (100 * i // self.toplam))
        if yazi != self.yazi:
            self.yazi = yazi
            Rhino.RhinoApp.SetCommandPrompt(yazi)
        Rhino.RhinoApp.Wait()

    def _esc(self, gonderen, e):
        self.kes = True

    def __enter__(self):
        Rhino.RhinoApp.EscapeKeyPressed += self._esc
        esc_basildi()                      # önceden basılmış Esc sayılmaz
        Rhino.UI.StatusBar.ShowProgressMeter(0, self.toplam, self.metin, True, True)
        self.onceki = Rhino.RhinoApp.CommandPrompt
        self._yaz(0)
        return self

    def __call__(self, i):
        if time.time() - self.son > 0.1 or i >= self.toplam:
            self.son = time.time()
            self.kes = esc_basildi() or self.kes
            self._yaz(min(i, self.toplam))
        if self.kes:
            t = time.time()
            while os.name == "nt" and ctypes.windll.user32.GetAsyncKeyState(27) & 0x8000 and time.time() - t < 3:
                time.sleep(0.02)           # tuş bırakılmadan dönülürse aynı Esc sıradaki pencereyi de kapatır
            Rhino.RhinoApp.Wait()
            raise Iptal()

    def __exit__(self, *_):
        Rhino.RhinoApp.EscapeKeyPressed -= self._esc
        Rhino.UI.StatusBar.HideProgressMeter()
        Rhino.RhinoApp.SetCommandPrompt(self.onceki)


# --- pencere parçaları (Eto). Python 3'te metin kendiliğinden etikete dönüşmez, o yüzden elle çevrilir.
if IN_RHINO:
    from Rhino.UI import EtoExtensions, RhinoEtoApp

    def renk_ver(rgb):
        return drawing.Color.FromArgb(*rgb)

    def etiket(metin="", kalin=False, boy=None, renk=None, en=None):
        l = forms.Label()
        l.Text = metin
        l.VerticalAlignment = forms.VerticalAlignment.Center
        if kalin or boy:
            l.Font = drawing.Font(l.Font.Family, boy or l.Font.Size, drawing.FontStyle.Bold if kalin else getattr(drawing.FontStyle, "None"))
        if renk:
            l.TextColor = renk_ver(renk)
        if en:                             # satır kaydıran etikette Eto boyu tek satır sanar, bu yüzden boy ölçülüp verilir
            l.Width, l.Wrap = en, forms.WrapMode.Word
            l.Height = int(math.ceil(l.Font.MeasureString(metin).Width * 1.06 / en)) * int(math.ceil(l.Font.LineHeight * 1.25)) + 6
        return l

    class SayiKutusu(object):
        """Virgülü de noktayı da ondalık kabul eden sayı kutusu. Yukarı ve aşağı ok tuşları değeri artırır, azaltır."""

        def __init__(self, deger, en_az, en_cok, hane, artis, en):
            self.en_az, self.en_cok, self.hane, self.artis, self.son, self.islem = float(en_az), float(en_cok), hane, float(artis), float(deger), None
            self.kutu = forms.TextBox()
            self.kutu.Width, self.kutu.TextAlignment = en, forms.TextAlignment.Right
            self.Value = deger
            self.kutu.LostFocus += lambda s, e: setattr(self, "Value", self.Value)
            self.kutu.TextChanged += lambda s, e: self.islem() if self.islem else None
            self.kutu.KeyDown += self._tus

        def _tus(self, gonderen, e):
            yon = {forms.Keys.Up: 1, forms.Keys.Down: -1}.get(e.Key)
            if yon:
                self.Value, e.Handled = self.Value + yon * self.artis, True

        @property
        def Value(self):
            try:
                self.son = min(self.en_cok, max(self.en_az, sayi_oku(self.kutu.Text)))
            except ValueError:
                pass                       # anlaşılmayan yazıda son geçerli değer kalır
            return self.son

        @Value.setter
        def Value(self, v):
            m = "%.*f" % (self.hane, min(self.en_cok, max(self.en_az, float(v))))
            self.kutu.Text = (m.rstrip("0").rstrip(".") if "." in m else m).replace(".", ",")

        @property
        def Enabled(self):
            return self.kutu.Enabled

        @Enabled.setter
        def Enabled(self, v):
            self.kutu.Enabled = v

    def sayi_kutusu(deger, en_az, en_cok, hane=0, artis=1.0, en=80):
        return SayiKutusu(deger, en_az, en_cok, hane, artis, en)

    def denetim(p):
        return etiket(p) if isinstance(p, str) else getattr(p, "kutu", p)

    def acilir(secenekler, secili=0, en=None):
        d = forms.DropDown()
        d.DataStore = [str(s) for s in secenekler]
        d.SelectedIndex = secili
        if en:
            d.Width = en
        return d

    def isaret_kutusu(metin, acik):
        k = forms.CheckBox()
        k.Text, k.Checked = metin, bool(acik)
        return k

    def metin_kutusu(metin, en=None):
        t = forms.TextBox()
        t.Text = metin or ""
        if en:
            t.Width = en
        return t

    def dugme(metin, islem, en=None):
        b = forms.Button()
        b.Text = metin
        b.Click += lambda s, e: islem()
        b.Width = en or max(90, 7 * len(metin) + 30)
        return b

    def satir(*parcalar):
        """Yan yana dizer; None esneyen boşluktur."""
        l = forms.StackLayout()
        l.Orientation, l.Spacing, l.VerticalContentAlignment = forms.Orientation.Horizontal, 6, forms.VerticalAlignment.Center
        for p in parcalar:
            if p is None:
                l.Items.Add(forms.StackLayoutItem(None, True))
            else:
                l.Items.Add(forms.StackLayoutItem(denetim(p)))
        return l

    def grup(baslik, satirlar):
        l = forms.DynamicLayout()
        l.Spacing = drawing.Size(8, 6)
        for s in satirlar:
            if isinstance(s, tuple):
                l.AddRow(*[denetim(p) for p in s])
            else:
                l.AddSeparateRow(denetim(s))
        g = forms.GroupBox()
        g.Text, g.Padding, g.Content = baslik, drawing.Padding(10, 8), l
        return g

    def tablo(sutunlar, satirlar, boy, secilince=None):
        """sutunlar: [(başlık, genişlik)], satirlar: [[metin, ...]]"""
        t = forms.GridView()
        t.Height, t.Width, t.GridLines = boy, sum(en for _, en in sutunlar) + 26, forms.GridLines.Horizontal
        for i, (baslik, en) in enumerate(sutunlar):
            s = forms.GridColumn()
            s.HeaderText, s.Width, s.DataCell, s.Resizable = baslik, en, forms.TextBoxCell(i), True
            t.Columns.Add(s)
        tablo_doldur(t, satirlar)
        if secilince:
            t.SelectionChanged += lambda s, e: secilince(t.SelectedRow) if t.SelectedRow >= 0 else None
        return t

    def tablo_doldur(t, satirlar):
        v = System.Collections.Generic.List[System.Object]()
        for s in satirlar:
            v.Add(forms.GridItem(System.Array[System.Object]([str(q) for q in s])))
        t.DataStore = v

    def mesaj(metin, baslik=None):
        forms.MessageBox.Show(RhinoEtoApp.MainWindowForDocument(sc.doc), metin, baslik or ARAC, forms.MessageBoxType.Information)

    class Pencere(object):
        """Açıkken model döndürülebilen pencere. Bir düğme bitir('...') der, goster() o metni döndürür.

        Eto penceresi türetilmez, içeride tutulur: Python 3'te iki kat türetilen .NET sınıfında Close(True) kayboluyor.
        """
        konum = None

        def __init__(self, baslik, sagda=False):
            self.dlg = forms.Dialog[bool]()
            self.dlg.Title, self.dlg.Padding, self.dlg.Resizable = baslik, drawing.Padding(12), False
            self.sonuc, self.sagda, self.odak = "iptal", sagda, None

        def yerlestir(self, satirlar, dugmeler, varsayilan, iptal):
            """dugmeler: soldan sağa düğmeler (None esneyen boşluk)"""
            l = forms.DynamicLayout()
            l.Spacing = drawing.Size(8, 8)
            for s in satirlar:
                l.AddRow(s)
            l.AddRow(satir(*dugmeler))
            self.dlg.Content, self.dlg.DefaultButton, self.dlg.AbortButton = l, varsayilan, iptal

        def bitir(self, sonuc):
            self.sonuc = sonuc
            self.dlg.Close(True)

        def _acilinca(self, gonderen, e):
            if self.sagda:
                p = RhinoEtoApp.MainWindowForDocument(sc.doc).Bounds
                self.dlg.Location = drawing.Point(int(max(p.X, p.Right - self.dlg.Width - 30)), int(p.Y + 150))
            elif type(self).konum is not None:
                self.dlg.Location = type(self).konum
            denetim(self.odak or self.dlg.DefaultButton).Focus()       # Enter ana düğmeye gitsin

        def goster(self):
            EtoExtensions.UseRhinoStyle(self.dlg)
            self.dlg.Shown += self._acilinca
            EtoExtensions.ShowSemiModal(self.dlg, sc.doc, RhinoEtoApp.MainWindowForDocument(sc.doc))
            type(self).konum = self.dlg.Location
            return self.sonuc


# --- görünüş
class Saydam(object):
    """Sonuç penceresi açıkken parçaları saydam gösterir, kapanınca eski görünüşe döner."""

    def __init__(self, belge):
        self.belge, self.eski = belge, {}
        self.kamera = [(v.ActiveViewport, Rhino.DocObjects.ViewportInfo(v.ActiveViewport)) for v in belge.Views]

    def kamerayi_geri_al(self):
        for vp, k in self.kamera:
            vp.SetViewProjection(k, True)
        self.belge.Views.Redraw()

    def ac(self, acik=True):
        for v in self.belge.Views:
            vp = v.ActiveViewport
            if acik:
                self.eski.setdefault(vp.Id, vp.DisplayMode)
                m = Rhino.Display.DisplayModeDescription.GetDisplayMode(Rhino.Display.DisplayModeDescription.GhostedId)
                if m is not None:
                    vp.DisplayMode = m
            elif vp.Id in self.eski:
                vp.DisplayMode = self.eski.pop(vp.Id)
        self.belge.Views.Redraw()


def yaklas(belge, kutu, pay=2.5):
    """Bütün görünüşleri mm cinsinden verilen kutuya yaklaştırır."""
    if not kutu.IsValid:
        return
    k = rg.BoundingBox(kutu.Min, kutu.Max)
    if pay:                                # pay 0 ise kutunun kendisi ekrana sığdırılır
        r = max(k.Diagonal.Length * pay / 2.0, 1.0)
        k = rg.BoundingBox(k.Center - rg.Vector3d(r, r, r), k.Center + rg.Vector3d(r, r, r))
    k.Transform(rg.Transform.Scale(rg.Point3d.Origin, 1.0 / mm_carpani(belge)))
    for v in belge.Views:
        v.ActiveViewport.ZoomBoundingBox(k)
    belge.Views.Redraw()


def hata_goster():
    """Beklenmeyen hatayı komut satırına ve bir pencereye yazar; model olduğu gibi kalır."""
    h = traceback.format_exc()
    print(h)
    mesaj("Beklenmeyen bir hata oldu, model değiştirilmedi.\n\n%s\n\nAyrıntı komut geçmişinde (F2)." % h.strip().splitlines()[-1])


# ---------------------------------------------------------------------------
# 1) HESAP
# ---------------------------------------------------------------------------

def yogunluk_bul(ad, katman, tablo):
    for m in (ad, ad.split(" (")[0], katman):
        if m in tablo:
            return float(tablo[m])
    for kalip, d in tablo.items():
        if kalip != "*" and (uyar(ad, kalip) or uyar(katman, kalip)):
            return float(d)
    return float(tablo.get("*", 1.24))


def basma_noktalari(katilar):
    """Yere basan noktalar [(x, y)] ve zeminin yüksekliği"""
    en_alt = min(b.GetBoundingBox(True).Min.Z for b in katilar)
    P = []
    for b in katilar:
        if b.GetBoundingBox(True).Min.Z > en_alt + TEMAS:
            continue
        for k in b.Edges:
            t = k.DivideByCount(72, True) or []
            P += [(q.X, q.Y) for q in (k.PointAt(v) for v in t) if q.Z <= en_alt + TEMAS]
        P += [(v.Location.X, v.Location.Y) for v in b.Vertices if v.Location.Z <= en_alt + TEMAS]
    return P, en_alt


def dis_cokgen(P):
    """Noktaları saran dışbükey çokgen (saat yönünün tersine)"""
    P = sorted(set((round(x, 4), round(y, 4)) for x, y in P))

    def yarim(noktalar):
        z = []
        for p in noktalar:
            while len(z) > 1 and (z[-1][0] - z[-2][0]) * (p[1] - z[-2][1]) - (z[-1][1] - z[-2][1]) * (p[0] - z[-2][0]) <= 1e-9:
                z.pop()
            z.append(p)
        return z[:-1]
    c = yarim(P) + yarim(P[::-1]) if len(P) > 2 else []
    if len(c) < 3:
        raise ValueError("Model yere bir alanla basmıyor. En alttaki parça tek noktaya ya da çizgiye oturuyorsa devrilme hesabı yapılamaz.")
    return c


def kenarlar(cokgen):
    """Her kenar için dışa bakan birim normal ve uzaklık: n·x = c"""
    K = []
    for (x0, y0), (x1, y1) in zip(cokgen, cokgen[1:] + cokgen[:1]):
        boy = math.hypot(x1 - x0, y1 - y0)
        n = ((y1 - y0) / boy, -(x1 - x0) / boy)
        K.append((n, n[0] * x0 + n[1] * y0))
    return K


def konum_hesabi(kutleler, K, taban_z, h, yuk):
    """kutleler: [(gram, merkez)]. En zayıf kenara göre devrilme sınırları"""
    M = sum(m for m, _ in kutleler)
    c = [sum(m * p[i] for m, p in kutleler) / M for i in range(3)]
    pay = [k - n[0] * c[0] - n[1] * c[1] for n, k in K]
    en = min(range(len(K)), key=lambda i: pay[i])
    r = dict(gram=M, merkez=c, kenar_payi=pay[en], kenar=en, yon=math.degrees(math.atan2(K[en][0][1], K[en][0][0])) % 360,
             egim=math.degrees(math.atan2(pay[en], c[2] - taban_z)), itme_N=M / 1000 * YER * pay[en] / h, yuk_g=None)
    if yuk is not None:
        disari = [(n[0] * yuk[0] + n[1] * yuk[1] - k, p) for (n, k), p in zip(K, pay)]
        sinir = [M * p / d for d, p in disari if d > 1e-6]
        r["yuk_g"] = max(0.0, min(sinir)) if sinir else None          # None: nokta tabanın üstünde, yük devirmez
    return r


def adimlar(t):
    return [t["bas"] + i * t["adim"] for i in range(max(1, int(math.floor((t["son"] - t["bas"]) / float(t["adim"]) + 1e-9)) + 1))]


def donusum(t, aci):
    return rg.Transform.Rotation(math.radians(aci), rg.Vector3d(*[float(v) for v in t["eksen"]]), rg.Point3d(*[float(v) for v in t["merkez"]]))


def hacimleri_olc(parcalar):
    for p in parcalar:
        v = rg.VolumeMassProperties.Compute(p.brep)
        p.cm3, p.merkez = abs(v.Volume) / 1000.0, v.Centroid


def gram(p, ayar):
    if p.ad in ayar["gram"]:
        return float(ayar["gram"][p.ad])
    return p.cm3 * yogunluk_bul(p.ad, p.katman, ayar["yogunluk"])


def hesapla(parcalar, ayar):
    """parcalar: hacmi ölçülmüş [Parca]. -> sonuç sözlüğü"""
    ayar = dict(VARSAYILAN, **ayar)
    P, taban_z = basma_noktalari([p.brep for p in parcalar])
    cokgen = dis_cokgen(P)
    K = kenarlar(cokgen)
    h = float(ayar["itme_yuksekligi"] or max(p.brep.GetBoundingBox(True).Max.Z for p in parcalar) - taban_z)
    t = ayar["hareket"]
    oynar, eksik = hareketliler(parcalar, t) if t else ([], [])
    if t and not oynar:
        raise ValueError("Dönen parça modelde yok (%s). Dönmeyi kaldır ya da yeniden tanımla." % ", ".join(eksik))
    kutleler = [(gram(p, ayar), p.merkez, i in oynar) for i, p in enumerate(parcalar)]
    if sum(m for m, _, _ in kutleler) <= 0:
        raise ValueError("Toplam ağırlık sıfır. En az bir parçaya yoğunluk ya da ağırlık ver.")
    S = []
    for aci in adimlar(t) if t else [0.0]:
        x = donusum(t, aci) if t else rg.Transform.Identity
        kutle = []
        for m, c, oynar in kutleler:
            q = rg.Point3d(c)
            if oynar:
                q.Transform(x)
            kutle.append((m, (q.X, q.Y, q.Z)))
        yuk = None
        if ayar["yuk_noktasi"]:
            q = rg.Point3d(*[float(v) for v in ayar["yuk_noktasi"]])
            q.Transform(x)
            yuk = (q.X, q.Y, q.Z)
        S.append(dict(konum_hesabi(kutle, K, taban_z, h, yuk), aci=aci, yuk=yuk))
    yuklu = [r for r in S if r["yuk_g"] is not None]
    en = min(S, key=lambda r: r["kenar_payi"])
    return dict(gram=en["gram"], itme_yuksekligi=h, taban_z=taban_z, taban=cokgen, en_kotu=en, en_az_yuk=min(yuklu, key=lambda r: r["yuk_g"]) if yuklu else None,
                eksik=eksik, adimlar=S, parcalar=[(p.ad, p.cm3, gram(p, ayar)) for p in parcalar], ayar=ayar)


def gereken_pay(s):
    """Karşılaştırma eğimini tutturmak için ağırlık merkezinin taban kenarına en az uzaklığı (mm)"""
    return (s["en_kotu"]["merkez"][2] - s["taban_z"]) * math.tan(math.radians(s["ayar"]["egim"]))


def ozet(s):
    """(başlık, renk)"""
    e, sinir = s["en_kotu"], s["ayar"]["egim"]
    if e["kenar_payi"] <= 0:
        return "Kendi ağırlığıyla devriliyor", KIRMIZI
    metin = "%s° eğilince devrilir" % sayi(e["egim"], 1)
    if not sinir:
        return metin, GRI
    return metin + (" (sınır %d°)" % sinir), YESIL if e["egim"] >= sinir else KIRMIZI


def satirlar(s):
    """Sonuç tablosu: [ölçü, değer, açıklama, modelde bakılacak yer]"""
    e, t, sinir = s["en_kotu"], s["ayar"]["hareket"], s["ayar"]["egim"]
    konum = " (en kötü konum: %g°, %d konum denendi)" % (e["aci"], len(s["adimlar"])) if t else ""
    S = [["Ağırlık", "%s g" % sayi(s["gram"], 0), "%d parçanın toplamı" % len(s["parcalar"]), "hepsi"],
         ["Ağırlık merkezi", "%s mm yukarıda" % sayi(e["merkez"][2] - s["taban_z"], 1), "En yakın taban kenarına %s mm%s" % (sayi(e["kenar_payi"], 1), konum), "merkez"]]
    if e["kenar_payi"] <= 0:
        return S + [["Devrilme", "kendi ağırlığıyla", "Ağırlık merkezi tabanın dışına çıkıyor", "kenar"]]
    ek = ""
    if sinir:
        g = gereken_pay(s)
        ek = "Sınır %d°. " % sinir + ("Sınırın üstünde" if e["egim"] >= sinir else "Sınır için kenar payı en az %s mm olmalı, şu an %s mm" % (sayi(g, 1), sayi(e["kenar_payi"], 1)))
    S += [["Devrilme eğimi", "%s°" % sayi(e["egim"], 1), ek or "Zemin bu kadar eğilince devrilir", "kenar"],
          ["Yandan itme", "%s N" % sayi(e["itme_N"], 2), "%s mm yükseklikten, yaklaşık %s g kuvvet" % (sayi(s["itme_yuksekligi"], 0), sayi(e["itme_N"] / YER * 1000, 0)), "itme"]]
    if s["ayar"]["yuk_noktasi"]:
        y = s["en_az_yuk"]
        S.append(["Yük noktası", "%s g" % sayi(y["yuk_g"], 0) if y else "sınırsız", ("Bundan ağırı devirir" + (" (%g°)" % y["aci"] if t else "")) if y else "Nokta tabanın üstünde, yük devirmez", "yuk"])
    return S


# ---------------------------------------------------------------------------
# 2) RAPOR VE MODELDEKİ İŞARETLER
# ---------------------------------------------------------------------------

def rapor_metni(model, s, atlanan):
    S = ["%s v%s: %s" % (buyuk(ARAC), SURUM, model), "", ozet(s)[0]]
    S += ["   %s: %s. %s" % (a, d, n) for a, d, n, _ in satirlar(s)]
    if s["ayar"]["egim"]:
        S.append("   Karşılaştırma: %s" % "; ".join("%s (%s)" % (m, k) for d, m, k in EGIMLER if d == s["ayar"]["egim"]))
    if s["eksik"]:
        S.append("   UYARI: " + eksik_notu(s["eksik"]))
    S += ["", "Parçalar:"] + ["   %s: %s cm³, %s g" % (a, sayi(v, 2), sayi(g, 1)) for a, v, g in s["parcalar"]]
    if atlanan:
        S.append("Atlanan nesneler (kapalı katı değil): " + atlanan_metni(atlanan))
    return "\n".join(S + ["", "Katı cisim hesabıdır: Zemin düz ve sert, itme yavaş kabul edilir. Kayma ve çarpma hesaba girmez.", NOT_METNI])


def rapor_yaz(kok, model, s, atlanan):
    metin_yaz(kok + "_devrilme_raporu.txt", rapor_metni(model, s, atlanan))
    csv_yaz(kok + "_devrilme_raporu.csv", [["Açı (°)", "Kenar payı (mm)", "Devrilme eğimi (°)", "Yandan itme (N)", "En çok yük (g)"]] + [
        [csv_sayi(r["aci"], 1), csv_sayi(r["kenar_payi"]), csv_sayi(r["egim"]), csv_sayi(r["itme_N"]), csv_sayi(r["yuk_g"], 1)] for r in s["adimlar"]])
    return kok + "_devrilme_raporu.txt"


def ok(uc, yon, boy, kalinlik):
    """Ucu 'uc' noktasında biten dolu ok"""
    yon = rg.Vector3d(yon)
    yon.Unitize()
    bas = boy * 0.35
    koni = rg.Cone(rg.Plane(uc, -yon), bas, kalinlik * 2.4).ToBrep(True)
    govde = rg.Cylinder(rg.Circle(rg.Plane(uc - yon * boy, yon), kalinlik), boy - bas).ToBrep(True, True)
    return [koni, govde]


def isaretle(belge, parcalar, s):
    """Taban alanı, ağırlık merkezi, devrilme kenarı, itme ve yük okları -> {yer: kutu}"""
    e, z, t = s["en_kotu"], s["taban_z"], s["ayar"]["hareket"]
    kutu = rg.BoundingBox.Empty
    for p in parcalar:
        kutu.Union(p.brep.GetBoundingBox(True))
    olcu = kutu.Diagonal.Length / 100.0
    C, yer = rg.Point3d(*e["merkez"]), {"hepsi": kutu}
    alt = rg.Point3d(C.X, C.Y, z)
    n = len(s["taban"])
    a, b = (rg.Point3d(s["taban"][i % n][0], s["taban"][i % n][1], z) for i in (e["kenar"], e["kenar"] + 1))
    yon = rg.Vector3d(math.cos(math.radians(e["yon"])), math.sin(math.radians(e["yon"])), 0)
    with Cizici(belge, ARAC) as c:
        cizgi = rg.Polyline([rg.Point3d(x, y, z) for x, y in s["taban"]] + [rg.Point3d(s["taban"][0][0], s["taban"][0][1], z)])
        c.ekle(cizgi.ToNurbsCurve(), "Taban", "Yere basan alan", YESIL)
        # Taban çok köşeliyse (daire gibi) tek kenar görünmez; devrilme kenarı en az 12 ölçü uzunluğunda çizilir.
        d, orta = b - a, a + (b - a) * 0.5
        d.Unitize()
        yari = max(a.DistanceTo(b) / 2.0, 6 * olcu)
        kenar = rg.Cylinder(rg.Circle(rg.Plane(orta - d * yari, d), 0.35 * olcu), 2 * yari).ToBrep(True, True)
        c.ekle(kenar, "Devrilme", "Devrilme kenarı", KIRMIZI)
        yer["kenar"] = kenar.GetBoundingBox(True)
        c.ekle(rg.Sphere(C, 1.4 * olcu).ToBrep(), "Ağırlık merkezi", "Ağırlık merkezi", TURUNCU)
        c.ekle(rg.LineCurve(C, alt), "Ağırlık merkezi", "Ağırlık merkezinin izdüşümü", TURUNCU)
        c.etiket("Ağırlık merkezi: %s mm yukarıda, kenara %s mm" % (sayi(C.Z - z, 1), sayi(e["kenar_payi"], 1)), C, TURUNCU)
        yer["merkez"] = rg.BoundingBox([C, alt])
        if e["kenar_payi"] > 0:
            H = rg.Point3d(C.X, C.Y, z + s["itme_yuksekligi"])
            for g in ok(H, yon, 14 * olcu, 0.45 * olcu):
                c.ekle(g, "Devrilme", "Yandan itme", KIRMIZI)
            c.etiket("%s N ile itilince devrilir" % sayi(e["itme_N"], 2), H - yon * 14 * olcu, KIRMIZI)
            c.etiket(ozet(s)[0], orta + yon * 3 * olcu, ozet(s)[1] if ozet(s)[1] != GRI else KIRMIZI)
            yer["itme"] = rg.BoundingBox([H, H - yon * 14 * olcu])
        y = s["en_az_yuk"]
        if y:
            Q = rg.Point3d(*y["yuk"])
            for g in ok(Q, rg.Vector3d(0, 0, -1), 12 * olcu, 0.45 * olcu):
                c.ekle(g, "Yük", "Yük noktası", KIRMIZI)
            c.etiket("En çok %s g" % sayi(y["yuk_g"], 0), Q + rg.Vector3d(0, 0, 13 * olcu), KIRMIZI)
            yer["yuk"] = rg.BoundingBox([Q, Q + rg.Vector3d(0, 0, 12 * olcu)])
        elif s["ayar"]["yuk_noktasi"]:
            yer["yuk"] = rg.BoundingBox([rg.Point3d(*e["yuk"]), alt])
        if t and abs(e["aci"]) > 1e-9:
            for i in hareketliler(parcalar, t)[0]:
                k = parcalar[i].brep.DuplicateBrep()
                k.Transform(donusum(t, e["aci"]))
                c.ekle(k, "En kötü konum", "%s, %g°" % (parcalar[i].ad, e["aci"]), TURUNCU)
    return yer


# ---------------------------------------------------------------------------
# 3) PENCERELER
# ---------------------------------------------------------------------------

if IN_RHINO:
    OZEL_Y, OZEL_G = "Özel yoğunluk (g/cm³)", "Tartılan ağırlık (g)"

    class AyarPenceresi(Pencere):
        SUTUN = [("Parça", 150), ("Hacim (cm³)", 90), ("Malzeme", 110), ("Yoğunluk", 80), ("Ağırlık (g)", 90)]

        def __init__(self, d, parcalar, atlanan):
            super().__init__("%s v%s – Kaç derecede, kaç newtonla devrilir?" % (ARAC, SURUM))
            self.d, self.parcalar, self.doluyor = d, parcalar, False
            self.t = tablo(self.SUTUN, [], 200)
            self.t.AllowMultipleSelection = True
            self.malzeme = acilir(["%s (%s)" % (m, sayi(y)) for m, y, _ in MALZEME] + [OZEL_Y, OZEL_G], 0, 190)
            self.deger = sayi_kutusu(MALZEME[0][1], 0, 100000, 2, 0.05, 90)
            self.malzeme.SelectedIndexChanged += lambda s, e: self._malzeme_degisti()
            g1 = [self.t, satir("Seçili satırlar:", self.malzeme, self.deger, dugme("Uygula", self._uygula), dugme("Tümünü seç", lambda: self.t.SelectAll())),
                  etiket("Dolgulu baskı için dilimleyicinin verdiği gramı 'Tartılan ağırlık' olarak yaz. Alüminyum, çelik, cam ve ahşap değerleri tipiktir.", renk=GRI, en=540)]
            if atlanan:
                g1.append(etiket("Atlanacak: %s. Yalnız kapalı katılar tartılır." % atlanan_metni(atlanan), renk=TURUNCU, en=540))
            if birim_notu(sc.doc):
                g1.append(etiket(birim_notu(sc.doc), renk=TURUNCU, en=540))
            self.h = sayi_kutusu(d["itme_yuksekligi"] or 0, 0, 100000, 0, 10)
            y = d["yuk_noktasi"]
            yazi = "x %s, y %s, z %s mm" % tuple(sayi(v, 0) for v in y) if y else "Yok"
            g2 = [satir("İtme yüksekliği (mm)", self.h, etiket("0 yazılırsa en üst nokta alınır", renk=GRI)),
                  satir("Yük noktası:", yazi, None, dugme("Modelden göster…", lambda: self.bitir("yuk")), dugme("Kaldır", lambda: self._kaldir("yuk_noktasi")))]
            t = d["hareket"]
            g3 = [satir(etiket(", ".join(t["parcalar"]) if t else "Yok", en=280), None, dugme("Dönme tanımla…", lambda: self.bitir("dondur")), dugme("Kaldır", lambda: self._kaldir("hareket")))]
            self.aci = [sayi_kutusu(t[k], -3600, 3600, 1, 5, 80) for k in ("bas", "son", "adim")] if t else []
            if t:
                self.aci[2].en_az = 0.1
                g3.append(satir("Başlangıç", self.aci[0], "Bitiş", self.aci[1], "Adım", self.aci[2], etiket("derece", renk=GRI)))
                if hareketliler(parcalar, t)[1]:
                    g3.append(etiket(eksik_notu(hareketliler(parcalar, t)[1]), renk=TURUNCU, en=540))
            self.egim = acilir(["%s%s" % (m, "  (%s)" % k if k else "") for _, m, k in EGIMLER], [i for i, q in enumerate(EGIMLER) if q[0] == d["egim"]][0] if d["egim"] in [q[0] for q in EGIMLER] else 0, 430)
            tamam, vazgec = dugme("Testi çalıştır", lambda: self.bitir("calistir")), dugme("İptal", lambda: self.bitir("iptal"))
            self.yerlestir([grup("Parçalar ve ağırlıkları", g1), grup("Yükler", g2), grup("Dönen parçalar (isteğe bağlı)", g3),
                            grup("Karşılaştırma: eğik düzlemde devrilmemesi istenen açı", [satir(self.egim)]), etiket(NOT_METNI, renk=GRI)], [None, tamam, vazgec], tamam, vazgec)
            self._doldur()
            if parcalar:
                self.t.SelectedRow = 0

        def _doldur(self):
            S = []
            for p in self.parcalar:
                if p.ad in self.d["gram"]:
                    m, y = "tartıldı", "–"
                else:
                    v = yogunluk_bul(p.ad, p.katman, self.d["yogunluk"])
                    m, y = ([q[0] for q in MALZEME if abs(q[1] - v) < 1e-9] or ["özel"])[0], sayi(v)
                S.append([p.ad, sayi(p.cm3), m, y, sayi(gram(p, self.d), 1)])
            tablo_doldur(self.t, S)

        def _malzeme_degisti(self):
            i = self.malzeme.SelectedIndex
            self.deger.Enabled = i >= len(MALZEME)
            if i < len(MALZEME):
                self.deger.Value = MALZEME[i][1]

        def _uygula(self):
            secili = [i for i in self.t.SelectedRows]
            for i in secili:
                ad = self.parcalar[i].ad
                self.d["gram"].pop(ad, None)
                if self.malzeme.SelectedIndex == len(MALZEME) + 1:
                    self.d["gram"][ad] = float(self.deger.Value)
                else:
                    self.d["yogunluk"][ad] = float(self.deger.Value)
            self._doldur()
            self.t.SelectedRows = System.Array[System.Int32](secili)

        def _kaldir(self, ne):
            self.d[ne] = None
            self.bitir("yenile")

        def oku(self):
            self.d["itme_yuksekligi"] = float(self.h.Value)
            self.d["egim"] = EGIMLER[self.egim.SelectedIndex][0]
            if self.d["hareket"] and self.aci:
                self.d["hareket"].update(zip(("bas", "son", "adim"), (float(k.Value) for k in self.aci)))

    class SonucPenceresi(Pencere):
        def __init__(self, belge, s, yer, rapor, saydam):
            super().__init__("%s – Sonuç" % ARAC, sagda=True)
            metin, renk = ozet(s)
            self.s, self.baslik, self.satir = s, etiket(metin, True, 15, renk if renk != GRI else None), satirlar(s)
            self.t = tablo([("Ölçü", 120), ("Değer", 130), ("Açıklama", 420)], [q[:3] for q in self.satir], 175,
                           lambda i: yaklas(belge, yer.get(self.satir[i][3], yer["hepsi"]), 0 if self.satir[i][3] == "hepsi" else 3.0))
            k = isaret_kutusu("Parçaları saydam göster", True)
            k.CheckedChanged += lambda g, e: saydam.ac(bool(k.Checked))
            kapat, sil = dugme("Kapat", lambda: self.bitir("kapat")), dugme("İşaretleri sil ve kapat", lambda: self.bitir("sil"))
            uyari = [etiket("Uyarı: " + eksik_notu(s["eksik"]), renk=TURUNCU, en=670)] if s["eksik"] else []
            self.yerlestir([self.baslik, self.t] + uyari + [k, etiket("Zemin düz ve sert, itme yavaş kabul edilir. Kayma ve çarpma hesaba girmez.", renk=GRI), etiket(NOT_METNI, renk=GRI)],
                           [dugme("Raporu aç", lambda: System.Diagnostics.Process.Start("notepad.exe", '"%s"' % rapor)), None, sil, kapat], kapat, kapat)


# ---------------------------------------------------------------------------
# 4) ÇALIŞTIRMA
# ---------------------------------------------------------------------------

def donme_sor():
    adlar, kimlik = secilen_parcalar(nesne_sec("Dönen parçaları seç, sonra Enter'a bas"))
    a = nokta_sec("Dönme ekseninin üstünde bir nokta göster")
    b = nokta_sec("Eksenin ikinci noktasını göster (Enter: düşey eksen)", a, True)
    return dict(parcalar=adlar, kimlikler=kimlik, merkez=a, eksen=(0, 0, 1) if b is None else [q - p for p, q in zip(a, b)], bas=0.0, son=355.0, adim=5.0)


def calistir():
    belge = sc.doc
    kok, degismis = cikti_kok(belge), belge.Modified
    d = json.loads(json.dumps(dict(VARSAYILAN, **ayar_oku(belge, kok + "_devrilme.json"))))
    parcalar, atlanan = parcalari_oku(belge)
    if not parcalar:
        mesaj("Görünen kapalı katı yok. Ağırlık hesabı için parçalar kapalı katı olmalı.")
        return
    hacimleri_olc(parcalar)
    parcalar.sort(key=lambda p: -p.cm3)
    while True:
        p = AyarPenceresi(d, parcalar, atlanan)
        secim = p.goster()
        p.oku()
        if secim == "iptal":
            print("%s: iptal edildi." % ARAC)
            return
        try:
            if secim == "yuk":
                d["yuk_noktasi"] = nokta_sec("Yükün konacağı ya da asılacağı noktayı göster")
            elif secim == "dondur":
                d["hareket"] = donme_sor()
        except Iptal:
            continue
        if secim != "calistir":
            continue
        try:
            s = hesapla(parcalar, d)
            break
        except ValueError as h:
            mesaj(str(h))
    ayar_yaz(belge, kok + "_devrilme.json", d)
    model = os.path.basename(belge.Path) if belge.Path else "adsız model"
    rapor = rapor_yaz(kok, model, s, atlanan)
    saydam = Saydam(belge)
    saydam.ac()
    try:
        secim = SonucPenceresi(belge, s, isaretle(belge, parcalar, s), rapor, saydam).goster()
    finally:
        saydam.ac(False)
    if secim == "sil":
        isaretleri_sil(belge, ARAC)
        saydam.kamerayi_geri_al()
        belge.Modified = degismis
    print("=" * 60)
    print(rapor_metni(model, s, atlanan))
    print("Rapor: " + rapor)
    print("=" * 60)


if __name__ == "__main__" and IN_RHINO:
    try:
        calistir()
    except Exception:
        hata_goster()
