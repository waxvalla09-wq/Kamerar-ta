// Bu dosya üretilir, elle değiştirilmez: python3 scripts/firmware_config.py
#pragma once
#include <cstdint>

namespace igdir::cfg {

// ---- Pinler (wiring.json, kart esp32-s3-n16r8) ----
struct Pins {
  int8_t cs[3], pwm[3], ina[3], inb[3], enc_a[3], enc_b[3];
  int8_t trig, echo[2];
  int8_t sda, scl, estop, gnss_rx, radio_rx, radio_tx;  // -1: bu kartta yok
};
inline constexpr Pins PINS[2] = {
    {{1, 2, 4}, {5, 6, 7}, {8, 10, 12}, {9, 11, 13}, {14, 16, 18}, {15, 17, 21}, 39, {40, 41}, 38, 48, 42, 47, -1, -1},  // sol
    {{1, 2, 4}, {5, 6, 7}, {8, 10, 12}, {9, 11, 13}, {14, 16, 18}, {15, 17, 21}, 39, {40, 41}, 42, 47, -1, -1, 38, 48},  // sağ
};

// ---- Sürüş (rover_spec.json) ----
inline constexpr float WHEEL_RADIUS = 0.1f;                // m
inline constexpr float COUNTS_PER_REV = 6533.0f;          // çıkış milinin bir turu
inline constexpr float MAX_WHEEL = 7.48f;                   // rad/s, düz gidiş ve dönüş birlikte
inline constexpr float ACCEL = 4.0f;                       // rad/s2, hızlanma
inline constexpr float DECEL = 10.0f;                      // rad/s2, yavaşlama ve durma
inline constexpr float MOTOR_R = 2.18f;                   // ohm
inline constexpr float MOTOR_KE = 1.104281f;              // V s/rad, boşta hızdan
inline constexpr float MOTOR_KT = 0.63f;                  // N m/A
inline constexpr float WHEEL_INERTIA = 0.03483333f;             // kg m2, rover kütlesinin bir tekere düşen payı
inline constexpr float NO_LOAD_A = 0.2f;
inline constexpr float CURRENT_LIMIT = 3.0f;              // A, sürekli
inline constexpr float CURRENT_PEAK = 5.0f;               // A, kısa süreli
inline constexpr float CURRENT_PEAK_S = 2.0f;
inline constexpr float CS_V_PER_A = 0.14f;
inline constexpr float STALL_CUT_S = 5.0f;                // sınırda dönmeyen motor bu süre sonunda kesilir
inline constexpr uint32_t PWM_HZ = 20000;
inline constexpr uint32_t COMMAND_TIMEOUT_MS = 500;
inline constexpr float BATTERY_NOMINAL = 11.1f;
inline constexpr float BATTERY_CUTOFF = 9.9f;
inline constexpr float SHUNT_OHM = 0.0015f;

// ---- Servolar (rover_spec.json) ----
struct Joint {
  const char* id;
  int8_t channel[2];  // ikinci kanal karşılıklı çalışan servo, -1 yok
  float span;         // servonun tam dönüşü, derece
  float center;       // servo ortadayken eklem açısı
  float ratio;        // eklem açısı / servo açısı
  float lo, hi, home;
  float speed;        // birim/s
  float claw_len, claw_y0;  // paralel kollu pençe ölçüsü (mm), öteki eklemlerde 0
};
inline constexpr int JOINT_COUNT = 9;
inline constexpr Joint JOINTS[JOINT_COUNT] = {
    {"taban", {0, -1}, 270.0f, 0.0f, 1.0f, -135.0f, 135.0f, 0.0f, 55.0f, 0.0f, 0.0f},
    {"omuz", {1, 2}, 180.0f, 60.0f, 1.0f, -30.0f, 150.0f, 140.0f, 45.0f, 0.0f, 0.0f},
    {"dirsek", {3, -1}, 180.0f, -77.5f, 1.0f, -155.0f, 0.0f, -140.0f, 60.0f, 0.0f, 0.0f},
    {"bilek", {4, -1}, 180.0f, 0.0f, 1.0f, -90.0f, 90.0f, -45.0f, 90.0f, 0.0f, 0.0f},
    {"donus", {8, -1}, 180.0f, 0.0f, 1.0f, -90.0f, 90.0f, 0.0f, 120.0f, 0.0f, 0.0f},
    {"tutucu", {5, -1}, 180.0f, 0.0f, 1.0f, 0.0f, 70.0f, 0.0f, 60.0f, 36.0f, 10.8f},
    {"direk", {6, -1}, 180.0f, 0.0f, 2.0f, -170.0f, 170.0f, 0.0f, 70.0f, 0.0f, 0.0f},
    {"egim", {7, -1}, 180.0f, 0.0f, 1.0f, -45.0f, 40.0f, 0.0f, 45.0f, 0.0f, 0.0f},
    {"karusel", {9, -1}, 180.0f, 0.0f, 2.0f, -180.0f, 180.0f, 0.0f, 90.0f, 0.0f, 0.0f},
};
inline constexpr float SERVO_HZ = 50.0f;
inline constexpr float PULSE_LO = 500.0f, PULSE_HI = 2500.0f;  // µs
inline constexpr uint8_t CH_LIGHT = 10, CH_DRILL = 11;

}  // namespace igdir::cfg
