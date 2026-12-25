/// I2C aygıtları. Hiçbir çağrı beklemez: kartın 100 Hz döngüsü içinden sırayla ilerletilir.
#pragma once
#include <cstddef>
#include <cstdint>

namespace igdir {

class I2c {
 public:
  virtual ~I2c() = default;
  virtual bool probe(uint8_t addr) = 0;
  virtual bool write(uint8_t addr, uint8_t reg, const uint8_t* data, size_t n) = 0;
  virtual bool read(uint8_t addr, uint8_t reg, uint8_t* data, size_t n) = 0;
};

/// PCA9685: 16 kanal PWM, servo sinyali 50 Hz
class ServoDriver {
 public:
  static constexpr uint8_t ADDR = 0x40;
  explicit ServoDriver(I2c& bus) : bus_(bus) {}
  /// Kanalı yazar: darbe µs, 0 sinyali keser. Değişmeyen kanal hatta gönderilmez.
  void pulse(uint8_t channel, float us);
  /// MOSFET çıkışı, yüzde
  void power(uint8_t channel, uint8_t percent);
  /// Kart yoksa ya da yeniden enerjilendiyse saniyede bir yeniden kurulur.
  void poll(uint32_t now);
  bool ok() const { return ok_; }

 private:
  void set(uint8_t channel, uint16_t on, uint16_t off);
  bool setup();

  I2c& bus_;
  bool ok_ = false;
  uint32_t next_ = 0;
  uint16_t last_[16][2] = {};
};

/// BNO055: füzyonlu yön, açısal hız ve yerçekimsiz ivme
class Imu {
 public:
  static constexpr uint8_t ADDR = 0x28, ALT = 0x29;
  static constexpr size_t OFFSETS = 22;
  struct Sample {
    int16_t quat[4], gyro[3], accel[3];
    uint8_t calib;
    int8_t temp;
  };
  explicit Imu(I2c& bus) : bus_(bus) {}
  /// Kayıtlı kalibrasyon varsa kurulumda yüklenir
  void offsets(const uint8_t* data) { offsets_ = data; }
  void poll(uint32_t now);
  /// 50 Hz okuma. Hazır değilse false.
  bool read(Sample& out);
  /// Dört sensör de tam kalibreyken ayar değerlerini okur. Okuma sırasında füzyon kısa süre durur.
  bool harvest(uint8_t (&out)[OFFSETS]);
  bool ok() const { return state_ == State::Run; }

 private:
  enum class State : uint8_t { Find, Boot, Start, Run };
  bool put(uint8_t reg, uint8_t v) { return bus_.write(addr_, reg, &v, 1); }

  I2c& bus_;
  State state_ = State::Find;
  uint8_t addr_ = ADDR, misses_ = 0;
  uint32_t next_ = 0;
  const uint8_t* offsets_ = nullptr;
};

/// INA226: batarya gerilimi ve şönt üzerinden toplam akım
class PowerMeter {
 public:
  static constexpr uint8_t ADDR = 0x40;
  explicit PowerMeter(I2c& bus) : bus_(bus) {}
  void poll(uint32_t now);
  bool read(float& volts, float& amps);
  bool ok() const { return ok_; }

 private:
  I2c& bus_;
  bool ok_ = false;
  uint8_t misses_ = 0;
  uint32_t next_ = 0;
};

}  // namespace igdir
