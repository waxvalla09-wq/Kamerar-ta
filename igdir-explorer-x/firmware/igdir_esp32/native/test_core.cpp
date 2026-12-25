/// Kart yazılımının bilgisayarda koşan testleri. Donanım taklit edilir, denenen kod ESP32'ye yüklenenle aynıdır.
///   g++ -std=c++20 -O1 -Icomponents/igdir_core/include -Inative native/test_core.cpp components/igdir_core/src/*.cpp -o /tmp/test_core && /tmp/test_core
#include <cstdlib>

#include "model.h"

namespace {

using namespace igdir;
using msg::Flag;

int failures = 0, checks = 0;
const char* current = "";

#define CHECK(cond)                                                       \
  do {                                                                    \
    ++checks;                                                             \
    if (!(cond)) {                                                        \
      ++failures;                                                         \
      std::printf("  HATA %s:%d  %s\n", current, __LINE__, #cond);        \
    }                                                                     \
  } while (0)
#define NEAR(a, b, tol)                                                                                       \
  do {                                                                                                        \
    ++checks;                                                                                                 \
    const double x_ = (a), y_ = (b);                                                                          \
    if (!(std::fabs(x_ - y_) <= (tol))) {                                                                     \
      ++failures;                                                                                             \
      std::printf("  HATA %s:%d  %s = %.4f, beklenen %.4f ± %.4f\n", current, __LINE__, #a, x_, y_, double(tol)); \
    }                                                                                                         \
  } while (0)

/// Bilgisayar tarafı: komut yollar, son mesajları saklar
struct Bench {
  sim::Rover rover;
  Decoder decoder[2];
  msg::State state[2] = {};
  msg::Servo servo{};
  msg::Imu imu{};
  msg::Power power{};
  msg::Range range[2] = {};
  msg::Hello hello[2] = {};
  msg::Settings settings{};
  std::deque<msg::Ack> acks;
  std::string radio, logs, nmea;
  float target[2][3] = {};
  bool talking = true;
  uint16_t battery_mv = 0;
  uint8_t seq = 0;
  int n = 0;

  Bench() {
    for (int s = 0; s < 2; ++s) {
      rover.hal[s].to_host = [this, s](const uint8_t* d, size_t k) {
        Frame f;
        for (size_t i = 0; i < k; ++i)
          if (decoder[s].push(d[i], f)) receive(s, f);
      };
      rover.hal[s].to_radio = [this](const uint8_t* d, size_t k) { radio.append(reinterpret_cast<const char*>(d), k); };
    }
    rover.begin();
  }
  void receive(int s, const Frame& f) {
    const auto put = [&](auto& out) {
      CHECK(f.size == sizeof(out));
      std::memcpy(&out, f.data, sizeof(out));
    };
    switch (f.type) {
      case msg::STATE: return put(state[s]);
      case msg::SERVO: return put(servo);
      case msg::IMU: return put(imu);
      case msg::POWER: return put(power);
      case msg::RANGE: return put(range[s]);
      case msg::HELLO: return put(hello[s]);
      case msg::SETTINGS: return put(settings);
      case msg::ACK: {
        msg::Ack a;
        put(a);
        acks.push_back(a);
        return;
      }
      case msg::LOG: logs.append(reinterpret_cast<const char*>(f.data), f.size); return;
      case msg::GNSS: nmea.append(reinterpret_cast<const char*>(f.data), f.size); return;
      default: return;
    }
  }
  template <class T>
  msg::Result ask(int s, msg::Id id, const T& body) {
    acks.clear();
    raw(s, id, &body, sizeof(body));
    return acks.empty() ? msg::Result::OK : static_cast<msg::Result>(acks.back().code);
  }
  msg::Result ask(int s, msg::Id id) {
    acks.clear();
    raw(s, id, nullptr, 0);
    return acks.empty() ? msg::Result::OK : static_cast<msg::Result>(acks.back().code);
  }
  void raw(int s, msg::Id id, const void* body, size_t k) {
    uint8_t out[MAX_FRAME];
    const size_t len = encode(id, seq++, body, k, out);
    rover.board[s].onHost(out, len);
  }
  void go(float left, float right) {
    for (int m = 0; m < 3; ++m) target[0][m] = left, target[1][m] = right;
  }
  /// Süreyi ilerletir; bilgisayar 20 Hz komut yollar
  void run(double seconds, const std::function<void()>& each = {}) {
    for (int k = 0; k < static_cast<int>(seconds * 100 + 0.5); ++k, ++n) {
      if (talking && n % 5 == 0)
        for (int s = 0; s < 2; ++s) {
          msg::Drive d{};
          for (int m = 0; m < 3; ++m) d.speed[m] = static_cast<int16_t>(target[s][m] * 1000);
          d.battery_mv = battery_mv ? battery_mv : power.mv;
          raw(s, msg::DRIVE, &d, sizeof(d));
        }
      rover.tick();
      if (each) each();
    }
  }
  bool has(int s, Flag f) const { return state[s].flags & static_cast<uint16_t>(f); }
  sim::Physics& p() { return rover.physics; }
};

std::string nmea(const std::string& body) {
  uint8_t sum = 0;
  for (char c : body) sum ^= static_cast<uint8_t>(c);
  char end[8];
  std::snprintf(end, sizeof(end), "*%02X\r\n", sum);
  return "$" + body + end;
}

int tick(double us) { return static_cast<int>(std::lround(us * 1e-6 * 50 * 4096)); }

// ------------------------------------------------------------------ testler

void cerceve() {
  std::mt19937 rng(7);
  Decoder d;
  Frame f;
  for (int k = 0; k < 2000; ++k) {
    uint8_t body[msg::MAX_PAYLOAD], out[MAX_FRAME];
    const size_t n = rng() % (sizeof(body) + 1);
    for (size_t i = 0; i < n; ++i) body[i] = rng() % 3 ? static_cast<uint8_t>(rng()) : 0;
    const size_t len = encode(0x42, static_cast<uint8_t>(k), body, n, out);
    CHECK(std::find(out, out + len - 1, 0) == out + len - 1);  // sıfır yalnız sonda
    bool got = false;
    for (size_t i = 0; i < len; ++i) got |= d.push(out[i], f);
    CHECK(got && f.type == 0x42 && f.seq == static_cast<uint8_t>(k) && f.size == n && std::memcmp(f.data, body, n) == 0);
  }
  CHECK(d.errors == 0);
  // Bozuk bayt çerçeveyi düşürür, sonraki çerçeve sağlam alınır
  uint8_t out[MAX_FRAME];
  const size_t len = encode(1, 2, "abc", 3, out);
  out[2] ^= 0x10;
  for (size_t i = 0; i < len; ++i) CHECK(!d.push(out[i], f));
  CHECK(d.errors == 1);
  for (int i = 0; i < 700; ++i) d.push(static_cast<uint8_t>(1 + i % 200), f);
  d.push(0, f);
  CHECK(d.errors == 2);
  encode(9, 9, "xyz", 3, out);
  bool got = false;
  for (size_t i = 0; i < MAX_FRAME && !got; ++i) got = d.push(out[i], f);
  CHECK(got && f.type == 9);
  uint8_t big[msg::MAX_PAYLOAD + 1] = {};
  CHECK(encode(1, 0, big, sizeof(big), out) == 0);
}

void hiz_dongusu() {
  Bench b;
  b.run(1.0);
  CHECK(b.p().v == 0);
  b.go(3, 3);
  double t90 = 0, top = 0;
  const double t0 = b.p().t;
  b.run(3.0, [&] {
    if (!t90 && b.p().v > 0.27) t90 = b.p().t - t0;
    top = std::max(top, b.p().v);
  });
  NEAR(b.p().v, 0.30, 0.006);
  NEAR(t90, 0.675, 0.15);  // 0,4 m/s2 rampa
  NEAR(top, 0.30, 0.02);
  for (int s = 0; s < 2; ++s)
    for (int m = 0; m < 3; ++m) {
      NEAR(b.state[s].speed[m], 3000, 80);
      CHECK(b.state[s].count[m] > 1000);  // iki yanda da ileri dönüş artı sayar
    }
  CHECK(!b.has(0, Flag::TIMEOUT) && !b.has(0, Flag::LIMITED));
  // Düşük hızda takılmadan döner
  b.go(0.5, 0.5);
  b.run(2.0);
  double lo = 9, hi = 0;
  b.run(2.0, [&] { lo = std::min(lo, b.p().v), hi = std::max(hi, b.p().v); });
  CHECK(lo > 0.035 && hi < 0.065);
  // Bırakınca 0,5 saniyede durur
  b.go(5, 5);
  b.run(3.0);
  NEAR(b.p().v, 0.5, 0.01);
  b.go(0, 0);
  b.run(0.65);
  NEAR(b.p().v, 0, 0.02);
  const double x = b.p().x;
  b.run(2.0);
  NEAR(b.p().x, x, 0.01);
}

void donus() {
  Bench b;
  b.go(-2, 2);
  b.run(3.0);
  CHECK(b.p().w > 0.3 && std::fabs(b.p().v) < 0.01);
  CHECK(b.state[0].count[1] < 0 && b.state[1].count[1] > 0);
  NEAR(b.imu.gyro[2] / 16.0, b.p().w * 57.3, 1.0);
  // Yön değişiminde önce durur: işaret değişirken hız sıçramaz
  double jump = 0, last = b.p().omega[0][1];
  b.go(3, 3);
  b.run(2.0, [&] { jump = std::max(jump, std::fabs(b.p().omega[0][1] - last)), last = b.p().omega[0][1]; });
  CHECK(jump < 0.4);
}

void zaman_asimi() {
  Bench b;
  b.go(3, 3);
  b.run(2.0);
  b.talking = false;
  const double x = b.p().x;
  b.run(0.45);
  CHECK(b.p().v > 0.28);
  b.run(0.55);
  NEAR(b.p().v, 0, 0.02);
  CHECK(b.p().x - x < 0.25);
  CHECK(b.has(0, Flag::TIMEOUT) && b.has(1, Flag::TIMEOUT));
  b.talking = true;
  b.go(0, 0);
  b.run(0.2);
  CHECK(!b.has(0, Flag::TIMEOUT));
  NEAR(b.p().v, 0, 0.005);
}

void yazilim_durdurma() {
  Bench b;
  b.go(3, 3);
  b.run(2.0);
  const double x = b.p().x;
  CHECK(b.ask(0, msg::ESTOP, msg::Estop{1}) == msg::Result::OK);
  CHECK(b.ask(1, msg::ESTOP, msg::Estop{1}) == msg::Result::OK);
  b.run(1.0);
  CHECK(b.p().x - x < 0.10);
  NEAR(b.p().v, 0, 0.005);
  CHECK(b.has(0, Flag::ESTOP) && b.has(1, Flag::ESTOP));
  CHECK(!b.acks.empty() && b.acks.back().code == static_cast<uint8_t>(msg::Result::ESTOP));  // DRIVE reddedildi
  CHECK(b.ask(0, msg::JOINT, msg::Joint{1, 6000, 0}) == msg::Result::ESTOP);
  b.go(0, 0);
  b.ask(0, msg::ESTOP, msg::Estop{0});
  b.ask(1, msg::ESTOP, msg::Estop{0});
  b.go(3, 3);
  b.run(1.5);
  NEAR(b.p().v, 0.3, 0.01);
}

void dugme() {
  Bench b;
  b.go(3, 3);
  b.ask(0, msg::JOINT, msg::Joint{1, 6000, 0});
  b.run(2.0);
  const double x = b.p().x;
  b.rover.hal[0].pressed = true;
  b.run(1.5);
  CHECK(b.p().x - x < 0.30);  // kılavuzdaki test: 30 cm içinde durur
  CHECK(b.has(0, Flag::BUTTON) && b.has(0, Flag::ESTOP));
  CHECK(b.ask(0, msg::ESTOP, msg::Estop{0}) == msg::Result::ESTOP);  // düğme basılıyken açılmaz
  CHECK(b.servo.active == 0);
  // Sağ kart düğmeyi görmez ama motor hattının kesildiğini anlar ve komut biriktirmez
  CHECK(b.has(1, Flag::NO_CURRENT) && !b.has(0, Flag::NO_CURRENT));
  const double y = b.p().x;
  b.rover.hal[0].pressed = false;
  b.run(1.0);
  // Komut sürse de enerji geri gelince teker oynamaz, kilit operatör açana dek sürer
  NEAR(b.p().x, y, 0.005);
  b.go(0, 0);
  b.run(0.5);
  CHECK(!b.has(1, Flag::NO_CURRENT));
  CHECK(!b.has(0, Flag::BUTTON) && b.has(0, Flag::ESTOP));
  CHECK(b.ask(0, msg::ESTOP, msg::Estop{0}) == msg::Result::OK);
}

void akim_siniri() {
  Bench b;
  for (auto& side : b.p().jam)
    for (double& j : side) j = 50;  // altı teker birden kilitli
  b.go(4, 4);
  double peak = 0, late = 0, bus = 0;
  double t = 0;
  b.run(6.5, [&] {
    t += 0.01;
    peak = std::max(peak, b.p().amps[0][1]);
    if (t > 3 && t < 5) late = std::max(late, b.p().amps[0][1]);
    bus = std::max(bus, b.p().bus_a);
  });
  CHECK(peak > 3.5 && peak < 5.4);
  CHECK(late > 2.0 && late < 3.3);
  CHECK(bus < 30);  // ana sigorta
  CHECK(b.has(0, Flag::STALL_MIDDLE) && b.has(1, Flag::STALL_FRONT));
  NEAR(b.p().amps[0][1], 0, 0.05);
  // Sıkışma, hedef sıfırlanınca kalkar
  for (auto& side : b.p().jam)
    for (double& j : side) j = 0;
  b.go(0, 0);
  b.run(0.5);
  CHECK(!b.has(0, Flag::STALL_MIDDLE));
  b.go(3, 3);
  b.run(2.0);
  NEAR(b.p().v, 0.3, 0.01);
}

void kablo_hatalari() {
  // Takoz üstünde ilk deneme, uçları ters bağlı motor: enkoder ters sayar, döngü kaçmadan kesilir
  Bench b;
  b.p().lifted = true;
  b.rover.hal[0].swapped[1] = true;
  double spin = 0;  // hızlı döndüğü süre
  b.go(1, 1);
  b.run(2.0, [&] { spin += std::fabs(b.p().omega[0][1]) > 1.5 ? 0.01 : 0; });
  CHECK(b.has(0, Flag::ENCODER) && !b.has(1, Flag::ENCODER) && !b.has(0, Flag::NO_CURRENT));
  CHECK(spin < 0.35);
  b.go(0, 0);
  b.run(1.0);
  CHECK(b.ask(0, msg::SET, msg::Set{5, 1, 1}) == msg::Result::OK);
  CHECK(b.settings.wheels == 0b010);
  b.go(3, 3);
  b.run(2.0);
  NEAR(b.p().omega[0][1], 3, 0.1);
  CHECK(!b.has(0, Flag::ENCODER));
  CHECK(b.ask(0, msg::SET, msg::Set{5, 1, 0}) == msg::Result::BAD_VALUE);  // dönerken değişmez
  // Kopuk enkoder: teker döner ama sayım gelmez
  Bench c;
  c.p().lifted = true;
  c.rover.hal[1].broken[2] = true;
  spin = 0;
  c.go(3, 3);
  c.run(2.0, [&] { spin += c.p().omega[1][2] > 3.5 ? 0.01 : 0; });
  CHECK(c.has(1, Flag::NO_CURRENT) && !c.has(0, Flag::NO_CURRENT));
  NEAR(spin, 0.3, 0.3);
  // Yerde öteki tekerler sürükler: akım normal görünür, sıkışma koruması keser, rover beş tekerle sürer
  Bench d;
  d.rover.hal[1].broken[2] = true;
  d.go(3, 3);
  d.run(7.0);
  CHECK(d.has(1, Flag::STALL_REAR));
  NEAR(d.p().v, 0.3, 0.03);
}

void inis() {
  // 20 derece yokuş aşağı: motorlar frenler, hız hedefte kalır
  Bench b;
  b.p().slope = -20 / 57.29578;
  b.go(3, 3);
  b.run(3.0);
  double lo = 9, hi = 0;
  b.run(2.0, [&] { lo = std::min(lo, b.p().v), hi = std::max(hi, b.p().v); });
  CHECK(lo > 0.27 && hi < 0.33);
  b.go(0, 0);
  const double x = b.p().x;
  b.run(1.0);
  NEAR(b.p().v, 0, 0.01);
  CHECK(b.p().x - x < 0.20);
}

void yokus() {
  Bench b;
  b.run(0.5);
  b.p().slope = 15 / 57.29578;
  b.run(3.0);
  CHECK(std::fabs(b.p().x) < 0.03);  // dururken kaymaz
  b.go(2, 2);
  b.run(4.0);
  NEAR(b.p().v, 0.2, 0.02);
  CHECK(!b.has(0, Flag::STALL_MIDDLE));
  NEAR(b.imu.quat[2] / 16384.0, std::sin(-b.p().slope / 2), 0.002);
}

void servolar() {
  Bench b;
  b.run(1.2);
  CHECK(b.hello[0].side == 0 && b.hello[1].side == 1);
  CHECK(b.servo.active == 0);
  CHECK(b.rover.hal[0].bus.channel[1] == -1);  // komut gelmeden sinyal yok
  CHECK(b.servo.pos[1] == 14000);              // katlı duruş varsayılır
  // Omuz ortası: iki karşılıklı servo da 1500 µs
  CHECK(b.ask(0, msg::JOINT, msg::Joint{1, 6000, 0}) == msg::Result::OK);
  double fastest = 0, last = b.servo.pos[1] / 100.0;
  b.run(3.0, [&] {
    if (b.n % 10) return;
    fastest = std::max(fastest, std::fabs(b.servo.pos[1] / 100.0 - last) / 0.1);
    last = b.servo.pos[1] / 100.0;
  });
  CHECK(fastest > 40 && fastest < 47);  // 45 derece/s
  CHECK(b.servo.pos[1] == 6000 && b.servo.moving == 0 && b.servo.active == 2);
  auto& ch = b.rover.hal[0].bus.channel;
  NEAR(ch[1], tick(1500), 1);
  NEAR(ch[2], tick(1500), 1);
  b.ask(0, msg::JOINT, msg::Joint{1, 15000, 0});
  b.run(4.0);
  NEAR(ch[1], tick(2500), 1);
  NEAR(ch[2], tick(500), 1);
  // Hız komutu hiç gelmese de eklem komutu tek başına çalışır; bilgisayar susunca eklem yavaşlayıp durur
  {
    Bench c;
    c.talking = false;
    c.run(0.1);
    CHECK(c.ask(0, msg::JOINT, msg::Joint{1, 6000, 0}) == msg::Result::OK);
    c.run(0.4);
    CHECK(c.servo.moving == 2);
    c.run(1.0);
    CHECK(c.servo.moving == 0 && c.servo.pos[1] < 13000 && c.servo.pos[1] > 10000 && c.servo.active == 2);
  }
  // Sınır dışı reddedilir, eklem oynamaz
  CHECK(b.ask(0, msg::JOINT, msg::Joint{2, 500, 0}) == msg::Result::LIMIT);
  CHECK(b.ask(0, msg::JOINT, msg::Joint{9, 0, 0}) == msg::Result::LIMIT);
  CHECK(b.ask(1, msg::JOINT, msg::Joint{0, 0, 0}) == msg::Result::WRONG_SIDE);
  // Beş eklem birlikte varır
  msg::Joints all{0b11111, {2400, 2400, -9070, -2330, 1000, 0, 0, 0, 0}};
  CHECK(b.ask(0, msg::JOINTS, all) == msg::Result::OK);
  double arrive[5] = {};
  b.run(5.0, [&] {
    for (int i = 0; i < 5; ++i)
      if (!arrive[i] && std::abs(b.servo.pos[i] - all.pos[i]) < 20) arrive[i] = b.p().t;
  });
  CHECK(*std::min_element(arrive, arrive + 5) > 0);
  CHECK(*std::max_element(arrive, arrive + 5) - *std::min_element(arrive, arrive + 5) < 0.35);
  all.pos[2] = 900;
  CHECK(b.ask(0, msg::JOINTS, all) == msg::Result::LIMIT);
  CHECK(b.servo.moving == 0);
  // Pençe: 0 ve 70 mm
  b.ask(0, msg::JOINT, msg::Joint{5, 7000, 0});
  b.run(3.0);
  NEAR(ch[5], tick(1500 + 57.29578 * std::asin((35 - 10.8) / 36) * 2000 / 180), 1);
  // Direk 1:2 dişliyle: 170 derece, servoda 85
  b.ask(0, msg::JOINT, msg::Joint{6, 17000, 0});
  b.run(4.0);
  NEAR(ch[6], tick(1500 + 85 * 2000.0 / 180), 1);
  // Sıfır düzeltmesi ve yön
  CHECK(b.ask(0, msg::SET, msg::Set{2, 6, 4.0f}) == msg::Result::OK);
  b.ask(0, msg::JOINT, msg::Joint{6, 0, 0});
  b.run(4.0);
  NEAR(ch[6], tick(1500 - 2 * 2000.0 / 180), 1);
  CHECK(b.ask(0, msg::SET, msg::Set{2, 6, 40.0f}) == msg::Result::BAD_VALUE);
  b.ask(0, msg::SET, msg::Set{3, 6, 1.0f});
  b.run(0.1);
  CHECK(ch[6] == -1);  // yön değişince servo boşa çıkar
  b.ask(0, msg::RELEASE, msg::Release{0x1FF});
  b.run(0.1);
  CHECK(b.servo.active == 0 && ch[1] == -1 && ch[2] == -1);
}

void matkap_ve_isik() {
  Bench b;
  b.run(0.5);
  CHECK(b.ask(0, msg::OUTPUT, msg::Output{11, 40}) == msg::Result::OK);
  CHECK(b.ask(0, msg::OUTPUT, msg::Output{10, 100}) == msg::Result::OK);
  CHECK(b.ask(0, msg::OUTPUT, msg::Output{3, 40}) == msg::Result::BAD_VALUE);
  b.run(0.1);
  auto& ch = b.rover.hal[0].bus.channel;
  CHECK(ch[11] > 0 && ch[11] < 1000);  // yumuşak kalkış
  b.run(0.5);
  NEAR(ch[11], 1638, 20);
  CHECK(ch[10] == 4096);
  b.talking = false;  // bilgisayar susunca matkap durur, ışık kalır
  b.run(0.7);
  CHECK(ch[11] == -1 && ch[10] == 4096);
}

void telsiz() {
  Bench b;
  b.go(3, 3);
  b.run(2.0);
  const double x = b.p().x;
  // Bilgisayar kilitlendi: komut yok, durdurma telsizden sağ karta gelir
  b.talking = false;
  const char noise[] = "\x7f\x01IGDIR DU\nIGDIR";
  b.rover.board[1].onRadio(reinterpret_cast<const uint8_t*>(noise), sizeof(noise) - 1);
  b.run(0.02);
  CHECK(!b.has(1, Flag::ESTOP));
  b.rover.board[1].onRadio(reinterpret_cast<const uint8_t*>(" DUR\n"), 5);
  b.run(1.0);
  CHECK(b.has(1, Flag::ESTOP) && b.has(1, Flag::RADIO_STOP));
  CHECK(b.radio.find("IGDIR DURDU") != std::string::npos);
  NEAR(b.p().v, 0, 0.01);
  CHECK(b.p().x - x < 0.25);
  b.run(4.0);
  CHECK(b.radio.find("bilgisayar sessiz") != std::string::npos);
  const std::string text = "merhaba\n";
  b.raw(1, msg::RADIO_TX, text.data(), text.size());
  CHECK(b.radio.find("merhaba") != std::string::npos);
}

void batarya() {
  Bench b;
  b.run(1.5);
  NEAR(b.power.mv / 1000.0, b.p().bus_v, 0.01);
  NEAR(b.power.ma / 1000.0, b.p().bus_a, 0.03);
  CHECK(b.ask(1, msg::SET, msg::Set{0, 0, 1.02f}) == msg::Result::OK);
  b.run(0.3);
  NEAR(b.power.mv / 1000.0, b.p().bus_v * 1.02, 0.01);
  CHECK(b.ask(1, msg::SET, msg::Set{0, 0, 3.0f}) == msg::Result::BAD_VALUE);
  CHECK(b.ask(0, msg::SET, msg::Set{0, 0, 1.0f}) == msg::Result::WRONG_SIDE);
  b.ask(1, msg::SET, msg::Set{0, 0, 1.0f});
  b.go(3, 3);
  b.run(2.0);
  b.p().soc_v = 9.7;
  b.run(3.0);
  CHECK(b.p().v > 0.28);  // kısa çökme durdurmaz
  b.run(4.0);
  NEAR(b.p().v, 0, 0.01);
  CHECK(b.has(0, Flag::LOW_BATTERY) && b.has(1, Flag::LOW_BATTERY));
}

void ayarlar() {
  Bench b;
  b.ask(0, msg::SET, msg::Set{2, 1, 3.0f});
  b.run(0.1);
  CHECK(b.ask(0, msg::GET) == msg::Result::OK);
  NEAR(b.settings.zero[1], 3, 1e-6);
  // Yeniden açılış: ayar geri gelir
  Board again(msg::Side::SOL, b.rover.hal[0]);
  again.begin();
  uint8_t out[MAX_FRAME];
  again.onHost(out, encode(msg::GET, 0, nullptr, 0, out));
  NEAR(b.settings.zero[1], 3, 1e-6);
  b.ask(0, msg::SET, msg::Set{4, 0, 0});
  NEAR(b.settings.zero[1], 0, 1e-6);
  CHECK(b.ask(0, static_cast<msg::Id>(0x70)) == msg::Result::UNKNOWN);
  CHECK(b.ask(0, msg::DRIVE) == msg::Result::BAD_LENGTH);
}

void sensorler() {
  Bench b;
  b.rover.hal[0].range[0] = 0.5;
  b.run(2.0);
  NEAR(b.range[0].mm[0], 500, 2);
  CHECK(b.range[0].mm[1] == 0);
  CHECK(b.logs.find("IMU kalibrasyonu") != std::string::npos);
  const std::string text = nmea("GPGGA,123519,3955.42,N,04402.70,E,1,08,0.9,850.0,M,20.0,M,,") + nmea("GPGSV,1,1,00") + "$GPRMC,bozuk*00\r\n";
  b.rover.board[0].onGnss(reinterpret_cast<const uint8_t*>(text.data()), text.size());
  CHECK(b.nmea.find("GPGGA") != std::string::npos && b.nmea.find("GSV") == std::string::npos && b.nmea.find("RMC") == std::string::npos);
  b.ask(1, msg::HELLO_REQ);
  CHECK(b.hello[1].i2c[0] == 0x28 && b.hello[1].i2c[1] == 0x40 && b.hello[1].devices == 0b00110);
  b.ask(0, msg::HELLO_REQ);
  CHECK(b.hello[0].i2c[0] == 0x40 && b.hello[0].devices == 0b01001);
  // Çıkarılan IMU veri göndermez, geri takılınca kendiliğinden döner
  b.rover.hal[1].bus.present[0x28] = false;
  b.run(1.0);
  const uint32_t t = b.imu.t_ms;
  b.run(1.0);
  CHECK(b.imu.t_ms == t);
  b.rover.hal[1].bus.present[0x28] = true;
  b.run(3.0);
  CHECK(b.imu.t_ms > t + 1000);
}

}  // namespace

int main() {
  const std::pair<const char*, void (*)()> tests[] = {
      {"çerçeve ve CRC", cerceve}, {"hız döngüsü", hiz_dongusu}, {"yerinde dönüş", donus}, {"komut zaman aşımı", zaman_asimi},
      {"yazılım durdurması", yazilim_durdurma}, {"acil durdurma düğmesi", dugme}, {"akım sınırı ve sıkışma", akim_siniri}, {"yokuşta tutma", yokus}, {"yokuş aşağı frenleme", inis}, {"ters ve kopuk kablo", kablo_hatalari},
      {"servolar", servolar}, {"matkap ve ışık", matkap_ve_isik}, {"telsizden durdurma", telsiz}, {"batarya koruması", batarya},
      {"kalıcı ayarlar", ayarlar}, {"sensörler", sensorler},
  };
  int bad = 0;
  for (const auto& [name, run] : tests) {
    current = name;
    const int before = failures;
    run();
    bad += failures != before;
    std::printf("%s %s\n", failures == before ? "geçti " : "KALDI ", name);
  }
  std::printf("%zu test, %d denetim, %d test kaldı\n", std::size(tests), checks, bad);
  return bad != 0;
}
