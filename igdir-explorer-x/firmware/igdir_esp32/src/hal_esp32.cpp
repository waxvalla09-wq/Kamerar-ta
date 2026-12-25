#include "hal_esp32.h"

#include <algorithm>
#include <cmath>
#include <cstring>

#include "driver/gpio.h"
#include "driver/ledc.h"
#include "driver/uart.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_log.h"
#include "esp_rom_sys.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "nvs.h"
#include "nvs_flash.h"

using namespace igdir;

namespace {

constexpr char TAG[] = "igdir";

constexpr gpio_num_t pin(int n) { return static_cast<gpio_num_t>(n); }

// ---- ultrasonik: yankının iki kenarı da kesmeyle zamanlanır
struct Echo {
  volatile int64_t rise = 0;
  volatile uint32_t width = 0;
  gpio_num_t io = GPIO_NUM_NC;
};
Echo echo_[2];

void IRAM_ATTR on_echo(void* arg) {
  Echo& e = *static_cast<Echo*>(arg);
  const int64_t now = esp_timer_get_time();
  if (gpio_get_level(e.io)) {
    e.rise = now;
  } else if (e.rise) {
    e.width = static_cast<uint32_t>(now - e.rise);
    e.rise = 0;
  }
}

constexpr uint32_t PWM_FULL = (1u << 11) - 1;  // 80 MHz / 20 kHz = 4000 adım, 11 bit sığar
constexpr uint32_t ADC_HZ = 62000;             // kanal başına 20,7 kHz: PWM ile aynı değil, örnekler her ana yayılır
constexpr adc_atten_t ATTEN = ADC_ATTEN_DB_2_5;  // 0-1,2 V, yaklaşık 8 A

constexpr uart_port_t HOST = UART_NUM_0, GNSS = UART_NUM_1, RADIO = UART_NUM_2;

void port(uart_port_t n, int baud, int tx, int rx, int tx_buffer) {
  uart_config_t c = {};
  c.baud_rate = baud;
  c.data_bits = UART_DATA_8_BITS;
  c.parity = UART_PARITY_DISABLE;
  c.stop_bits = UART_STOP_BITS_1;
  c.source_clk = UART_SCLK_DEFAULT;
  ESP_ERROR_CHECK(uart_driver_install(n, 2048, tx_buffer, 0, nullptr, 0));
  ESP_ERROR_CHECK(uart_param_config(n, &c));
  ESP_ERROR_CHECK(uart_set_pin(n, tx, rx, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));
}

}  // namespace

// ---------------------------------------------------------------- I2C

void EspI2c::begin(int sda, int scl, uint32_t hz) {
  hz_ = hz;
  i2c_master_bus_config_t c = {};
  c.i2c_port = -1;
  c.sda_io_num = pin(sda);
  c.scl_io_num = pin(scl);
  c.clk_source = I2C_CLK_SRC_DEFAULT;
  c.glitch_ignore_cnt = 7;
  c.flags.enable_internal_pullup = true;  // modüllerdeki dirençlere ek
  ESP_ERROR_CHECK(i2c_new_master_bus(&c, &bus_));
  esp_log_level_set("i2c.master", ESP_LOG_NONE);  // takılı olmayan aygıt hata sayılmaz
}

i2c_master_dev_handle_t EspI2c::device(uint8_t addr) {
  for (auto& d : devices_) {
    if (d.handle && d.addr == addr) return d.handle;
    if (d.handle) continue;
    i2c_device_config_t c = {};
    c.dev_addr_length = I2C_ADDR_BIT_LEN_7;
    c.device_address = addr;
    c.scl_speed_hz = hz_;
    c.scl_wait_us = 5000;  // BNO055 saat hattını tutarak bekletebilir
    d.addr = addr;
    return i2c_master_bus_add_device(bus_, &c, &d.handle) == ESP_OK ? d.handle : nullptr;
  }
  return nullptr;
}

bool EspI2c::done(esp_err_t err) {
  if (err == ESP_OK) {
    failed_ = 0;
    return true;
  }
  // Hat takılı kaldıysa (SDA düşük) saat darbeleriyle kurtarılır
  if (err == ESP_ERR_TIMEOUT && ++failed_ >= 3) {
    failed_ = 0;
    i2c_master_bus_reset(bus_);
  }
  return false;
}

bool EspI2c::probe(uint8_t addr) { return i2c_master_probe(bus_, addr, 10) == ESP_OK; }

bool EspI2c::write(uint8_t addr, uint8_t reg, const uint8_t* data, size_t n) {
  uint8_t out[32];
  if (n + 1 > sizeof(out)) return false;
  const auto dev = device(addr);
  if (!dev) return false;
  out[0] = reg;
  std::memcpy(out + 1, data, n);
  return done(i2c_master_transmit(dev, out, n + 1, 10));
}

bool EspI2c::read(uint8_t addr, uint8_t reg, uint8_t* data, size_t n) {
  const auto dev = device(addr);
  return dev && done(i2c_master_transmit_receive(dev, &reg, 1, data, n, 15));
}

// ---------------------------------------------------------------- kurulum

void EspHal::safe() {
  for (int m = 0; m < 3; ++m)
    for (int8_t io : {pins_.pwm[m], pins_.ina[m], pins_.inb[m]}) {
      gpio_reset_pin(pin(io));
      gpio_set_level(pin(io), 0);
      gpio_set_direction(pin(io), GPIO_MODE_OUTPUT);
    }
}

void EspHal::begin() {
  // Ayar bölümü bozuksa ya da sürümü eskiyse silinir, varsayılanlarla açılır
  if (esp_err_t e = nvs_flash_init(); e == ESP_ERR_NVS_NO_FREE_PAGES || e == ESP_ERR_NVS_NEW_VERSION_FOUND) {
    ESP_ERROR_CHECK(nvs_flash_erase());
    ESP_ERROR_CHECK(nvs_flash_init());
  }
  ports();
  motors();
  encoders();
  currents();
  echoes();
  if (pins_.estop >= 0) {
    gpio_config_t c = {};
    c.pin_bit_mask = 1ULL << pins_.estop;
    c.mode = GPIO_MODE_INPUT;
    c.pull_up_en = GPIO_PULLUP_ENABLE;
    ESP_ERROR_CHECK(gpio_config(&c));
  }
  // Sağ karttaki BNO055, 400 kHz'te saat uzattığı için 100 kHz'te çalıştırılır
  i2c_.begin(pins_.sda, pins_.scl, left_ ? 400000 : 100000);
}

void EspHal::ports() {
  port(HOST, msg::BAUD, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE, 8192);
  if (left_)
    port(GNSS, 9600, UART_PIN_NO_CHANGE, pins_.gnss_rx, 0);
  else
    port(RADIO, 9600, pins_.radio_tx, pins_.radio_rx, 1024);
}

void EspHal::motors() {
  ledc_timer_config_t t = {};
  t.speed_mode = LEDC_LOW_SPEED_MODE;
  t.duty_resolution = LEDC_TIMER_11_BIT;
  t.timer_num = LEDC_TIMER_0;
  t.freq_hz = cfg::PWM_HZ;
  t.clk_cfg = LEDC_USE_APB_CLK;
  ESP_ERROR_CHECK(ledc_timer_config(&t));
  for (int m = 0; m < 3; ++m) {
    ledc_channel_config_t c = {};
    c.gpio_num = pins_.pwm[m];
    c.speed_mode = LEDC_LOW_SPEED_MODE;
    c.channel = static_cast<ledc_channel_t>(m);
    c.timer_sel = LEDC_TIMER_0;
    ESP_ERROR_CHECK(ledc_channel_config(&c));
  }
}

void EspHal::encoders() {
  constexpr int LIMIT = 30000;  // taşmayı sürücü biriktirir, sayım 32 bit sürer
  for (int m = 0; m < 3; ++m) {
    pcnt_unit_config_t u = {};
    u.low_limit = -LIMIT;
    u.high_limit = LIMIT;
    u.flags.accum_count = 1;
    ESP_ERROR_CHECK(pcnt_new_unit(&u, &counter_[m]));
    // En hızlı dönüşte darbe 90 µs sürer; 1 µs'den kısa olanlar parazittir
    const pcnt_glitch_filter_config_t g = {.max_glitch_ns = 1000};
    ESP_ERROR_CHECK(pcnt_unit_set_glitch_filter(counter_[m], &g));
    const auto edge = [&](int8_t a, int8_t b, pcnt_channel_edge_action_t up, pcnt_channel_edge_action_t down) {
      pcnt_chan_config_t c = {};
      c.edge_gpio_num = a;
      c.level_gpio_num = b;
      pcnt_channel_handle_t ch = nullptr;
      ESP_ERROR_CHECK(pcnt_new_channel(counter_[m], &c, &ch));
      ESP_ERROR_CHECK(pcnt_channel_set_edge_action(ch, up, down));
      ESP_ERROR_CHECK(pcnt_channel_set_level_action(ch, PCNT_CHANNEL_LEVEL_ACTION_KEEP, PCNT_CHANNEL_LEVEL_ACTION_INVERSE));
    };
    // Dört kenar da sayılır: A, B'den öndeyse artar
    edge(pins_.enc_a[m], pins_.enc_b[m], PCNT_CHANNEL_EDGE_ACTION_DECREASE, PCNT_CHANNEL_EDGE_ACTION_INCREASE);
    edge(pins_.enc_b[m], pins_.enc_a[m], PCNT_CHANNEL_EDGE_ACTION_INCREASE, PCNT_CHANNEL_EDGE_ACTION_DECREASE);
    ESP_ERROR_CHECK(pcnt_unit_add_watch_point(counter_[m], LIMIT));
    ESP_ERROR_CHECK(pcnt_unit_add_watch_point(counter_[m], -LIMIT));
    ESP_ERROR_CHECK(pcnt_unit_enable(counter_[m]));
    ESP_ERROR_CHECK(pcnt_unit_clear_count(counter_[m]));
    ESP_ERROR_CHECK(pcnt_unit_start(counter_[m]));
  }
}

void EspHal::currents() {
  adc_continuous_handle_cfg_t h = {};
  h.max_store_buf_size = 8192;
  h.conv_frame_size = 256;
  h.flags.flush_pool = 1;
  ESP_ERROR_CHECK(adc_continuous_new_handle(&h, &adc_));
  adc_digi_pattern_config_t pattern[3] = {};
  for (int m = 0; m < 3; ++m) {
    adc_unit_t unit;
    adc_channel_t ch;
    ESP_ERROR_CHECK(adc_continuous_io_to_channel(pins_.cs[m], &unit, &ch));
    channel_[m] = ch;
    pattern[m].atten = ATTEN;
    pattern[m].channel = ch;
    pattern[m].unit = unit;
    pattern[m].bit_width = SOC_ADC_DIGI_MAX_BITWIDTH;
    adc_cali_curve_fitting_config_t c = {};
    c.unit_id = unit;
    c.chan = ch;
    c.atten = ATTEN;
    c.bitwidth = ADC_BITWIDTH_12;
    if (adc_cali_create_scheme_curve_fitting(&c, &cali_[m]) != ESP_OK) cali_[m] = nullptr;
  }
  adc_continuous_config_t c = {};
  c.pattern_num = 3;
  c.adc_pattern = pattern;
  c.sample_freq_hz = ADC_HZ;
  c.conv_mode = ADC_CONV_SINGLE_UNIT_1;
  c.format = ADC_DIGI_OUTPUT_FORMAT_TYPE2;
  ESP_ERROR_CHECK(adc_continuous_config(adc_, &c));
  ESP_ERROR_CHECK(adc_continuous_start(adc_));
}

void EspHal::echoes() {
  gpio_reset_pin(pin(pins_.trig));
  gpio_set_level(pin(pins_.trig), 0);
  gpio_set_direction(pin(pins_.trig), GPIO_MODE_OUTPUT);
  ESP_ERROR_CHECK(gpio_install_isr_service(0));
  for (int i = 0; i < 2; ++i) {
    gpio_config_t c = {};
    c.pin_bit_mask = 1ULL << pins_.echo[i];
    c.mode = GPIO_MODE_INPUT;
    c.pull_down_en = GPIO_PULLDOWN_ENABLE;  // sensör takılı değilken uç boşta kalmasın
    c.intr_type = GPIO_INTR_ANYEDGE;
    ESP_ERROR_CHECK(gpio_config(&c));
    echo_[i].io = pin(pins_.echo[i]);
    ESP_ERROR_CHECK(gpio_isr_handler_add(echo_[i].io, on_echo, &echo_[i]));
  }
}

// ---------------------------------------------------------------- çalışma

void EspHal::sample() {
  uint32_t sum[3] = {}, count[3] = {};
  uint8_t raw[1024];
  uint32_t n = 0;
  while (adc_continuous_read(adc_, raw, sizeof(raw), &n, 0) == ESP_OK && n)
    for (uint32_t i = 0; i + sizeof(adc_digi_output_data_t) <= n; i += sizeof(adc_digi_output_data_t)) {
      adc_digi_output_data_t d;
      std::memcpy(&d, raw + i, sizeof(d));
      for (int m = 0; m < 3; ++m)
        if (d.type2.channel == channel_[m]) sum[m] += d.type2.data, ++count[m];
    }
  for (int m = 0; m < 3; ++m) {
    int mv = 0;
    if (!count[m] || !cali_[m] || adc_cali_raw_to_voltage(cali_[m], static_cast<int>(sum[m] / count[m]), &mv) != ESP_OK) {
      sense_[m] = -1;
      continue;
    }
    const float v = static_cast<float>(mv) * 1e-3f;
    // Sürücünün sıfır akımdaki kayması, motor dururken öğrenilir
    if (duty_[m] == 0) zero_[m] += (std::min(v, 0.05f) - zero_[m]) * 0.02f;
    sense_[m] = std::max(v - zero_[m], 0.0f);
  }
}

uint32_t EspHal::millis() { return static_cast<uint32_t>(esp_timer_get_time() / 1000); }

int32_t EspHal::encoder(int m) {
  int n = 0;
  pcnt_unit_get_count(counter_[m], &n);
  return n;
}

void EspHal::motor(int m, float duty, bool brake) {
  duty_[m] = brake ? 0 : duty;
  // Fren: iki alt anahtar PWM'in kalan süresinde birlikte iletir, motor uçları kısa devre olur
  const float on = brake ? 1 - std::fabs(duty) : std::fabs(duty);
  gpio_set_level(pin(pins_.ina[m]), !brake && duty > 0);
  gpio_set_level(pin(pins_.inb[m]), !brake && duty < 0);
  const auto ch = static_cast<ledc_channel_t>(m);
  ledc_set_duty(LEDC_LOW_SPEED_MODE, ch, static_cast<uint32_t>(std::lround(std::clamp(on, 0.0f, 1.0f) * PWM_FULL)));
  ledc_update_duty(LEDC_LOW_SPEED_MODE, ch);
}

bool EspHal::button() { return pins_.estop >= 0 && gpio_get_level(pin(pins_.estop)) == 0; }

void EspHal::ping() {
  for (Echo& e : echo_) {
    e.width = 0;
    e.rise = 0;
  }
  gpio_set_level(pin(pins_.trig), 1);
  esp_rom_delay_us(12);
  gpio_set_level(pin(pins_.trig), 0);
}

uint32_t EspHal::echo(int i) {
  const uint32_t w = echo_[i].width;
  return w < 27000 ? w : 0;  // 4,6 m'den uzun darbe "yankı gelmedi" demektir
}

void EspHal::host(const uint8_t* data, size_t n) {
  // Bilgisayar okumuyorsa beklemek yerine çerçeve atılır, denetim döngüsü durmaz
  size_t room = 0;
  if (uart_get_tx_buffer_free_size(HOST, &room) == ESP_OK && room > n + 64) uart_write_bytes(HOST, data, n);
}

void EspHal::radio(const uint8_t* data, size_t n) {
  size_t room = 0;
  if (!left_ && uart_get_tx_buffer_free_size(RADIO, &room) == ESP_OK && room > n + 64) uart_write_bytes(RADIO, data, n);
}

bool EspHal::load(Settings& s) {
  nvs_handle_t h;
  if (nvs_open("igdir", NVS_READONLY, &h) != ESP_OK) return false;
  size_t n = sizeof(s);
  const bool ok = nvs_get_blob(h, "ayar", &s, &n) == ESP_OK && n == sizeof(s);
  nvs_close(h);
  return ok;
}

bool EspHal::save(const Settings& s) {
  nvs_handle_t h;
  if (nvs_open("igdir", NVS_READWRITE, &h) != ESP_OK) return false;
  const bool ok = nvs_set_blob(h, "ayar", &s, sizeof(s)) == ESP_OK && nvs_commit(h) == ESP_OK;
  nvs_close(h);
  if (!ok) ESP_LOGE(TAG, "ayar yazılamadı");
  return ok;
}

uint8_t EspHal::resetReason() { return static_cast<uint8_t>(esp_reset_reason()); }
