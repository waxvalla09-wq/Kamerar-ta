# Kamera Rota (Android)

Haritada nereye gideceğini seçersin. Uygulama konumundan oraya rota çizer, güzergah üzerindeki herkese açık canlı kameraları bulur ve hepsini canlı gösterir.

## Özellikler
- **Rota:** Konumundan (ya da seçtiğin bir başlangıçtan) hedefe araç, yürüyüş veya bisiklet rotası çizer ve alternatif rotaları gösterir. Her alternatifte kaç kamera olduğunu da yazar.
- **Güzergahtaki kameralar:** Rotaya en fazla X metre uzaklıktaki (varsayılan 200 m) kameraları yol sırasına göre listeler. Her kamera için kaç km sonra geleceğini ve yola uzaklığını gösterir.
- **Tümünü canlı izle:** Kameraları ızgara görünümünde aynı anda oynatır. Aynı anda kaç yayın açılacağı ayarlanabilir (mobil veriyi korumak için).
- **Sürüş modu:** GPS ile seni takip eder ve sıradaki kamerayı mesafesiyle birlikte otomatik olarak canlı açar. Rotadan çıkarsan rotayı yeniden hesaplar.
- **Tüm kameralar:** 📷 düğmesi bilinen bütün kameraları haritada gösterir.
- **Kendi kameranı ekle:** Haritaya uzun bas, sonra "Buraya kamera ekle"yi seç. HLS (.m3u8), MJPEG, fotoğraf (.jpg), web sayfası ve YouTube yayınları desteklenir. Eklediğin kameraları JSON olarak dışa ve içe aktarabilirsin.
- **Google Haritalar'a aktarma:** Navigasyonu Google Haritalar'da başlatabilirsin.

## Kamera kaynakları
| Kaynak | Ne sağlar |
|---|---|
| Yerleşik liste | İBB'nin hls.ibb.gov.tr üzerinden yayınladığı turistik kameralar (konumlar yaklaşıktır) |
| OpenTrafficCamMap | Açık, MIT lisanslı trafik kamerası veritabanı. Ülke kodu Ayarlar'dan değiştirilebilir (TUR, USA, GBR…) |
| OpenStreetMap | Rota boyunca `contact:webcam` etiketi olan noktalar (Overpass API ile) |
| Ek kaynaklar | Ayarlar'a eklediğin herhangi bir JSON veya GeoJSON adresi |

Ek kaynak biçimi:
```json
[{"name":"Köprü girişi","lat":41.04,"lon":29.03,"url":"https://…/playlist.m3u8","type":"hls"}]
```
`type` boş bırakılırsa adresten tahmin edilir. İsteğe bağlı `referer` alanı yayın sunucusuna gönderilir.

> KVKK 23 Haziran 2026'da bir duyuru yayınladı. Bu duyurudan sonra birçok belediye turistik canlı yayınlarını kapattı, o yüzden bazı kameralar "yayın yok" görünebilir. Uygulama kayıt yapmaz, yalnızca yayıncının herkese açık yayınını gösterir.

## APK nasıl yapılır

### Yol 1: Android Studio (bilgisayarda)
1. Klasörü Android Studio'da aç (File > Open). Gradle senkronizasyonu kendiliğinden başlar.
2. Telefonu USB ile bağla (geliştirici seçenekleri ve USB hata ayıklama açık olmalı), sonra ▶ Run düğmesine bas.
   APK dosyası istersen Build > Build APK(s) menüsünü kullan. Dosya `app/build/outputs/apk/` altına çıkar.

### Yol 2: GitHub (bilgisayar gerekmez)
1. Bu klasörü bir GitHub deposuna yükle.
2. **Actions** sekmesinde "APK derle" iş akışı kendiliğinden çalışır.
3. İş bitince **Artifacts** bölümünden `KameraRota-apk` dosyasını indir, telefonda aç ve kur. Telefon izin isterse "bilinmeyen kaynaklara izin ver"i aç.

Derleme sırasında harita (Leaflet) ve video oynatıcı (hls.js) kütüphaneleri uygulamanın içine indirilir. İndirme olmazsa uygulama bunları açılışta internetten yükler.

## Teknik not
Arayüz `app/src/main/assets/www` klasöründe (HTML/JS). `MainActivity.kt` bu klasörü bir WebView içinde açar. Uygulama içinde yerel bir proxy de var (`/proxy?u=`): kamera listeleri, rota ve HLS yayınları telefonun kendisi üzerinden alınır, böylece tarayıcıların CORS engeline takılmaz. `.m3u8` listelerindeki adresler de bu proxy'ye yönlenecek şekilde yeniden yazılır.

Kullanılan ücretsiz servisler: OpenStreetMap harita karoları, OSRM rota sunucusu, Nominatim adres arama ve Overpass API. Hepsi adil kullanım kurallarına tabidir; kişisel kullanım için uygundur.
