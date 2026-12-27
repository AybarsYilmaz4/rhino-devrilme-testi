# Devrilme Testi (Rhino 8)

**Ayakta duran tasarım kaç derece eğilince, kaç newtonla itilince, ucuna kaç gram konunca devrilir? Cevabı Rhino modelinden bulan araç.**

*Tip-over check for Rhino 8 (Python 3): centre of mass, tilt angle, push force and maximum load at a point, for the worst position of a rotating part. English summary at the bottom.*

![Devrilme Testi](gorseller/ana.png)

---

## Ne işe yarar?

Lamba, stant ya da ekran ayağında taban ölçüsü çoğu zaman göz kararı seçilir. Devrilme Testi ağırlık merkezini modelden bulur ve tabanın yetip yetmediğini sayıyla gösterir:

1. **DevrilmeTesti yazarsın.** Araç her parçanın hacmini ölçer.
2. **Malzemeyi seçersin.** Satırları seçip malzemeyi ya da tartılan ağırlığı yazarsın. Az dolgulu baskıda dilimleyicinin verdiği gramı yazmak daha doğrudur.
3. **Yükü ve dönen parçaları gösterirsin.** İtme yüksekliğini yazar, yükün konacağı noktayı modelde seçersin. Dönen kol varsa bütün konumları denenir.
4. **“Testi çalıştır”a basarsın.** Devrilme eğimi, itme sınırı ve en çok yük yazılır. Ağırlık merkezi, devrilme kenarı ve oklar modelin üstünde görünür.

Parçalara dokunulmaz. İşaretler `Devrilme Testi` katmanına eklenir ve tek bir **Ctrl+Z** hepsini geri alır.

| Ayar penceresi | Sonuç penceresi |
|---|---|
| ![Ayar penceresi](gorseller/ayar.png) | ![Sonuç penceresi](gorseller/sonuc.png) |

## Örnek: masa lambası

Örnek model kollu bir masa lambası. Araçlar için hazırlandı. İlk sürümdeki (`lamba_1`) hatalar, aracın ne bulduğu görülsün diye bilerek kondu. İkinci sürüm (`lamba_2`) düzeltilmiş hâli.

|  | `lamba_1` (taban Ø120 mm) | `lamba_2` (taban Ø160 mm) |
|---|---|---|
| Toplam ağırlık | 1.124 g | 1.810 g |
| Ağırlık merkezinin kenara uzaklığı | 31,8 mm | 62,4 mm |
| Devrilme eğimi | 27,8° | **58,1°** |
| Yandan itme (240 mm yükseklikte) | 1,46 N | **4,62 N** |
| Kolun ucuna konabilen yük | 163 g | **566 g** |

Kol 72 konumda denendi, tabloda en kötü konum yazıyor.

## Nasıl karar veriyor?

| Konu | Kural | Kaynak |
|---|---|---|
| Yere basan alan | En alt noktadan 0,05 mm'ye kadar olan yerler yere basar. Bunları saran çokgenin en zayıf kenarı aranır. |  |
| Devrilme eğimi | tan(eğim) = kenara uzaklık / ağırlık merkezinin yüksekliği | statik |
| Yandan itme | ağırlık × kenara uzaklık / itme yüksekliği | statik |
| Yük noktası | ağırlık × kenara uzaklık / yükün kenardan taşan uzaklığı | statik |
| Karşılaştırma açısı | Taşınabilir lamba 6°, elektrikli ev aleti 10°, ısıtıcılı ev aleti 15° | Hindistan standartları: IS 10322 Bölüm 5/4:1987 madde 6.4 ve IS 302-1:2008 madde 20.1 |
| Yoğunluk | PLA 1,24, PETG 1,25, ABS 1,05 g/cm³. Metal, cam ve ahşap değerleri tipiktir. | Bambu Lab veri sayfaları, ötekiler `[VARSAYILAN]` |

`[VARSAYILAN]` yazan değerler kaynaktan alınmadı. Bunlar başlangıç değeridir ve kodda da böyle işaretlidir.

### Neye bakmıyor?

- Zemini düz ve sert, itmeyi yavaş kabul eder. Kayma ve çarpma hesaba girmez.
- Karşılaştırma açısı yalnız bir ölçüttür, belge ya da onay yerine geçmez.

> ⚠️ **Ön kontrol, mühendislik doğrulamasının yerine geçmez.** Araç, tasarımı mühendise göndermeden önce göze çarpmayan sorunları bulmak içindir.

## Kurulum ve kullanım

Gereken: **Rhino 8** (Windows). Rhino 8'in kendi Python 3'ü kullanılır, ayrıca bir şey kurmak gerekmez. Araç 8.38 sürümünde denendi, daha eski bir 8 sürümün varsa önce Rhino'yu güncelle.

1. Bu depoyu indir: **Code → Download ZIP**, sonra bir klasöre çıkar.
2. Rhino'nun komut satırına bir kez şunu yaz (yolu kendi klasörüne göre düzelt):
   ```
   _-RunPythonScript "C:\...\rhino-devrilme-testi-main\kurulum.py"
   ```
   Bu komut Rhino'ya **`DevrilmeTesti`** adında bir kısayol ekler.
3. Bundan sonra komut satırına **`DevrilmeTesti`** yazman yeterli. Ayar penceresi açılır.

Denemek için `ornek` klasöründeki bir modeli aç. Örneklerin ayarları hazır, doğrudan çalıştırabilirsin.

- Rapor (`.txt` ve `.csv`) ve ayarlar (`.json`) modelin yanına yazılır. Model henüz kaydedilmemişse `Belgeler\RhinoTestleri` klasörü kullanılır. Aynı modelde araç yeniden açılınca son ayarlar gelir.
- Parça adı nesnenin adından, nesnenin adı yoksa katmanın adından alınır. Nesnelere ad vermek raporu okunur yapar.
- Klasörü taşırsan 2. adımı yinele. Kaldırmak için Rhino'da **Options → Aliases** listesinden `DevrilmeTesti` satırını, sonra klasörü sil.

## Proje yapısı

```
devrilme_testi.py   Araç: hesap + Eto penceresi
kurulum.py          'DevrilmeTesti' kısayolunu ekler
testler/sinama.py   Cevabı bilinen örneklerle sınama (Rhino'da çalışır)
ornek/              Örnek masa lambası (iki sürüm) ve ayarları
gorseller/          Ekran görüntüleri
kilavuz.pdf         Resimli kullanım kılavuzu
```

## Nasıl test edildi?

- **18 karşılaştırma.** Cevabı elle bulunan küp, dört ayaklı masa, dönen ağırlık, disk, tabanın dışına taşan kol ve inç birimli model. 18'i de doğru çıktı.
- **Gerçek kullanım.** ZIP dosyası, adında boşluk ve Türkçe harf olan bir klasöre çıkarıldı. Kurulum, kısayol, ayar penceresi ve sonuç penceresi Rhino 8.38'de sırayla denendi.
- **Geri alma.** Tek bir Undo, eklenen bütün işaretleri ve katmanı kaldırıyor.

Denemelerde bulunan ve düzeltilen hatalar:

- Ayar penceresinde Enter testi başlatmıyor, tabloda satır değiştiriyordu. Pencere artık ana düğme seçili açılıyor.
- Hareketli parça modelde yoksa araç sessiz kalıyordu. Artık hangi parçanın eksik olduğunu yazıyor.

Sınamayı kendin çalıştırmak için Rhino'nun komut satırına `_-RunPythonScript "C:\...\rhino-devrilme-testi-main\testler\sinama.py"` yaz. Açık modeline dokunmaz, geçici ve görünmeyen bir belge kullanır.

## Geliştirme notu

Bu testi kendi projelerimi kontrol etmek için **yapay zekâ destekli bir iş akışıyla (Claude Code)** Python'da yazdım. Bu depodaki sürüm, onun herkesin Rhino'da pencereden kullanabileceği hâli. Projelerime ait tasarım dosyası ya da veri içermiyor.

Yedi araçlık serinin öteki parçaları: [Montaj Testi](https://github.com/AybarsYilmaz4/rhino-montaj-testi), [Dayanım Testi](https://github.com/AybarsYilmaz4/rhino-dayanim-testi), [Baskı Testi](https://github.com/AybarsYilmaz4/rhino-baski-testi), [Tolerans Testi](https://github.com/AybarsYilmaz4/rhino-tolerans-testi), [Teslim Kontrolü](https://github.com/AybarsYilmaz4/rhino-teslim-kontrolu), [Model Dökümü](https://github.com/AybarsYilmaz4/rhino-model-dokumu). Hepsi bir arada: [rhino-tasarim-testleri](https://github.com/AybarsYilmaz4/rhino-tasarim-testleri).

**Aybars Yılmaz**, Endüstriyel Tasarım (İstanbul Beykent Üniversitesi)

Lisans: [MIT](LICENSE)

---

### English summary

A Rhino 8 (CPython 3) tool with an Eto dialog for free-standing products. It computes the mass, the centre of mass and the support polygon from the model, then reports the tilt angle, the sideways push and the point load at which the product tips over. A rotating arm is tested in every position and the worst one is reported. Comparison angles come from published standards (IS 10322 Part 5/4 and IS 302-1). Verified with 18 cases that have known answers. This is a preliminary check and does not replace engineering validation. The interface and reports are in Turkish. Install by running `kurulum.py` once, then type `DevrilmeTesti` in Rhino. MIT licensed.
