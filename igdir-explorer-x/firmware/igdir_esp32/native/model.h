/// Bilgisayarda çalışan sanal rover: iki kartın donanım katmanı ile basit bir motor, gövde, batarya ve sensör modeli.
/// Kart yazılımı (`igdir_core`) burada ESP32'dekiyle birebir aynı koddur, yalnız donanım taklit edilir.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <deque>
#include <functional>
#include <map>
#include <random>
#include <string>
#include <vector>

#include "igdir/board.h"

namespace sim {

using namespace igdir;

struct Physics {
  // rover_spec.json kütle ve ölçüleri; sürtünme değerleri simülasyondaki sert zeminle aynı mertebede
  static constexpr double MASS = 20.9, R = 0.1, TRACK = 0.62, G = 9.81, CRR = 0.05;
  static constexpr double SLIP_TRACK = 1.45;  // kayarak dönüşte etkin iz genişliği / gerçek iz
  static constexpr double J_WHEEL = 0.02;     // motor ve teker ataleti, çıkış milinde kg m2

  double t = 0, x = 0, y = 0, yaw = 0, v = 0, w = 0, slope = 0;
  double omega[2][3] = {}, angle[2][3] = {}, duty[2][3] = {}, amps[2][3] = {};
  bool brake[2][3] = {};
  bool power = true;     // acil durdurma rölesi çekili
  bool lifted = false;   // rover takoz üstünde, tekerler boşta
  double soc_v = 12.4, bus_v = 12.4, bus_a = 1.4, load_a = 1.4;
  double jam[2][3] = {};  // sıkışan teker: ek direnç momenti (N m)

  void step(double dt) {
    double total = load_a;
    for (int s = 0; s < 2; ++s) {
      double push = 0;
      for (int m = 0; m < 3; ++m) {
        const double e = cfg::MOTOR_KE * omega[s][m];
        // Köprü sürüşte yalnız kendi yönünde akım geçirir, fren kipinde ters yönde. Enerji yokken teker boşa döner.
        double i = (duty[s][m] * bus_v - e) / cfg::MOTOR_R;
        const bool with = i * duty[s][m] > 0;
        if (!power || (brake[s][m] ? with : !with)) i = 0;
        amps[s][m] = i;
        total += i * duty[s][m];
        const double load = lifted ? 0 : MASS * G / 6;
        const double friction = cfg::MOTOR_KT * cfg::NO_LOAD_A + jam[s][m] + load * R * (CRR + 0.35 * std::min(std::fabs(w) * 2, 1.0));
        const double pull = cfg::MOTOR_KT * i - load * std::sin(slope) * R;
        const double inertia = J_WHEEL + (lifted ? 0 : MASS * R * R / 6);
        // Durağan sürtünme: moment yetmiyorsa teker kımıldamaz
        if (std::fabs(omega[s][m]) < 1e-3 && std::fabs(pull) < friction) {
          omega[s][m] = 0;
        } else {
          const double sign = omega[s][m] != 0 ? std::copysign(1.0, omega[s][m]) : std::copysign(1.0, pull);
          const double next = omega[s][m] + (pull - sign * friction) / inertia * dt;
          omega[s][m] = next * sign < 0 && std::fabs(pull) < friction ? 0 : next;
        }
        push += omega[s][m];
      }
      // Aynı yandaki tekerler zemin üzerinden birbirini sürükler
      const double mean = push / 3;
      for (int m = 0; m < 3; ++m) {
        if (jam[s][m] == 0 && !lifted) omega[s][m] += (mean - omega[s][m]) * std::min(dt / 0.05, 1.0);
        angle[s][m] += omega[s][m] * dt;
      }
    }
    const auto side = [&](int s) { return (omega[s][0] + omega[s][1] + omega[s][2]) / 3 * R; };
    v = lifted ? 0 : (side(0) + side(1)) / 2;
    w = lifted ? 0 : (side(1) - side(0)) / (TRACK * SLIP_TRACK);
    yaw += w * dt;
    x += v * std::cos(yaw) * dt;
    y += v * std::sin(yaw) * dt;
    bus_a += (total - bus_a) * std::min(dt / 0.02, 1.0);
    bus_v = soc_v - bus_a * 0.018;
    t += dt;
  }
};

/// Kayıt düzeyinde taklit edilen I2C aygıtları
class Bus : public I2c {
 public:
  Bus(Physics& p, bool left) : p_(p), left_(left) {}
  std::map<uint8_t, bool> present;  // adres -> takılı mı
  std::map<int, int> channel;       // PCA9685 kanalı -> darbe (tick), -1 kapalı, 4096 tam açık
  bool bno_ready = true;
  uint8_t calib = 0xFF;
  double shunt_scale = 1, volt_scale = 1;

  bool probe(uint8_t a) override { return present.count(a) && present[a]; }

  bool write(uint8_t a, uint8_t reg, const uint8_t* d, size_t n) override {
    if (!probe(a)) return false;
    if (left_ && a == 0x40) {
      if (reg == 0x00) mode_ = d[0];
      if (reg == 0xFA)
        for (int c = 0; c < 16; ++c) channel[c] = -1;
      if (reg >= 0x06 && reg < 0x46 && n == 4) channel[(reg - 6) / 4] = d[1] & 0x10 ? 4096 : d[3] & 0x10 ? -1 : d[2] | d[3] << 8;
    } else if (!left_ && a == 0x28) {
      if (reg == 0x3D) bno_mode_ = d[0];
    }
    return true;
  }

  bool read(uint8_t a, uint8_t reg, uint8_t* d, size_t n) override {
    if (!probe(a)) return false;
    std::memset(d, 0, n);
    if (left_ && a == 0x40 && reg == 0) d[0] = mode_;
    if (!left_ && a == 0x40) {
      const auto put = [&](int v) { d[0] = static_cast<uint8_t>(v >> 8), d[1] = static_cast<uint8_t>(v); };
      if (reg == 0xFE) put(0x5449);
      if (reg == 0x01) put(static_cast<int16_t>(p_.bus_a * shunt_scale * cfg::SHUNT_OHM / 2.5e-6));
      if (reg == 0x02) put(static_cast<int>(p_.bus_v * volt_scale / 1.25e-3));
    }
    if (!left_ && a == 0x28) {
      uint8_t r[0x80] = {0xA0};
      const auto put = [&](int k, double v) {
        const auto i = static_cast<int16_t>(std::lround(v));
        r[k] = static_cast<uint8_t>(i), r[k + 1] = static_cast<uint8_t>(i >> 8);
      };
      if (bno_mode_ == 0x0C) {
        // Burun yukarı artı eğim: ROS'ta y ekseni çevresinde eksi dönüş
        const double cy = std::cos(p_.yaw / 2), sy = std::sin(p_.yaw / 2), cp = std::cos(-p_.slope / 2), sp = std::sin(-p_.slope / 2);
        put(0x20, cy * cp * 16384), put(0x22, -sy * sp * 16384), put(0x24, cy * sp * 16384), put(0x26, sy * cp * 16384);
        put(0x18, p_.w * 57.29578 * 16);
      }
      r[0x34] = 27, r[0x35] = calib;
      if (reg + n <= sizeof(r)) std::memcpy(d, r + reg, n);
    }
    return true;
  }

 private:
  Physics& p_;
  bool left_;
  uint8_t mode_ = 0x11, bno_mode_ = 0;
};

class VirtualHal : public Hal {
 public:
  VirtualHal(Physics& p, msg::Side side) : p_(p), s_(static_cast<int>(side)), bus(p, side == msg::Side::SOL) {
    if (s_ == 0)
      bus.present[0x40] = true;
    else
      bus.present[0x28] = bus.present[0x40] = true;
  }
  std::function<void(const uint8_t*, size_t)> to_host, to_radio;
  std::string store;  // kalıcı ayarların dosyası, boşsa bellekte
  bool pressed = false;
  double range[2] = {0, 0};  // m, 0 yankı yok
  bool swapped[3] = {}, broken[3] = {};  // uçları ters motor, kopuk enkoder

  uint32_t millis() override { return static_cast<uint32_t>(p_.t * 1000); }
  // Sağ motorlar ayna konumda: teker ileri dönerken enkoder geri sayar
  int32_t encoder(int m) override { return broken[m] ? 0 : static_cast<int32_t>(std::floor(mirror() * p_.angle[s_][m] / 6.283185307 * cfg::COUNTS_PER_REV)); }
  // Akım çıkışı fren kipinde sıfırdır
  float sense(int m) override { return p_.brake[s_][m] ? 0 : static_cast<float>(std::fabs(p_.amps[s_][m] * p_.duty[s_][m]) * cfg::CS_V_PER_A); }
  void motor(int m, float duty, bool brake) override {
    p_.duty[s_][m] = mirror() * (swapped[m] ? -duty : duty);
    p_.brake[s_][m] = brake;
  }
  bool button() override { return pressed; }
  I2c& i2c() override { return bus; }
  void ping() override {}
  uint32_t echo(int i) override { return static_cast<uint32_t>(range[i] * 1000 / 0.1715); }
  void host(const uint8_t* d, size_t n) override {
    if (to_host) to_host(d, n);
  }
  void radio(const uint8_t* d, size_t n) override {
    if (to_radio) to_radio(d, n);
  }
  bool load(Settings& s) override {
    if (store.empty()) {
      if (memory_.empty()) return false;
      std::memcpy(&s, memory_.data(), sizeof(s));
      return true;
    }
    FILE* f = std::fopen(store.c_str(), "rb");
    if (!f) return false;
    const bool ok = std::fread(&s, sizeof(s), 1, f) == 1;
    std::fclose(f);
    return ok;
  }
  bool save(const Settings& s) override {
    if (store.empty()) {
      memory_.assign(reinterpret_cast<const char*>(&s), sizeof(s));
      return true;
    }
    FILE* f = std::fopen(store.c_str(), "wb");
    if (!f) return false;
    const bool ok = std::fwrite(&s, sizeof(s), 1, f) == 1;
    return std::fclose(f) == 0 && ok;
  }
  uint8_t resetReason() override { return 1; }

 private:
  double mirror() const { return s_ ? -1 : 1; }
  Physics& p_;
  int s_;
  std::string memory_;

 public:
  Bus bus;
};

/// İki kart ve ortak fizik
struct Rover {
  Physics physics;
  VirtualHal hal[2] = {{physics, msg::Side::SOL}, {physics, msg::Side::SAG}};
  Board board[2] = {{msg::Side::SOL, hal[0]}, {msg::Side::SAG, hal[1]}};

  void begin() {
    for (Board& b : board) b.begin();
  }
  /// 10 ms ilerletir
  void tick() {
    physics.power = !hal[0].pressed;
    for (int k = 0; k < 10; ++k) physics.step(0.001);
    for (Board& b : board) b.tick();
  }
};

}  // namespace sim
