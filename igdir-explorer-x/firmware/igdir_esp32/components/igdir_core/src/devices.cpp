#include "igdir/devices.h"

#include <algorithm>
#include <cmath>
#include <cstring>

#include "igdir/config.h"

namespace igdir {
namespace {

bool due(uint32_t now, uint32_t at) { return static_cast<int32_t>(now - at) >= 0; }

constexpr uint16_t FULL = 0x1000;  // PCA9685: kanal tam açık / tam kapalı biti

}  // namespace

// ---------------------------------------------------------------- PCA9685

bool ServoDriver::setup() {
  // 25 MHz iç osilatör. Ön bölücü yalnız uyku kipindeyken yazılır.
  const uint8_t sleep = 0x31, wake = 0x21, totem = 0x04;
  const uint8_t prescale = static_cast<uint8_t>(std::lround(25e6f / (4096 * cfg::SERVO_HZ)) - 1);
  if (!bus_.write(ADDR, 0x00, &sleep, 1) || !bus_.write(ADDR, 0xFE, &prescale, 1) || !bus_.write(ADDR, 0x01, &totem, 1) || !bus_.write(ADDR, 0x00, &wake, 1)) return false;
  const uint8_t off[4] = {0, 0, 0, FULL >> 8};
  if (!bus_.write(ADDR, 0xFA, off, 4)) return false;  // bütün kanallar kapalı
  for (auto& c : last_) c[0] = 0, c[1] = FULL;
  return true;
}

void ServoDriver::poll(uint32_t now) {
  if (!due(now, next_)) return;
  next_ = now + 1000;
  uint8_t mode = 0;
  // Uyku biti açıksa kart arada yeniden enerjilenmiştir
  if (!bus_.read(ADDR, 0x00, &mode, 1))
    ok_ = false;
  else if (!ok_ || mode & 0x10)
    ok_ = setup();
}

void ServoDriver::set(uint8_t channel, uint16_t on, uint16_t off) {
  if (!ok_ || (last_[channel][0] == on && last_[channel][1] == off)) return;
  const uint8_t d[4] = {static_cast<uint8_t>(on), static_cast<uint8_t>(on >> 8), static_cast<uint8_t>(off), static_cast<uint8_t>(off >> 8)};
  if (!bus_.write(ADDR, static_cast<uint8_t>(0x06 + 4 * channel), d, 4)) {
    ok_ = false;
    return;
  }
  last_[channel][0] = on;
  last_[channel][1] = off;
}

void ServoDriver::pulse(uint8_t channel, float us) {
  if (us <= 0) return set(channel, 0, FULL);
  set(channel, 0, static_cast<uint16_t>(std::clamp(std::lround(us * 1e-6f * cfg::SERVO_HZ * 4096), 1L, 4095L)));
}

void ServoDriver::power(uint8_t channel, uint8_t percent) {
  if (percent == 0) return set(channel, 0, FULL);
  if (percent >= 100) return set(channel, FULL, 0);
  set(channel, 0, static_cast<uint16_t>(percent * 4096 / 100));
}

// ---------------------------------------------------------------- BNO055

namespace bno {
constexpr uint8_t ID = 0x00, GYRO = 0x14, QUAT = 0x20, ACCEL = 0x28, TEMP = 0x34, CALIB = 0x35, OFFSET = 0x55, UNIT = 0x3B, MODE = 0x3D, TRIGGER = 0x3F, PAGE = 0x07;
constexpr uint8_t CONFIG = 0x00, NDOF = 0x0C;
}  // namespace bno

void Imu::poll(uint32_t now) {
  if (state_ == State::Run && misses_ < 10) return;
  if (!due(now, next_)) return;
  misses_ = 0;
  uint8_t id = 0;
  switch (state_) {
    case State::Run:
    case State::Find:
      state_ = State::Find;
      next_ = now + 1000;
      addr_ = bus_.probe(ADDR) ? ADDR : ALT;
      if (!bus_.read(addr_, bno::ID, &id, 1) || id != 0xA0) return;
      put(bno::TRIGGER, 0x20);  // yeniden başlat
      state_ = State::Boot;
      next_ = now + 750;
      return;
    case State::Boot: {
      state_ = State::Find;
      if (!bus_.read(addr_, bno::ID, &id, 1) || id != 0xA0) return;
      // Birimler: m/s2, derece/s, derece, santigrat; dönüş yönü ROS ile aynı (bit 7 = 0)
      if (!put(bno::MODE, bno::CONFIG) || !put(bno::PAGE, 0) || !put(bno::UNIT, 0x00)) return;
      state_ = State::Start;
      next_ = now + 30;
      return;
    }
    case State::Start:
      state_ = State::Find;
      if (offsets_ && !bus_.write(addr_, bno::OFFSET, offsets_, OFFSETS)) return;
      if (!put(bno::MODE, bno::NDOF)) return;
      state_ = State::Run;
      return;
  }
}

bool Imu::read(Sample& out) {
  if (state_ != State::Run) return false;
  // Açısal hızdan kalibrasyon durumuna kadar tek okuma: değerler aynı ana aittir
  uint8_t d[bno::CALIB - bno::GYRO + 1];
  if (!bus_.read(addr_, bno::GYRO, d, sizeof(d))) {
    ++misses_;
    return false;
  }
  misses_ = 0;
  const auto word = [&](uint8_t reg, int i) { return static_cast<int16_t>(d[reg - bno::GYRO + 2 * i] | d[reg - bno::GYRO + 2 * i + 1] << 8); };
  for (int i = 0; i < 4; ++i) out.quat[i] = word(bno::QUAT, i);
  for (int i = 0; i < 3; ++i) out.gyro[i] = word(bno::GYRO, i), out.accel[i] = word(bno::ACCEL, i);
  out.temp = static_cast<int8_t>(d[bno::TEMP - bno::GYRO]);
  out.calib = d[bno::CALIB - bno::GYRO];
  // Füzyon başlamadan önce dördey sıfır gelir
  return out.quat[0] || out.quat[1] || out.quat[2] || out.quat[3];
}

bool Imu::harvest(uint8_t (&out)[OFFSETS]) {
  if (state_ != State::Run || !put(bno::MODE, bno::CONFIG)) return false;
  // Kip değişimi 19 ms sürer; bu sürede okunan ayar değerleri eskidir ama geçerlidir
  const bool good = bus_.read(addr_, bno::OFFSET, out, OFFSETS);
  put(bno::MODE, bno::NDOF);
  return good;
}

// ---------------------------------------------------------------- INA226

void PowerMeter::poll(uint32_t now) {
  if ((ok_ && misses_ < 10) || !due(now, next_)) return;
  next_ = now + 1000;
  misses_ = 0;
  uint8_t id[2];
  // Üretici kimliği "TI"; 16 örnek ortalama, 1,1 ms çevrim, sürekli ölçüm
  const uint8_t conf[2] = {0x45, 0x27};
  ok_ = bus_.read(ADDR, 0xFE, id, 2) && id[0] == 0x54 && id[1] == 0x49 && bus_.write(ADDR, 0x00, conf, 2);
}

bool PowerMeter::read(float& volts, float& amps) {
  if (!ok_) return false;
  uint8_t s[2], b[2];
  if (!bus_.read(ADDR, 0x01, s, 2) || !bus_.read(ADDR, 0x02, b, 2)) {
    ++misses_;
    return false;
  }
  misses_ = 0;
  amps = static_cast<int16_t>(s[0] << 8 | s[1]) * 2.5e-6f / cfg::SHUNT_OHM;
  volts = static_cast<float>(b[0] << 8 | b[1]) * 1.25e-3f;
  return true;
}

}  // namespace igdir
