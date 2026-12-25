/// Eklemlerin hız ve ivme sınırlı hareketi, eklem açısından servo darbesine çevrim.
#pragma once
#include <cstdint>

#include "igdir/config.h"

namespace igdir {

class ServoBank {
 public:
  static constexpr int N = cfg::JOINT_COUNT;

  ServoBank() { fold(); }

  /// Tek eklem. Hız 0 ise eklemin varsayılan hızı. Sınır dışı istek reddedilir (false).
  bool move(int joint, float pos, float speed);
  /// Seçilen eklemler aynı anda varır. Biri bile sınır dışındaysa hiçbiri oynamaz.
  bool moveTogether(uint16_t mask, const float (&pos)[N]);
  /// Sinyali keser, servo boşa çıkar.
  void release(uint16_t mask);
  /// Bulunduğu yerde yavaşlayıp durur, sinyal sürer.
  void freeze();
  /// Servolar konum bildirmez: enerji kesildikten sonra kolun elle katlandığı varsayılır.
  void fold();
  void step(float dt);

  float pos(int joint) const { return s_[joint].pos; }
  uint16_t active() const { return active_; }
  uint16_t moving() const;

  /// Eklemin servo kanalındaki darbe (µs). `second` karşılıklı çalışan ikinci servo.
  float pulse(int joint, bool second = false) const;

  float zero[N] = {};     // eklem komuttan bu kadar fazla gidiyor (derece)
  uint16_t invert = 0;    // montajda ters dönen servolar

 private:
  struct State {
    float pos, target, vel, speed;
  };
  State s_[N] = {};
  uint16_t active_ = 0;
};

}  // namespace igdir
