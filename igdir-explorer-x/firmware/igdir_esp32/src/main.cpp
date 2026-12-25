/// İĞDIR-EXPLORER X motor ve sensör kartı. Davranışın tamamı `igdir::Board` sınıfındadır; burada yalnız döngü döner.
#include "driver/uart.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "hal_esp32.h"
#include "igdir/board.h"

#ifndef IGDIR_SIDE
#error "Kart seçilmedi. PlatformIO: pio run -e sol ya da -e sag. ESP-IDF: idf.py -DIGDIR_SIDE=0 (sol) ya da 1 (sag) build"
#endif

namespace {

constexpr auto SIDE = static_cast<igdir::msg::Side>(IGDIR_SIDE);
static_assert(SIDE == igdir::msg::Side::SOL || SIDE == igdir::msg::Side::SAG);

EspHal hal(SIDE);
igdir::Board board(SIDE, hal);

template <class F>
void drain(uart_port_t port, F&& use) {
  uint8_t buf[256];
  for (int n; (n = uart_read_bytes(port, buf, sizeof(buf), 0)) > 0;) use(buf, static_cast<size_t>(n));
}

void control(void*) {
  hal.begin();
  board.begin();
  esp_task_wdt_add(nullptr);
  TickType_t wake = xTaskGetTickCount();
  int64_t last = esp_timer_get_time() - 10000;
  for (;;) {
    xTaskDelayUntil(&wake, pdMS_TO_TICKS(10));
    const int64_t now = esp_timer_get_time();
    const float dt = static_cast<float>(now - last) * 1e-6f;
    last = now;
    drain(UART_NUM_0, [](const uint8_t* d, size_t n) { board.onHost(d, n); });
    if constexpr (SIDE == igdir::msg::Side::SOL)
      drain(UART_NUM_1, [](const uint8_t* d, size_t n) { board.onGnss(d, n); });
    else
      drain(UART_NUM_2, [](const uint8_t* d, size_t n) { board.onRadio(d, n); });
    hal.sample();
    board.tick(dt < 0.05f ? dt : 0.05f);
    esp_task_wdt_reset();
  }
}

}  // namespace

extern "C" void app_main() {
  hal.safe();
  xTaskCreatePinnedToCore(control, "denetim", 8192, nullptr, configMAX_PRIORITIES - 4, nullptr, 1);
}
