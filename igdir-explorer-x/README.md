# İĞDIR-EXPLORER X

*Beyond Navigation. Towards Autonomous Discovery.*

![İĞDIR-EXPLORER X rover'ının dijital ikizi](backend/igdir/data/figures/hero-genis.jpg)

Altı tekerlekli bir keşif rover'ını tasarımdan göreve kadar tek yerden yürüten platform. 3B laboratuvar, dijital ikiz, kamera simülasyonu, MERAK-5 karar motoru, malzeme listesi, üretim kılavuzu, ROS 2 yazılımı, canlı operasyon ekranı ve belgeler aynı uygulamadadır.

> **Rover henüz üretilmedi.** Yazılımı simülasyonda, Gazebo'da, sanal kartla ve ESP32 öykünücüsünde denendi. Gerçek kartta ve gerçek rover'da denenmedi. Gerçek donanımdan gelmeyen her veri ekranda DEMO / SIMULATION olarak işaretlidir.

## Kurulum

[Python](https://www.python.org/downloads) 3.12 ve [Node.js](https://nodejs.org) 22.22 ya da yenisi gerekir. Bu klasörde:

```bash
python3 yonet.py kur       # paketleri kurar, arayüzü derler, ilk parolayı sorar
python3 yonet.py baslat    # http://127.0.0.1:8000
```

Windows'ta `python3` yerine `py` yazın. Projeyi güncelleyince `kur` komutunu yeniden çalıştırın, ayarlarınız ve verileriniz yerinde kalır. Bütün komutlar: `python3 yonet.py`

### Docker ile

```bash
cp .env.example .env       # IGDIR_ADMIN_PASSWORD satırına ilk parolayı yazın
docker compose up -d       # http://127.0.0.1:8000
```

İki yol da Linux'ta denendi. Windows ve macOS 15 (Apple silicon) için bütün paketler hazır bulunuyor, ama platform oralarda denenmedi.

3B sahneler ekran kartı ister. Tarayıcıda donanım hızlandırma kapalıysa çalışır ama yavaşlar. Durumu **Sistem** sayfası gösterir.

## Parola

Parola kodda, bu dosyada ve arayüzde yazmaz. İlk parolayı siz belirlersiniz.

1. Sunucu ilk parolayı `IGDIR_ADMIN_PASSWORD` ortam değişkeninden okur. `yonet.py kur` bunu sizin için `.env` dosyasına yazar. Bu dosya git'e ve Docker imajına girmez.
2. İlk açılışta parolanın Argon2id özeti veritabanına yazılır. Bundan sonra yalnız özet kullanılır.
3. Girişten sonra **Sistem** sayfasından parolayı değiştirin ve `.env` dosyasındaki `IGDIR_ADMIN_PASSWORD` satırını silin.

| Ne yapmak istiyorsunuz | Komut |
|---|---|
| Unutulan parolayı değiştirmek | `python3 yonet.py parola` |
| Aynısı, Docker'da | `docker compose run --rm platform python -m igdir.cli set-password` |
| Parolayı dosyadan yönetmek | `python3 yonet.py parola-ozeti`, çıkan özet tek tırnak içinde `IGDIR_ADMIN_PASSWORD_HASH` değerine |

Parola sunucuda denetlenir. Beş hatalı denemeden sonra o adres 30 saniye kilitlenir, süre her hatada ikiye katlanır ve 15 dakikaya kadar çıkar. Oturum 30 dakika işlem yapılmazsa, en geç 12 saatte kapanır ve parola yeniden istenir. Demo kipinde de aynısı geçerlidir.

## Ayarlar

`.env` dosyasında durur, değişince sunucu yeniden başlatılır. Şimdiki değerleri **Sistem** sayfası gösterir.

| Ayar | Varsayılan | Ne işe yarar |
|---|---|---|
| `IGDIR_ADMIN_PASSWORD` | yok | İlk kurulum parolası, en az 10 karakter |
| `IGDIR_ADMIN_PASSWORD_HASH` | yok | Parola yerine hazır Argon2id özeti |
| `IGDIR_SESSION_IDLE_MINUTES` | 30 | İşlem yapılmayınca oturumun kapanma süresi |
| `IGDIR_SESSION_MAX_HOURS` | 12 | Oturumun en uzun süresi |
| `IGDIR_COOKIE_SECURE` | false | Çerez yalnız HTTPS ile gönderilir |
| `IGDIR_TRUST_PROXY` | false | İstemci adresi vekil sunucunun başlığından okunur |
| `IGDIR_ROSBRIDGE_URL` | ws://127.0.0.1:9090 | Rover'ın adresi. Sistem sayfasından girilen adres bunun yerine geçer |
| `IGDIR_ALLOW_HARDWARE_COMMANDS` | false | Gerçek motorlara komut gönderilmesi |
| `IGDIR_USB_CAMERA_ENABLED` | true | Bu bilgisayara takılı kameraların kullanılması |
| `IGDIR_CODE_RUNNER_ENABLED` | true | Yazılım Merkezi'nde betik ve taslak çalıştırma |
| `IGDIR_CODE_RUNNER_TIMEOUT_S` | 60 | Bir betiğin kullanabileceği işlemci süresi |
| `IGDIR_PRICE_CHECK_ENABLED` | true | Malzeme sayfasından satıcı sayfalarının okunması |
| `IGDIR_DATA_DIR` | backend/var | Veritabanının klasörü |

Betik çalıştırıcı kazayla dosya silmeyi, ağa çıkmayı ve sonsuz döngüyü önler. **Kötü niyetli koda karşı bir koruma değildir.** Platforma güvenmediğiniz kişiler de girecekse `IGDIR_CODE_RUNNER_ENABLED=false` yapın.

## HTTPS

Platform kendi bilgisayarınızda çalışıyorsa HTTP yeterlidir. Başka bilgisayarlardan açılacaksa HTTPS kullanın, yoksa parola ağda açık gider.

**Docker ile.** `.env` dosyasına ekleyin. Adres, bu bilgisayarın ağdaki adresi ya da alan adınızdır:

```bash
IGDIR_SITE=192.168.1.20
IGDIR_COOKIE_SECURE=true
IGDIR_TRUST_PROXY=true
```

```bash
docker compose --profile https up -d       # https://192.168.1.20
```

İnternette görünen bir alan adı için sertifika kendiliğinden alınır. Yerel adreslerde sertifikayı bu bilgisayar üretir ve tarayıcı ilk açılışta uyarır. Uyarıyı kaldırmak için kök sertifikayı alıp bağlanacak bilgisayarda güvenilenlere ekleyin:

```bash
docker compose cp https:/data/caddy/pki/authorities/local/root.crt .
```

**Docker olmadan.** Sertifikanız varsa ya da [mkcert](https://github.com/FiloSottile/mkcert) ile ürettiyseniz:

```bash
python3 yonet.py baslat --ag --sertifika sertifika.pem --anahtar anahtar.pem
```

nginx gibi başka bir vekil sunucu kullanıyorsanız `Host`, `X-Forwarded-For` ve `X-Forwarded-Proto` başlıklarını ve WebSocket bağlantısını iletmesi gerekir.

## Yedek

**Sistem** sayfasındaki "Yedeği indir" düğmesi görevleri, betikleri, malzeme seçimlerini, montaj notlarını ve kapak bilgilerini tek dosyada verir. Parola, oturumlar ve denetim kaydı yedeğe girmez. Geri yüklemek için:

```bash
python3 yonet.py geri-yukle yedek.db
docker compose run --rm -v ./yedek.db:/yedek.db:ro platform python -m igdir.cli restore /yedek.db    # Docker
```

Önceki veri ayrı bir dosyada saklanır. Komuttan sonra sunucuyu yeniden başlatın.

## Rover'a bağlanmak

1. Rover'ın bilgisayarında (Raspberry Pi 5, Ubuntu 24.04) `./scripts/robot/setup.sh` çalıştırın. Ne kuracağını önce listeler ve onay ister.
2. Rover'da `ros2 launch igdir_bringup rover.launch.py` ile düğümleri başlatın.
3. Platformda **Sistem → Rover bağlantısı** bölümüne rover'ın adresini yazıp deneyin ve kaydedin.
4. **Canlı operasyon** sayfasında canlı kipe geçin.

Bu haliyle ekran yalnız izler, bir de acil durdurma gönderebilir. Motorları sürmek için `.env` dosyasında `IGDIR_ALLOW_HARDWARE_COMMANDS=true` yapın. Hareket izni bundan sonra her seferinde ONAY yazılarak açılır ve çıkışta, acil durdurmada, ekran kapanınca düşer.

ROS 2 köprüsü (rosbridge) parola istemez. **Rover'ı yalnız kendi kapalı ağınızda çalıştırın ve 9090 portunu dışarı açmayın.**

Montaj, bağlantı, kart yazılımı ve ilk hareket denemesi **Üretim kılavuzu** sayfasındaki 16 adımda anlatılır.

### Rover olmadan denemek

| Yol | Komut | Gereken |
|---|---|---|
| Rover taklidi | `python3 yonet.py sahte-rover` | Yalnız platform |
| Sanal kart | `ros2 launch igdir_bringup rover.launch.py kaynak:=sanal` | ROS 2 Jazzy, g++ |
| Gazebo | `ros2 launch igdir_bringup sim.launch.py` | `setup.sh --pc` |

Üçü de kendini simülasyon olarak bildirir ve ekranda öyle görünür.

## Sayfalar

![Simülasyon sayfasında otonom görev](backend/igdir/data/figures/ekran-simulasyon.jpg)

| Sayfa | İçeriği |
|---|---|
| Komuta merkezi | Rover'ın 3B görünümü, durumu, batarya, sıcaklıklar, bağlantılar, görev ve uyarılar |
| Rover laboratuvarı | 3B modelde parça seçme, patlatılmış görünüm, teker, kol ve kamera hareketi, sensör görüş alanları |
| Kamera merkezi | Ön, kol ve panoramik kamera. Gece, sis, toz, nesne algılama. USB kamera ve ROS 2 yayını da bağlanır |
| Simülasyon | Ayarlanabilir Mars arazisi, klavye ve fareyle sürüş, hedef noktası, otonom görev, görev geçmişi |
| MERAK-5 | Hedeflerin puanları, seçimin gerekçesi, öteki yöntemlerle karşılaştırma |
| Malzeme | Türkiye'deki satıcılardan 97 kalem ürün, üç donanım seviyesi, kendi listeniz ve toplam maliyet |
| Üretim kılavuzu | 16 adım: parça, bağlantı şeması, sigorta, polarite, test, sık hatalar |
| Baskı parçaları | Basılacak 25 kalemin STL ve 3MF dosyaları, metal plakaların DXF çizimleri, ölçü tablosu, montaj denetimi |
| Yazılım merkezi | On modülün kaynağı, kurulumu, sanal denemesi. Kod düzenleyici ve betikler |
| Canlı operasyon | Rover'dan gelen telemetri, harita, kamera, kol ve görev komutları |
| Belgeler | 12 belge, görev raporları, PDF ve sunum kipi |
| Sistem | Güvenlik denetimi, parola, oturumlar, rover adresi, sunucu, yedek, denetim kaydı |

## Yapısı

```mermaid
flowchart LR
  T[Tarayıcı<br>React, Three.js] <-->|WebSocket, HTTPS| S[Sunucu<br>FastAPI, SQLite]
  S --- D[Dijital ikiz<br>saniyede 20 adım]
  S <-->|rosbridge| R[Rover<br>ROS 2 Jazzy]
  R <-->|USB seri| K[İki ESP32-S3<br>motor, enkoder, servo]
```

Simülasyon tarayıcıda değil sunucuda çalışır. Arayüz iki kipte de aynı biçimdeki telemetriyi gösterir. Canlı kipte eksik bir değer simülasyondan tamamlanmaz, "VERİ YOK" yazar. Kinematik, yol planlama ve MERAK-5 kodu simülasyonda ve rover'da ortaktır.

| Klasör | İçeriği |
|---|---|
| `backend/igdir/core` | Kinematik, arazi, yol planlama, enerji, algılama, MERAK-5 |
| `backend/igdir/server` | Giriş, telemetri, API, rover köprüsü |
| `backend/igdir/robot` | Rover tarafı: kart protokolü, görev, odometri, sanal kart, rover taklidi |
| `backend/igdir/prints` | Baskı parçalarının parametrik üreticisi, metal plakalar ve montaj denetimi |
| `backend/igdir/software` | Modül denemeleri ve betik çalıştırıcı |
| `backend/igdir/docs` | Belgeler, çizimler ve PDF |
| `backend/igdir/data` | Rover ölçüleri, parçalar, ürünler, bağlantılar, kılavuz metni |
| `frontend/src` | Arayüz |
| `ros2_ws/src` | ROS 2 paketleri: sürücü, kol, görüntü, MERAK-5, Gazebo, başlatma |
| `firmware/igdir_esp32` | Kontrol kartlarının yazılımı |
| `ml` | Nesne tanıma verisinin üretimi ve eğitimi |

Rover'ın bütün ölçüleri ve sınırları `backend/igdir/data/rover_spec.json` dosyasındadır. 3B model, simülasyon, URDF, kart yazılımının sınırları ve belgeler buradan türetilir.

### Üretilen dosyalar

Bunlar elle düzenlenmez. Tasarımı değiştirirseniz ilgili komutu çalıştırın. Çoğunun güncel olup olmadığını testler de denetler. `python` komutları `backend` klasöründe, sanal ortamla çalışır.

| Değişen | Yenilenen | Komut |
|---|---|---|
| Baskı parçasının biçimi | Filaman ve baskı süresi | `python ../scripts/slice_prints.py` (PrusaSlicer gerekir) |
| Baskı parçasının biçimi | Arayüzdeki 3B gövdeler | `python -m igdir.prints.model` |
| Rover'ın 3B modeli | RViz ve Gazebo ağları | `node scripts/meshes.mjs` |
| Rover'ın 3B modeli | Belgelerdeki resimler | `node frontend/scripts/figures.mjs` |
| Rover'ın ölçüleri | URDF | `python -m igdir.robot.urdf > ../ros2_ws/src/igdir_description/urdf/igdir_explorer.urdf` |
| Ölçü, sınır ya da bağlantı | Kart yazılımının sabitleri | `python ../scripts/firmware_config.py` |
| Kütle, enerji ya da karar kodu | MERAK-5 karşılaştırması ve örnek görev | `python -m igdir.core.benchmark`, `python -m igdir.docs.example` |

`node` komutları için `python3 yonet.py gelistir` açık olmalıdır.

## Testler

```bash
python3 yonet.py test                                      # sunucu, simülasyon, rover kodu ve arayüz
cd frontend && npx playwright install chromium && cd ..    # yalnız ilk seferde
python3 yonet.py test --tarayici                           # gerçek tarayıcıda uçtan uca
python3 yonet.py dene                                      # on yazılım modülünün sanal denemesi
```

| Konu | Nasıl denendi | Henüz denenmedi |
|---|---|---|
| Platform | Birim testleri, tarayıcı testleri, temiz kurulum, Docker ve HTTPS | Windows ve macOS |
| Otonom görev | Dijital ikizde ve Gazebo'da baştan sona: gidiş, numune, üsse dönüş | Gerçek arazi |
| ROS 2 düğümleri | Sanal kartla ve Gazebo'da | Raspberry Pi üzerinde |
| Kart yazılımı | Bilgisayarda birim testleri, ESP-IDF 5.5 ile derleme, öykünücüde açılış | Gerçek ESP32, PlatformIO |
| Elektrik | Gerilim düşümü, sigorta ve akım hesapları | Ölçü aletiyle ölçüm |
| Baskı dosyaları | Dilimleyicide desteksiz dilimleme, 17 duruşta çakışma denetimi | Gerçek baskı ve montaj |
| `setup.sh` | Sözdizimi ve paket listesi | Gerçek kurulum |

## Bilinen sınırlar

- Gazebo'da rover 6 cm basamağı çıkar, 8 ve 10 cm'yi düz tekerle çıkamaz. Tasarımdaki 12 cm kanıtlanmış bir değer değil, hedeftir. Navigasyon 6 cm'den yüksek her şeyi engel sayar.
- MERAK-5, 40 arazilik karşılaştırmada rastgele seçimden %33, "en yüksek değer" yönteminden %24 fazla bilimsel değer topladı. "En yakın hedef" yöntemiyle arasında anlamlı fark yoktur.
- Simülasyonda LiDAR ve stereo derinlik tek taramada birleştirilir.
- Rover'da motor sıcaklığı ölçülmez, canlı kipte bu alan boş kalır. Numunenin gerçek bilimsel değeri de ölçülmez, yalnız beklenen değer kaydedilir.
- Matkapla alınan numune kamerayla doğrulanamaz.
- Baskı dosyaları dilimleyicide ve bilgisayardaki montaj denetiminde sınandı, hiçbiri basılıp denenmedi. Belgesi bulunamayan ürün ölçüleri tabloda "Ölçün" diye işaretlidir. STEP dosyası yoktur.
- Gazebo denemeleri 16,8 kg'lık modelle yapıldı. Kütle hesabı sonradan 20,9 kg olarak düzeltildi, denemeler yinelenmedi.

## Lisans

Bu projenin lisansı henüz seçilmedi. Lisans dosyası eklenene kadar bütün hakları sahibindedir, başkaları kodu izinsiz kullanamaz.
