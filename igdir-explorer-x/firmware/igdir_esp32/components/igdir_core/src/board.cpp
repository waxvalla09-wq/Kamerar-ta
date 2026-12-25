#include "igdir/board.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <iterator>

namespace igdir {
namespace {

using namespace cfg;
using msg::Flag;
using msg::Result;

constexpr uint16_t bit(Flag f) { return static_cast<uint16_t>(f); }
constexpr uint8_t bit(msg::Device d) { return static_cast<uint8_t>(d); }

template <class T>
T clip(float v) {
  return static_cast<T>(std::lround(std::clamp(v, -32767.0f, 32767.0f)));
}

template <class T>
bool take(const Frame& f, T& out) {
  if (f.size != sizeof(T)) return false;
  std::memcpy(&out, f.data, sizeof(T));
  return true;
}

/// NMEA denetim toplamı: $ ile * arasındaki baytların XOR'u
bool nmeaValid(const char* s, size_t n) {
  if (n < 9 || s[0] != '$' || s[n - 3] != '*') return false;
  uint8_t sum = 0;
  for (size_t i = 1; i < n - 3; ++i) sum ^= static_cast<uint8_t>(s[i]);
  unsigned want = 0;
  return std::sscanf(s + n - 2, "%2x", &want) == 1 && want == sum;
}

}  // namespace

bool Board::Line::push(uint8_t b) {
  if (b == '\n' || b == '\r') {
    const bool full = n > 0;
    text[n] = 0;
    n = 0;
    return full;
  }
  // Metin dışı bayt ya da taşma: satır baştan başlar
  if (b < 0x20 || b > 0x7E || n + 1 >= sizeof(text))
    n = 0;
  else
    text[n++] = static_cast<char>(b);
  return false;
}

Board::Board(msg::Side side, Hal& hal) : side_(side), hal_(hal), pwm_(hal.i2c()), imu_(hal.i2c()), power_(hal.i2c()) {}

void Board::begin() {
  if (Settings s; hal_.load(s) && s.magic == Settings::MAGIC) settings_ = s;
  std::copy(std::begin(settings_.zero), std::end(settings_.zero), bank_.zero);
  bank_.invert = settings_.invert;
  if (settings_.imu_saved) imu_.offsets(settings_.imu);
  hello();
}

// ---------------------------------------------------------------- gelen baytlar

void Board::onHost(const uint8_t* data, size_t n) {
  Frame f;
  for (size_t i = 0; i < n; ++i)
    if (decoder_.push(data[i], f)) handle(f);
}

void Board::onRadio(const uint8_t* data, size_t n) {
  got_radio_ = true;
  last_radio_ = hal_.millis();
  // Durdurma, bilgisayara sorulmadan kartta uygulanır: bilgisayar kilitlense de çalışır.
  // Sol kart bilgisayardan komut kesilince ya da STATE bayrağı iletilince durur.
  for (size_t i = 0; i < n; ++i)
    if (radio_.push(data[i]) && std::strcmp(radio_.text, msg::RADIO_STOP) == 0) {
      stop(true);
      radioLine("IGDIR DURDU");
    }
  for (size_t at = 0; at < n; at += msg::MAX_PAYLOAD) send(msg::RADIO_RX, data + at, std::min(n - at, msg::MAX_PAYLOAD));
}

void Board::onGnss(const uint8_t* data, size_t n) {
  for (size_t i = 0; i < n; ++i) {
    if (!gnss_.push(data[i])) continue;
    const size_t len = std::strlen(gnss_.text);
    if (!nmeaValid(gnss_.text, len)) continue;
    got_gnss_ = true;
    last_gnss_ = hal_.millis();
    // Konum (GGA) ve hız-tarih (RMC) satırları yeter; ötekiler hattı boşuna doldurur
    if (std::strncmp(gnss_.text + 3, "GGA", 3) == 0 || std::strncmp(gnss_.text + 3, "RMC", 3) == 0) send(msg::GNSS, gnss_.text, len);
  }
}

void Board::handle(const Frame& f) {
  heard_ = true;
  last_host_ = hal_.millis();
  const Result r = command(f);
  // DRIVE 20 Hz gelir, yalnız reddedilirse yanıtlanır
  if (f.type != msg::DRIVE || r != Result::OK) send(msg::ACK, msg::Ack{f.type, f.seq, static_cast<uint8_t>(r)});
}

Result Board::command(const Frame& f) {
  const uint32_t now = hal_.millis();
  switch (f.type) {
    case msg::HELLO_REQ:
      hello();
      return Result::OK;

    case msg::DRIVE: {
      msg::Drive d;
      if (!take(f, d)) return Result::BAD_LENGTH;
      driven_ = true;
      last_drive_ = now;
      if (d.battery_mv) battery_ = static_cast<float>(d.battery_mv) * 1e-3f;
      const bool locked = estop_ || low_battery_;
      for (int i = 0; i < 3; ++i) wheels_[i].target(locked ? 0 : static_cast<float>(d.speed[i]) * 1e-3f);
      return estop_ && (d.speed[0] || d.speed[1] || d.speed[2]) ? Result::ESTOP : Result::OK;
    }

    case msg::ESTOP: {
      msg::Estop e;
      if (!take(f, e)) return Result::BAD_LENGTH;
      if (e.active) {
        stop(false);
      } else {
        if (button_) return Result::ESTOP;  // düğme hâlâ basılı
        estop_ = radio_stop_ = false;
      }
      return Result::OK;
    }

    case msg::JOINT: {
      msg::Joint j;
      if (!take(f, j)) return Result::BAD_LENGTH;
      if (!left()) return Result::WRONG_SIDE;
      if (estop_) return Result::ESTOP;
      if (!pwm_.ok()) return Result::NO_DEVICE;
      return bank_.move(j.joint, static_cast<float>(j.pos) * 0.01f, static_cast<float>(j.speed) * 0.01f) ? Result::OK : Result::LIMIT;
    }

    case msg::JOINTS: {
      msg::Joints j;
      if (!take(f, j)) return Result::BAD_LENGTH;
      if (!left()) return Result::WRONG_SIDE;
      if (estop_) return Result::ESTOP;
      if (!pwm_.ok()) return Result::NO_DEVICE;
      float pos[ServoBank::N];
      for (int i = 0; i < ServoBank::N; ++i) pos[i] = static_cast<float>(j.pos[i]) * 0.01f;
      return bank_.moveTogether(j.mask, pos) ? Result::OK : Result::LIMIT;
    }

    case msg::RELEASE: {
      msg::Release r;
      if (!take(f, r)) return Result::BAD_LENGTH;
      if (!left()) return Result::WRONG_SIDE;
      bank_.release(r.mask);
      return Result::OK;
    }

    case msg::OUTPUT: {
      msg::Output o;
      if (!take(f, o)) return Result::BAD_LENGTH;
      if (!left()) return Result::WRONG_SIDE;
      if (o.percent > 100 || (o.channel != CH_LIGHT && o.channel != CH_DRILL)) return Result::BAD_VALUE;
      if (!pwm_.ok()) return Result::NO_DEVICE;
      if (o.channel == CH_LIGHT) {
        light_ = o.percent;
        return Result::OK;
      }
      if (estop_ && o.percent) return Result::ESTOP;
      drill_ = o.percent;
      return Result::OK;
    }

    case msg::SET: {
      msg::Set s;
      if (!take(f, s)) return Result::BAD_LENGTH;
      const Result r = set(static_cast<msg::Key>(s.key), s.index, s.value);
      if (r == Result::OK) settings();
      return r;
    }

    case msg::GET:
      settings();
      return Result::OK;

    case msg::RADIO_TX:
      if (left()) return Result::WRONG_SIDE;
      hal_.radio(f.data, f.size);
      return Result::OK;

    default:
      return Result::UNKNOWN;
  }
}

Result Board::set(msg::Key key, uint8_t index, float value) {
  if (!std::isfinite(value)) return Result::BAD_VALUE;
  switch (key) {
    case msg::Key::VOLT_SCALE:
    case msg::Key::AMP_SCALE:
      if (left()) return Result::WRONG_SIDE;
      // %50'den büyük sapma ayar değil bağlantı hatasıdır
      if (value < 0.5f || value > 1.5f) return Result::BAD_VALUE;
      (key == msg::Key::VOLT_SCALE ? settings_.volt_scale : settings_.amp_scale) = value;
      break;
    case msg::Key::ZERO:
      if (!left()) return Result::WRONG_SIDE;
      if (index >= ServoBank::N || std::fabs(value) > 30) return Result::BAD_VALUE;
      settings_.zero[index] = bank_.zero[index] = value;
      break;
    case msg::Key::INVERT:
      if (!left()) return Result::WRONG_SIDE;
      if (index >= ServoBank::N) return Result::BAD_VALUE;
      // Yön, servo boştayken değişir; yoksa eklem karşı uca savrulur
      bank_.release(static_cast<uint16_t>(1u << index));
      bank_.invert = static_cast<uint16_t>(value != 0 ? bank_.invert | 1u << index : bank_.invert & ~(1u << index));
      settings_.invert = bank_.invert;
      break;
    case msg::Key::WHEEL:
      if (index >= 6) return Result::BAD_VALUE;
      // Dönen tekerin yönü değiştirilmez
      for (const Wheel& w : wheels_)
        if (w.speed() != 0 || w.duty() != 0) return Result::BAD_VALUE;
      settings_.wheels = static_cast<uint8_t>(value != 0 ? settings_.wheels | 1u << index : settings_.wheels & ~(1u << index));
      for (int i = 0; i < 3; ++i) wheels_[i].cut(forward(i));
      break;
    case msg::Key::FACTORY:
      settings_ = Settings{};
      std::fill(std::begin(bank_.zero), std::end(bank_.zero), 0.0f);
      bank_.invert = 0;
      imu_.offsets(nullptr);
      break;
    default:
      return Result::BAD_VALUE;
  }
  dirty_ = true;
  return Result::OK;
}

// ---------------------------------------------------------------- denetim adımı

void Board::stop(bool from_radio) {
  estop_ = true;
  radio_stop_ |= from_radio;
  for (Wheel& w : wheels_) w.halt();
  bank_.freeze();
  drill_ = 0;
}

void Board::tick(float dt) {
  const uint32_t now = hal_.millis();
  // Tek örneklik parazit durdurma sayılmaz: düğme art arda iki okumada (20 ms) basılı olmalı
  const bool low = left() && hal_.button();
  const bool pressed = low && low_;
  low_ = low;
  if (pressed && !button_) {
    stop(false);
    // Röle servo hattını da keser: kol iner, yeri artık bilinmez
    bank_.fold();
  }
  button_ = pressed;

  drive(dt, now);
  servos(dt, attended(now));
  sensors(now);
  report(now);
  // Flash yazımı döngüyü birkaç ms durdurur, bu yüzden rover dururken yapılır
  const bool still = std::all_of(std::begin(wheels_), std::end(wheels_), [](const Wheel& w) { return w.speed() == 0; });
  if (dirty_ && still) {
    dirty_ = false;
    if (!hal_.save(settings_)) log("ayar kaydedilemedi");
  }
  ++tick_;
}

int32_t Board::forward(int i) {
  const int32_t n = hal_.encoder(i);
  return left() == static_cast<bool>(settings_.wheels >> (3 + i) & 1) ? -n : n;
}

void Board::drive(float dt, uint32_t now) {
  const bool live = driven(now);
  const float sign = left() ? 1.0f : -1.0f;  // sağ motorlar ayna konumdadır, ters döner
  const float volts = battery_ > 5 ? battery_ : BATTERY_NOMINAL;
  for (int i = 0; i < 3; ++i) {
    const int32_t count = forward(i);
    if (button_) {
      wheels_[i].cut(count);
      hal_.motor(i, 0, false);
      continue;
    }
    if (!live) wheels_[i].target(0);
    const float duty = wheels_[i].step({count, hal_.sense(i), volts, dt});
    hal_.motor(i, settings_.wheels >> i & 1 ? -sign * duty : sign * duty, wheels_[i].brake());
  }
}

void Board::servos(float dt, bool live) {
  if (!left()) return;
  if (!live) {
    bank_.freeze();
    drill_ = 0;
  }
  // Matkap yumuşak kalkar, komutla hemen durur
  drill_now_ = drill_ == 0 ? 0 : std::min(drill_now_ + 150 * dt, static_cast<float>(drill_));
  if (tick_ % 2) return;
  pwm_.poll(hal_.millis());
  bank_.step(2 * dt);
  for (int i = 0; i < ServoBank::N; ++i) {
    const bool on = bank_.active() >> i & 1;
    pwm_.pulse(static_cast<uint8_t>(JOINTS[i].channel[0]), on ? bank_.pulse(i) : 0);
    if (JOINTS[i].channel[1] >= 0) pwm_.pulse(static_cast<uint8_t>(JOINTS[i].channel[1]), on ? bank_.pulse(i, true) : 0);
  }
  pwm_.power(CH_LIGHT, light_);
  pwm_.power(CH_DRILL, static_cast<uint8_t>(drill_now_));
}

void Board::sensors(uint32_t now) {
  if (!left()) {
    imu_.poll(now);
    power_.poll(now);
    if (tick_ % 2 == 0)
      if (Imu::Sample s; imu_.read(s)) {
        msg::Imu m{now, {}, {}, {}, s.calib, s.temp};
        std::memcpy(m.quat, s.quat, sizeof(s.quat));
        std::memcpy(m.gyro, s.gyro, sizeof(s.gyro));
        std::memcpy(m.accel, s.accel, sizeof(s.accel));
        send(msg::IMU, m);
        // Dört sensör de tam kalibre olunca değerler bir kez karta yazılır, sonraki açılışta yüklenir
        if (s.calib == 0xFF && !settings_.imu_saved && imu_.harvest(settings_.imu)) {
          settings_.imu_saved = 1;
          dirty_ = true;
          log("IMU kalibrasyonu kaydedildi");
        }
      }
    if (tick_ % 10 == 3) {
      float v, a;
      if (power_.read(v, a)) {
        volts_ = v * settings_.volt_scale;
        amps_ = a * settings_.amp_scale;
        battery_ = volts_;
        energy_ += std::max(volts_ * amps_, 0.0f) * 10 * TICK / 3.6f;
        send(msg::POWER, msg::Power{static_cast<uint16_t>(clip<int32_t>(volts_ * 1000)), static_cast<int32_t>(std::lround(amps_ * 1000)), static_cast<uint32_t>(energy_)});
      }
    }
  }
  if (tick_ % 10 == 7) hal_.ping();
  if (tick_ % 10 == 5) {
    // Ses 20 derecede 343 m/s, yol gidiş dönüştür
    const auto mm = [&](int i) { return static_cast<uint16_t>(std::min(hal_.echo(i) * 0.1715f, 6000.0f)); };
    send(msg::RANGE, msg::Range{{mm(0), mm(1)}});
  }
  // Li-Po'yu korur: gerilim 5 saniye alt sınırın altında kalırsa motorlar kesilir. Ölçüm yoksa denetlenmez.
  if (tick_ % 10 == 0) {
    sag_ = battery_ > 5 && battery_ < BATTERY_CUTOFF ? sag_ + 10 * TICK : std::max(sag_ - 10 * TICK, 0.0f);
    if (sag_ > 5) low_battery_ = true;
    if (battery_ > BATTERY_CUTOFF + 0.6f) low_battery_ = false;
  }
}

uint16_t Board::flags() const {
  uint16_t f = 0;
  if (estop_) f |= bit(Flag::ESTOP);
  if (button_) f |= bit(Flag::BUTTON);
  if (!driven(hal_.millis())) f |= bit(Flag::TIMEOUT);
  if (low_battery_) f |= bit(Flag::LOW_BATTERY);
  if (radio_stop_) f |= bit(Flag::RADIO_STOP);
  for (int i = 0; i < 3; ++i) {
    if (wheels_[i].limited()) f |= bit(Flag::LIMITED);
    if (wheels_[i].noCurrent()) f |= bit(Flag::NO_CURRENT);
    if (wheels_[i].reversed()) f |= bit(Flag::ENCODER);
    if (wheels_[i].stalled()) f |= static_cast<uint16_t>(bit(Flag::STALL_FRONT) << i);
  }
  return f;
}

// ---------------------------------------------------------------- giden veriler

void Board::report(uint32_t now) {
  if (tick_ % 2 == 0) {
    msg::State s{};
    s.t_ms = now;
    for (int i = 0; i < 3; ++i) {
      s.count[i] = forward(i);
      s.speed[i] = clip<int16_t>(wheels_[i].speed() * 1000);
      s.current[i] = clip<int16_t>(wheels_[i].amps() * 1000);
      s.duty[i] = clip<int8_t>(wheels_[i].duty() * 100);
    }
    s.flags = flags();
    send(msg::STATE, s);
  }
  if (left() && tick_ % 5 == 1) {
    msg::Servo s{};
    for (int i = 0; i < ServoBank::N; ++i) s.pos[i] = clip<int16_t>(bank_.pos(i) * 100);
    s.active = bank_.active();
    s.moving = bank_.moving();
    s.light = light_;
    s.drill = static_cast<uint8_t>(drill_now_);
    send(msg::SERVO, s);
  }
  // Bilgisayar susarsa telsizden haber verilir. Yayın süresi %10 sınırının çok altındadır.
  if (!left() && heard_ && now - last_host_ > 3000 && (!last_notice_ || now - last_notice_ > 10000)) {
    last_notice_ = now;
    char text[48];
    std::snprintf(text, sizeof(text), "IGDIR KART: bilgisayar sessiz, %.1f V", static_cast<double>(volts_));
    radioLine(text);
  }
}

void Board::hello() {
  const uint32_t now = hal_.millis();
  msg::Hello h{};
  h.proto = msg::VERSION;
  h.side = static_cast<uint8_t>(side_);
  h.firmware = FIRMWARE;
  h.uptime_ms = now;
  h.reset = hal_.resetReason();
  if (left() && pwm_.ok()) h.devices |= bit(msg::Device::SERVO_DRIVER);
  if (imu_.ok()) h.devices |= bit(msg::Device::IMU);
  if (power_.ok()) h.devices |= bit(msg::Device::POWER_METER);
  if (got_gnss_ && now - last_gnss_ < 5000) h.devices |= bit(msg::Device::GNSS);
  if (got_radio_ && now - last_radio_ < 30000) h.devices |= bit(msg::Device::RADIO);
  // Hattın tamamı değil, takılı olabilecek adresler sorulur; tarama denetim döngüsünü bekletmez
  int k = 0;
  for (uint8_t a : {uint8_t{0x28}, uint8_t{0x29}, uint8_t{0x40}, uint8_t{0x41}, uint8_t{0x44}, uint8_t{0x45}})
    if (hal_.i2c().probe(a)) h.i2c[k++] = a;
  send(msg::HELLO, h);
}

void Board::settings() {
  msg::Settings s{};
  s.volt_scale = settings_.volt_scale;
  s.amp_scale = settings_.amp_scale;
  std::copy(std::begin(settings_.zero), std::end(settings_.zero), s.zero);
  s.invert = settings_.invert;
  s.wheels = settings_.wheels;
  s.imu_saved = settings_.imu_saved;
  send(msg::SETTINGS, s);
}

void Board::log(const char* text) { send(msg::LOG, text, std::min(std::strlen(text), msg::MAX_PAYLOAD)); }

void Board::radioLine(const char* text) {
  char line[64];
  const int n = std::snprintf(line, sizeof(line), "%s\n", text);
  hal_.radio(reinterpret_cast<const uint8_t*>(line), std::min(static_cast<size_t>(n), sizeof(line) - 1));
}

void Board::send(msg::Id id, const void* body, size_t n) {
  uint8_t out[MAX_FRAME];
  hal_.host(out, encode(id, seq_++, body, n, out));
}

}  // namespace igdir
