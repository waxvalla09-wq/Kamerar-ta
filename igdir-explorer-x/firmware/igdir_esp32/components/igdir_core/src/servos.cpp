#include "igdir/servos.h"

#include <algorithm>
#include <cmath>

namespace igdir {
namespace {

using namespace cfg;

constexpr float DEG = 57.29578f;
constexpr float RAMP_S = 0.25f;  // tam hıza çıkma süresi

bool inside(const Joint& j, float pos) { return pos >= j.lo - 0.01f && pos <= j.hi + 0.01f; }

}  // namespace

bool ServoBank::move(int joint, float pos, float speed) {
  if (joint < 0 || joint >= N || !std::isfinite(pos) || !inside(JOINTS[joint], pos)) return false;
  const float top = JOINTS[joint].speed;
  s_[joint].target = pos;
  s_[joint].speed = speed > 0 ? std::min(speed, top) : top;
  active_ |= 1u << joint;
  return true;
}

bool ServoBank::moveTogether(uint16_t mask, const float (&pos)[N]) {
  float time = 0;
  for (int i = 0; i < N; ++i) {
    if (!(mask >> i & 1)) continue;
    if (!std::isfinite(pos[i]) || !inside(JOINTS[i], pos[i])) return false;
    time = std::max(time, std::fabs(pos[i] - s_[i].pos) / JOINTS[i].speed);
  }
  for (int i = 0; i < N; ++i)
    if (mask >> i & 1) move(i, pos[i], time > 0 ? std::max(std::fabs(pos[i] - s_[i].pos) / time, 0.5f) : 0);
  return true;
}

void ServoBank::release(uint16_t mask) {
  for (int i = 0; i < N; ++i)
    if (mask >> i & 1) s_[i].target = s_[i].pos, s_[i].vel = 0;
  active_ &= ~mask;
}

void ServoBank::freeze() {
  for (State& s : s_) {
    // Frenleme yolu kadar ileride durur, geri sıçramaz
    const float acc = std::max(s.speed, 1.0f) / RAMP_S;
    const float stop = s.pos + std::copysign(s.vel * s.vel / (2 * acc), s.vel);
    if (std::fabs(s.target - s.pos) > std::fabs(stop - s.pos)) s.target = stop;
  }
}

void ServoBank::fold() {
  for (int i = 0; i < N; ++i) s_[i] = {JOINTS[i].home, JOINTS[i].home, 0, JOINTS[i].speed};
  active_ = 0;
}

void ServoBank::step(float dt) {
  for (int i = 0; i < N; ++i) {
    State& s = s_[i];
    const float err = s.target - s.pos;
    const float acc = s.speed / RAMP_S;
    if (std::fabs(err) < 0.02f && std::fabs(s.vel) < acc * dt * 1.5f) {
      s.pos = s.target;
      s.vel = 0;
      continue;
    }
    const float want = std::copysign(std::min(s.speed, std::sqrt(2 * acc * std::fabs(err))), err);
    s.vel += std::clamp(want - s.vel, -acc * dt, acc * dt);
    // Son adımda hedefi aşmaz
    const float move = s.vel * dt;
    s.pos += move * err > 0 && std::fabs(move) > std::fabs(err) ? err : move;
    s.pos = std::clamp(s.pos, JOINTS[i].lo, JOINTS[i].hi);
  }
}

uint16_t ServoBank::moving() const {
  uint16_t m = 0;
  for (int i = 0; i < N; ++i)
    if (s_[i].vel != 0 || s_[i].pos != s_[i].target) m |= 1u << i;
  return m;
}

float ServoBank::pulse(int joint, bool second) const {
  const Joint& j = JOINTS[joint];
  // Pençede konum mm'dir: kol açısı, parmağın yarı açıklığından bulunur
  const float angle = j.claw_len > 0 ? DEG * std::asin(std::clamp((s_[joint].pos / 2 - j.claw_y0) / j.claw_len, -1.0f, 1.0f)) : s_[joint].pos;
  float turn = (angle - zero[joint] - j.center) / j.ratio;
  if (invert >> joint & 1) turn = -turn;
  const float mid = (PULSE_LO + PULSE_HI) / 2;
  const float off = std::clamp(turn * (PULSE_HI - PULSE_LO) / j.span, PULSE_LO - mid, PULSE_HI - mid);
  return second ? mid - off : mid + off;
}

}  // namespace igdir
