/// Bir kontrol kartının bütün davranışı. Tek iş parçacığından, 100 Hz çağrılır.
#pragma once
#include <cstddef>
#include <cstdint>

#include "igdir/devices.h"
#include "igdir/frame.h"
#include "igdir/hal.h"
#include "igdir/messages.h"
#include "igdir/servos.h"
#include "igdir/wheel.h"

namespace igdir {

inline constexpr uint16_t FIRMWARE = 100;  // sürüm x100
inline constexpr float TICK = 0.01f;       // s

class Board {
 public:
  Board(msg::Side side, Hal& hal);

  void begin();
  /// Bilgisayardan, telsizden ve GNSS alıcısından gelen baytlar
  void onHost(const uint8_t* data, size_t n);
  void onRadio(const uint8_t* data, size_t n);
  void onGnss(const uint8_t* data, size_t n);
  /// Bir denetim adımı. `dt` ölçülen süredir, gecikmede hız hesabı bozulmaz.
  void tick(float dt = TICK);

  uint16_t flags() const;

 private:
  /// Metin satırı toplayıcı (NMEA ve telsiz)
  struct Line {
    char text[96];
    size_t n = 0;
    bool push(uint8_t b);
  };

  bool left() const { return side_ == msg::Side::SOL; }
  /// Hız komutu tazeyse motorlar, herhangi bir komut tazeyse kol ve matkap çalışır
  bool driven(uint32_t now) const { return driven_ && now - last_drive_ < cfg::COMMAND_TIMEOUT_MS; }
  bool attended(uint32_t now) const { return heard_ && now - last_host_ < cfg::COMMAND_TIMEOUT_MS; }
  void handle(const Frame& f);
  msg::Result command(const Frame& f);
  msg::Result set(msg::Key key, uint8_t index, float value);
  void stop(bool from_radio);
  /// İleri dönüşte artan enkoder sayımı
  int32_t forward(int i);
  void drive(float dt, uint32_t now);
  void servos(float dt, bool live);
  void sensors(uint32_t now);
  void report(uint32_t now);
  void hello();
  void settings();
  void log(const char* text);
  void radioLine(const char* text);
  template <class T>
  void send(msg::Id id, const T& body) {
    send(id, &body, sizeof(T));
  }
  void send(msg::Id id, const void* body, size_t n);

  msg::Side side_;
  Hal& hal_;
  Settings settings_;
  Decoder decoder_;
  Wheel wheels_[3];
  ServoBank bank_;
  ServoDriver pwm_;
  Imu imu_;
  PowerMeter power_;
  Line gnss_, radio_;

  uint32_t tick_ = 0, last_host_ = 0, last_drive_ = 0, last_gnss_ = 0, last_radio_ = 0, last_notice_ = 0;
  uint8_t seq_ = 0;
  bool heard_ = false, driven_ = false, estop_ = false, button_ = false, radio_stop_ = false, low_battery_ = false;
  bool got_gnss_ = false, got_radio_ = false, dirty_ = false, low_ = false;
  uint8_t light_ = 0, drill_ = 0;
  float drill_now_ = 0;
  float battery_ = 0, sag_ = 0, energy_ = 0, volts_ = 0, amps_ = 0;
};

}  // namespace igdir
