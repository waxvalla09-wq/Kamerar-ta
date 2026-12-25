/// `igdir::Hal` arayüzünün ESP32-S3 karşılığı. Pinler `config.h` dosyasından gelir.
#pragma once
#include "driver/i2c_master.h"
#include "driver/pulse_cnt.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_continuous.h"
#include "igdir/config.h"
#include "igdir/hal.h"
#include "igdir/messages.h"

class EspI2c : public igdir::I2c {
 public:
  void begin(int sda, int scl, uint32_t hz);
  bool probe(uint8_t addr) override;
  bool write(uint8_t addr, uint8_t reg, const uint8_t* data, size_t n) override;
  bool read(uint8_t addr, uint8_t reg, uint8_t* data, size_t n) override;

 private:
  i2c_master_dev_handle_t device(uint8_t addr);
  bool done(esp_err_t err);

  i2c_master_bus_handle_t bus_ = nullptr;
  uint32_t hz_ = 0;
  int failed_ = 0;
  struct {
    uint8_t addr;
    i2c_master_dev_handle_t handle;
  } devices_[4] = {};
};

class EspHal : public igdir::Hal {
 public:
  explicit EspHal(igdir::msg::Side side) : pins_(igdir::cfg::PINS[static_cast<int>(side)]), left_(side == igdir::msg::Side::SOL) {}

  /// Motor çıkışlarını kapatır. Açılışta her şeyden önce çağrılır.
  void safe();
  void begin();
  /// Son adımda biriken akım örneklerinin ortalamasını alır
  void sample();

  uint32_t millis() override;
  int32_t encoder(int m) override;
  float sense(int m) override { return sense_[m]; }
  void motor(int m, float duty, bool brake) override;
  bool button() override;
  igdir::I2c& i2c() override { return i2c_; }
  void ping() override;
  uint32_t echo(int i) override;
  void host(const uint8_t* data, size_t n) override;
  void radio(const uint8_t* data, size_t n) override;
  bool load(igdir::Settings& s) override;
  bool save(const igdir::Settings& s) override;
  uint8_t resetReason() override;

 private:
  void encoders();
  void motors();
  void currents();
  void echoes();
  void ports();

  const igdir::cfg::Pins& pins_;
  bool left_;
  EspI2c i2c_;
  pcnt_unit_handle_t counter_[3] = {};
  adc_continuous_handle_t adc_ = nullptr;
  adc_cali_handle_t cali_[3] = {};
  uint8_t channel_[3] = {};
  float sense_[3] = {-1, -1, -1}, zero_[3] = {};
  float duty_[3] = {};
};
