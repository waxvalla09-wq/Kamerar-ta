#include "igdir/frame.h"

#include <cstring>

namespace igdir {

uint16_t crc16(const uint8_t* data, size_t n) {
  uint16_t crc = 0xFFFF;
  for (size_t i = 0; i < n; ++i) {
    crc ^= static_cast<uint16_t>(data[i]) << 8;
    for (int k = 0; k < 8; ++k) crc = static_cast<uint16_t>(crc & 0x8000 ? (crc << 1) ^ 0x1021 : crc << 1);
  }
  return crc;
}

size_t encode(uint8_t type, uint8_t seq, const void* payload, size_t n, uint8_t (&out)[MAX_FRAME]) {
  if (n > msg::MAX_PAYLOAD) return 0;
  uint8_t raw[MAX_RAW];
  raw[0] = type;
  raw[1] = seq;
  if (n) std::memcpy(raw + 2, payload, n);
  const uint16_t crc = crc16(raw, n + 2);
  raw[n + 2] = static_cast<uint8_t>(crc);
  raw[n + 3] = static_cast<uint8_t>(crc >> 8);

  size_t w = 1, code = 0;  // code: yazılacak uzaklık baytının yeri
  uint8_t run = 1;
  for (size_t i = 0; i < n + 4; ++i) {
    if (raw[i]) {
      out[w++] = raw[i];
      ++run;
    } else {
      out[code] = run;
      code = w++;
      run = 1;
    }
  }
  out[code] = run;
  out[w++] = 0;
  return w;
}

bool Decoder::push(uint8_t b, Frame& out) {
  if (b) {
    if (n_ < sizeof(buf_))
      buf_[n_++] = b;
    else
      overflow_ = true;
    return false;
  }
  const size_t n = n_;
  const bool bad = overflow_;
  n_ = 0;
  overflow_ = false;
  if (!n) return false;
  // Yerinde çözülür: yazma imleci okuma imlecini hiç geçmez
  size_t r = 0, w = 0;
  while (!bad && r < n) {
    const uint8_t run = buf_[r];
    if (r + run > n) {
      w = 0;
      break;
    }
    std::memmove(buf_ + w, buf_ + r + 1, run - 1u);
    w += run - 1u;
    r += run;
    if (r < n) buf_[w++] = 0;
  }
  if (bad || w < 4 || crc16(buf_, w - 2) != (buf_[w - 2] | buf_[w - 1] << 8)) {
    ++errors;
    return false;
  }
  out = {buf_[0], buf_[1], buf_ + 2, w - 4};
  return true;
}

}  // namespace igdir
