// Bu dosya üretilir, elle değiştirilmez: python3 scripts/firmware_config.py
#pragma once
#include <cstdint>

#include <cstddef>

namespace igdir::msg {

inline constexpr uint8_t VERSION = 1;
inline constexpr uint32_t BAUD = 921600;
inline constexpr size_t MAX_PAYLOAD = 120;
inline constexpr char RADIO_STOP[] = "IGDIR DUR";

enum Id : uint8_t {
  HELLO_REQ = 0x01,
  DRIVE = 0x02,
  JOINT = 0x03,
  JOINTS = 0x04,
  RELEASE = 0x05,
  OUTPUT = 0x06,
  ESTOP = 0x07,
  SET = 0x08,
  GET = 0x09,
  RADIO_TX = 0x0A,
  HELLO = 0x81,
  STATE = 0x82,
  IMU = 0x83,
  POWER = 0x84,
  RANGE = 0x85,
  SERVO = 0x86,
  GNSS = 0x87,
  RADIO_RX = 0x88,
  ACK = 0x89,
  LOG = 0x8A,
  SETTINGS = 0x8B,
};

enum class Flag : uint16_t { ESTOP = 1, BUTTON = 2, TIMEOUT = 4, LIMITED = 8, STALL_FRONT = 16, STALL_MIDDLE = 32, STALL_REAR = 64, LOW_BATTERY = 128, RADIO_STOP = 256, NO_CURRENT = 512, ENCODER = 1024 };
enum class Device : uint8_t { SERVO_DRIVER = 1, IMU = 2, POWER_METER = 4, GNSS = 8, RADIO = 16 };
enum class Result : uint8_t { OK = 0, UNKNOWN = 1, BAD_LENGTH = 2, LIMIT = 3, ESTOP = 4, WRONG_SIDE = 5, NO_DEVICE = 6, BAD_VALUE = 7 };
enum class Key : uint8_t { VOLT_SCALE = 0, AMP_SCALE = 1, ZERO = 2, INVERT = 3, FACTORY = 4, WHEEL = 5 };
enum class Side : uint8_t { SOL = 0, SAG = 1 };

#pragma pack(push, 1)
/// Üç tekerin hedef hızı. En geç 0,5 saniyede bir yenilenmelidir.
struct Drive {
  int16_t speed[3];  // ön, orta, arka; mrad/s, rover ileri giderken artı
  uint16_t battery_mv;  // bilinen batarya gerilimi, 0 bilinmiyor
};
static_assert(sizeof(Drive) == 8);
/// Tek eklemi sürer.
struct Joint {
  uint8_t joint;  // eklem sırası
  int16_t pos;  // 0,01 derece, tutucuda 0,01 mm
  uint16_t speed;  // 0,01 birim/s, 0 varsayılan
};
static_assert(sizeof(Joint) == 5);
/// Seçilen eklemleri aynı anda varacak hızlarla sürer.
struct Joints {
  uint16_t mask;  // eklem bitleri
  int16_t pos[9];  // JOINT ile aynı birim
};
static_assert(sizeof(Joints) == 20);
/// Eklemlerin servo sinyalini keser, servolar boşa çıkar.
struct Release {
  uint16_t mask;  // eklem bitleri
};
static_assert(sizeof(Release) == 2);
/// Işık ya da matkap gücü.
struct Output {
  uint8_t channel;  // PCA9685 kanalı
  uint8_t percent;  // 0-100
};
static_assert(sizeof(Output) == 2);
/// Yazılım acil durdurması.
struct Estop {
  uint8_t active;  // 1 durdur, 0 serbest bırak
};
static_assert(sizeof(Estop) == 1);
/// Kalıcı ayar yazar.
struct Set {
  uint8_t key;  // Key
  uint8_t index;  // eklem ya da teker sırası, gerekmiyorsa 0
  float value;  // yeni değer
};
static_assert(sizeof(Set) == 6);
/// Kart kimliği.
struct Hello {
  uint8_t proto;  // protokol sürümü
  uint8_t side;  // 0 sol, 1 sağ
  uint16_t firmware;  // yazılım sürümü x100
  uint32_t uptime_ms;  // açılıştan beri
  uint8_t reset;  // esp_reset_reason
  uint8_t devices;  // Device bitleri
  uint8_t i2c[6];  // hatta görülen adresler, 0 boş
};
static_assert(sizeof(Hello) == 16);
/// Motor durumu, 50 Hz.
struct State {
  uint32_t t_ms;  // kart saati
  int32_t count[3];  // enkoder sayımı
  int16_t speed[3];  // mrad/s
  int16_t current[3];  // mA
  int8_t duty[3];  // yüzde
  uint16_t flags;  // Flag bitleri
};
static_assert(sizeof(State) == 33);
/// BNO055, 50 Hz (sağ kart).
struct Imu {
  uint32_t t_ms;  // kart saati
  int16_t quat[4];  // w x y z, 1/16384
  int16_t gyro[3];  // 1/16 derece/s
  int16_t accel[3];  // yerçekimsiz, 1/100 m/s2
  uint8_t calib;  // sistem, jiroskop, ivme, pusula; ikişer bit
  int8_t temp;  // derece
};
static_assert(sizeof(Imu) == 26);
/// INA226, 10 Hz (sağ kart).
struct Power {
  uint16_t mv;  // batarya gerilimi
  int32_t ma;  // toplam akım, boşalma artı
  uint32_t mwh;  // açılıştan beri çekilen enerji
};
static_assert(sizeof(Power) == 10);
/// Ultrasonik, 10 Hz.
struct Range {
  uint16_t mm[2];  // sol, sağ; 0 yankı yok
};
static_assert(sizeof(Range) == 4);
/// Eklem konumları, 20 Hz (sol kart). Servolar konum bildirmez, bunlar gönderilen komuttur.
struct Servo {
  int16_t pos[9];  // 0,01 derece / 0,01 mm
  uint16_t active;  // sinyal verilen eklemler
  uint16_t moving;  // hareket eden eklemler
  uint8_t light;  // yüzde
  uint8_t drill;  // yüzde
};
static_assert(sizeof(Servo) == 24);
/// Komutun sonucu.
struct Ack {
  uint8_t cmd;  // mesaj türü
  uint8_t seq;  // komutun sırası
  uint8_t code;  // Result
};
static_assert(sizeof(Ack) == 3);
/// Kalıcı ayarlar.
struct Settings {
  float volt_scale;  // gerilim çarpanı
  float amp_scale;  // akım çarpanı
  float zero[9];  // eklem sıfır düzeltmesi
  uint16_t invert;  // ters dönen servolar
  uint8_t wheels;  // yönü çevrilen motorlar (bit 0-2) ve enkoderler (bit 3-5)
  uint8_t imu_saved;  // IMU kalibrasyonu kayıtlı mı
};
static_assert(sizeof(Settings) == 48);
#pragma pack(pop)

}  // namespace igdir::msg
