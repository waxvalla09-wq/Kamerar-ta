/// Bilgisayarla konuşulan ikili çerçeve: COBS( tür | sıra | yük | CRC-16 ) 0x00
#pragma once
#include <cstddef>
#include <cstdint>

#include "igdir/messages.h"

namespace igdir {

/// Tür, sıra ve CRC ile birlikte ham boy; COBS bir bayt, bitiş bir bayt ekler
inline constexpr size_t MAX_RAW = msg::MAX_PAYLOAD + 4;
inline constexpr size_t MAX_FRAME = MAX_RAW + 2;
static_assert(MAX_RAW < 254, "tek COBS öbeği yeterli olmalı");

uint16_t crc16(const uint8_t* data, size_t n);

/// Çerçeveyi `out` içine yazar ve boyunu döndürür. Yük sığmazsa 0 döner.
size_t encode(uint8_t type, uint8_t seq, const void* payload, size_t n, uint8_t (&out)[MAX_FRAME]);

struct Frame {
  uint8_t type, seq;
  const uint8_t* data;
  size_t size;
};

class Decoder {
 public:
  /// Bir bayt ekler. Geçerli bir çerçeve tamamlanınca `true` döner; `out` bir sonraki çağrıya kadar geçerlidir.
  bool push(uint8_t b, Frame& out);
  uint32_t errors = 0;

 private:
  uint8_t buf_[MAX_FRAME] = {};
  size_t n_ = 0;
  bool overflow_ = false;
};

}  // namespace igdir
