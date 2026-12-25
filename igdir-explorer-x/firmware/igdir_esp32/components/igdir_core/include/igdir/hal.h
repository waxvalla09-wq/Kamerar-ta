/// Kart mantığının donanımdan istediği her şey. ESP32'de `hal_esp32.cpp`, bilgisayarda sanal kart karşılar.
#pragma once
#include <cstddef>
#include <cstdint>

#include "igdir/devices.h"

namespace igdir {

/// Karta kalıcı yazılan ayarlar
struct Settings {
  static constexpr uint32_t MAGIC = 0x49475831;  // yapı değişirse sayı artırılır, eski kayıt yok sayılır
  uint32_t magic = MAGIC;
  float volt_scale = 1, amp_scale = 1;
  float zero[9] = {};
  uint16_t invert = 0;
  uint8_t wheels = 0;  // bit 0-2 motor, 3-5 enkoder yönü
  uint8_t imu_saved = 0;
  uint8_t imu[Imu::OFFSETS] = {};
};

class Hal {
 public:
  virtual ~Hal() = default;
  virtual uint32_t millis() = 0;

  // Motorlar: 0 ön, 1 orta, 2 arka. Artı oran, motorun artı ucunun pozitif olduğu yöndür.
  virtual int32_t encoder(int m) = 0;
  virtual float sense(int m) = 0;  // akım çıkışının son adımdaki ortalaması, V
  /// `brake`: motor, uygulanan gerilimden hızlı dönüyor. Köprü tek yönde akım geçirdiği için bu bölgede
  /// uçlar PWM'in kalan süresinde kısa devre edilir; frenleme akımı böyle doğar.
  virtual void motor(int m, float duty, bool brake) = 0;

  virtual bool button() = 0;  // acil durdurma basılı (yalnız sol kart)
  virtual I2c& i2c() = 0;

  // Ultrasonik: iki sensör aynı anda tetiklenir, yankı süresi µs, 0 yok
  virtual void ping() = 0;
  virtual uint32_t echo(int i) = 0;

  virtual void host(const uint8_t* data, size_t n) = 0;
  virtual void radio(const uint8_t* data, size_t n) = 0;

  virtual bool load(Settings& s) = 0;
  virtual bool save(const Settings& s) = 0;
  virtual uint8_t resetReason() = 0;
};

}  // namespace igdir
