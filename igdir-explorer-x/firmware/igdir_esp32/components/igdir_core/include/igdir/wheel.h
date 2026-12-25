/// Bir tekerin hız döngüsü: rampa, ileri besleme + PI, akım sınırı, yerinde tutma ve sıkışma koruması.
#pragma once
#include <cstdint>

#include "igdir/config.h"

namespace igdir {

/// Motor akımını sürekli sınırda tutar, kısa süre tepe akımına izin verir (I²t).
class CurrentGuard {
 public:
  /// Son akıma göre şu an izin verilen en büyük akım (A)
  float allow(float amps, float dt);
  void reset() { heat_ = 0, tripped_ = false; }

 private:
  float heat_ = 0;
  bool tripped_ = false;
};

class Wheel {
 public:
  struct Input {
    int32_t count;    // ileri dönüşte artan enkoder sayımı
    float sense;      // sürücünün akım çıkışının ortalaması (V), ölçüm yoksa eksi
    float battery;    // V
    float dt;         // s
  };

  /// Hedef hız (rad/s). Rampa `step` içinde uygulanır.
  void target(float rad_s);
  /// Rampayı atlayıp hedefi hemen sıfıra çeker ve tekeri yerinde tutar.
  void halt();
  /// Motor hattı enerjisizken çağrılır: çıkış sıfırlanır, enerji gelince teker yerinden oynamaz.
  void cut(int32_t count);
  /// PWM oranı (-1..1) döndürür.
  float step(const Input& in);

  float speed() const { return speed_; }
  float amps() const { return amps_; }
  float duty() const { return duty_; }
  bool limited() const { return limited_; }
  /// Gerilim uygulandığı hâlde akım çekilmiyor: sigorta, röle ya da kopuk kablo
  bool noCurrent() const { return fault_ == Fault::NoCurrent; }
  /// Enkoder motorun tersine sayıyor
  bool reversed() const { return fault_ == Fault::Reversed; }
  bool stalled() const { return fault_ == Fault::Stall; }
  /// Motor uçlarını kısa devre ederek frenleme gerekiyor mu (bkz. Hal::motor)
  bool brake() const { return brake_; }

 private:
  static constexpr int WINDOW = 5;  // hız, son 5 örneğin farkından
  enum class Fault : uint8_t { None, Stall, NoCurrent, Reversed };

  void measure(const Input& in);
  void ramp(float dt);

  CurrentGuard guard_;
  int32_t past_[WINDOW] = {};
  int filled_ = 0, at_ = 0;
  int32_t hold_ = 0;
  bool holding_ = false, limited_ = false, brake_ = false;
  Fault fault_ = Fault::None;
  float target_ = 0, ref_ = 0, speed_ = 0, amps_ = 0, duty_ = 0;
  float integral_ = 0, trim_ = 0, stuck_ = 0, dead_ = 0, accel_ = 0;
};

}  // namespace igdir
