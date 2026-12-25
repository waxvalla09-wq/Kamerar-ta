#include "igdir/wheel.h"

#include <algorithm>
#include <cmath>

namespace igdir {
namespace {

using namespace cfg;

constexpr float RAD_PER_COUNT = 6.2831853f / COUNTS_PER_REV;
constexpr float KP = 0.16f;     // PWM oranı / (rad/s)
constexpr float KI = 0.9f;      // PWM oranı / rad
constexpr float KHOLD = 4.0f;   // PWM oranı / rad, dururken konum hatası
constexpr float KDAMP = 0.12f;  // PWM oranı / (rad/s), dururken sönüm

}  // namespace

float CurrentGuard::allow(float amps, float dt) {
  constexpr float cap = (CURRENT_PEAK * CURRENT_PEAK - CURRENT_LIMIT * CURRENT_LIMIT) * CURRENT_PEAK_S;
  heat_ = std::clamp(heat_ + (amps * amps - CURRENT_LIMIT * CURRENT_LIMIT) * dt, 0.0f, cap);
  if (heat_ >= cap) tripped_ = true;
  if (heat_ < 0.4f * cap) tripped_ = false;
  return tripped_ ? CURRENT_LIMIT : CURRENT_PEAK;
}

void Wheel::target(float rad_s) {
  target_ = std::clamp(rad_s, -MAX_WHEEL, MAX_WHEEL);
  // Kesilen motor, hedef sıfıra inmeden yeniden denenmez
  if (target_ == 0) fault_ = Fault::None, stuck_ = dead_ = 0;
}

void Wheel::halt() {
  target(0);
  ref_ = 0;
}

void Wheel::cut(int32_t count) {
  target_ = ref_ = integral_ = duty_ = amps_ = stuck_ = trim_ = dead_ = accel_ = 0;
  hold_ = count;
  holding_ = true;
  filled_ = 0;  // hız penceresi enerji geldiğinde baştan dolar, eski sayımlar sahte hız üretmez
  limited_ = brake_ = false;
  fault_ = Fault::None;
  guard_.reset();
}

void Wheel::measure(const Input& in) {
  if (!filled_) {
    std::fill(past_, past_ + WINDOW, in.count);
    hold_ = in.count;
    holding_ = true;
    filled_ = 1;
  }
  const int32_t moved = in.count - past_[at_];
  past_[at_] = in.count;
  at_ = (at_ + 1) % WINDOW;
  speed_ = static_cast<float>(moved) * RAD_PER_COUNT / (WINDOW * in.dt);
}

void Wheel::ramp(float dt) {
  const bool slowing = ref_ != 0 && (std::fabs(target_) < std::fabs(ref_) || target_ * ref_ < 0);
  // Yön değişirken önce sıfıra inilir, hızlanma rampası oradan başlar
  const float aim = target_ * ref_ < 0 ? 0 : target_;
  const float step = (slowing ? DECEL : ACCEL) * dt;
  const float change = std::clamp(aim - ref_, -step, step);
  ref_ += change;
  accel_ = change / dt;
}

float Wheel::step(const Input& in) {
  measure(in);
  ramp(in.dt);
  const float v = std::max(in.battery, 6.0f);
  const float model = (duty_ * v - MOTOR_KE * speed_) / MOTOR_R;
  // Sürücünün akım çıkışı yalnız köprü iletimdeyken geçerlidir: ortalama, PWM oranına bölünür
  const bool measured = in.sense >= 0 && !brake_ && std::fabs(duty_) > 0.08f;
  const float seen = measured ? in.sense / CS_V_PER_A / std::fabs(duty_) : std::fabs(model);
  amps_ += (std::copysign(seen, duty_) - amps_) * std::min(in.dt / 0.03f, 1.0f);

  const float ceiling = guard_.allow(std::max(std::fabs(amps_), std::fabs(model)), in.dt);
  // Ölçülen akım hesabı aşıyorsa sınır biraz daha indirilir
  trim_ = std::clamp(trim_ + (std::fabs(amps_) - ceiling) * 2.0f * in.dt, 0.0f, 0.7f * ceiling);
  const float allowed = ceiling - trim_;

  // Gerilim ve enkoder yüksek akım gösteriyor ama ölçülen akım yok: hat enerjisiz, kablo kopuk ya da enkoder ters.
  // Motor bırakılır; yoksa biriken komut enerji geri gelince tekeri fırlatır, ters enkoder de motoru kaçırır.
  dead_ = measured && std::fabs(model) > 1 && seen < 0.2f * std::fabs(model) ? dead_ + in.dt : 0;
  if (dead_ > 0.1f) fault_ = speed_ * duty_ < 0 && std::fabs(speed_) > 0.3f ? Fault::Reversed : Fault::NoCurrent;
  if (fault_ != Fault::None) {
    ref_ = integral_ = 0;
    limited_ = false;
    brake_ = true;  // yokuşta geri kaymasın diye uçlar kısa devre
    return duty_ = 0;
  }

  float u;
  if (ref_ == 0 && target_ == 0) {
    if (!holding_ && std::fabs(speed_) < 0.3f) holding_ = true, hold_ = in.count, integral_ = 0;
    u = holding_ ? KHOLD * static_cast<float>(hold_ - in.count) * RAD_PER_COUNT - KDAMP * speed_ : -KP * 2 * speed_;
    // Zorla itilen rover eski yerine sıçramaz: tutma noktası en çok 0,2 rad geride kalır
    const int32_t slack = static_cast<int32_t>(0.2f / RAD_PER_COUNT);
    if (holding_) hold_ = std::clamp(hold_, in.count - slack, in.count + slack);
  } else {
    if (holding_) holding_ = false, integral_ = 0;
    const float err = ref_ - speed_;
    const float ff = (MOTOR_KE * ref_ + MOTOR_R * (std::copysign(NO_LOAD_A, ref_) + WHEEL_INERTIA * accel_ / MOTOR_KT)) / v;
    if (!limited_ || err * duty_ < 0) integral_ = std::clamp(integral_ + KI * err * in.dt, -0.8f, 0.8f);
    u = ff + KP * err + integral_;
  }

  // Motor denkleminden: bu hızda izin verilen akımı aşmayan gerilim aralığı
  const float lo = std::max((MOTOR_KE * speed_ - MOTOR_R * allowed) / v, -1.0f);
  const float hi = std::min((MOTOR_KE * speed_ + MOTOR_R * allowed) / v, 1.0f);
  const float out = std::clamp(u, std::min(lo, hi), std::max(lo, hi));
  limited_ = out != u;

  const bool stuck = !holding_ && limited_ && std::fabs(ref_) > 0.3f && std::fabs(speed_) < 0.1f * std::fabs(ref_);
  stuck_ = stuck ? stuck_ + in.dt : std::max(stuck_ - 2 * in.dt, 0.0f);
  if (stuck_ > STALL_CUT_S) {
    fault_ = Fault::Stall;
    brake_ = true;
    return duty_ = 0;
  }
  brake_ = out * speed_ >= 0 && std::fabs(out) * v < MOTOR_KE * std::fabs(speed_);
  return duty_ = out;
}

}  // namespace igdir
